import json
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4
from ..workspace.storage import digest, put_json
from threading import RLock
from urllib.parse import urlsplit, urlunsplit

from keyring.backends.Windows import WinVaultKeyring


EFFORTS = {"default": [], "effort": ["off","medium","high","xhigh"],
           "thinking": ["off","on"], "deepseek": ["off","high","max"]}


def endpoint(value: str) -> str:
    try:
        url = urlsplit(value.strip())
        host = url.hostname
        if (not host or url.username is not None or url.password is not None or
                url.query or url.fragment or any(c.isspace() for c in value.strip()) or
                (url.scheme != "https" and not (url.scheme == "http" and host in ("localhost", "127.0.0.1", "::1")))):
            raise ValueError
        port = url.port
        authority = f"[{host}]" if ":" in host else host
        if port and (url.scheme, port) not in (("https", 443), ("http", 80)):
            authority += f":{port}"
        return urlunsplit((url.scheme, authority, url.path.rstrip("/"), "", ""))
    except ValueError:
        raise ValueError("Base URL 需要有效的 HTTPS 地址，本机服务可使用 HTTP。") from None


@dataclass(frozen=True)
class ModelConfig:
    base_url: str
    model: str
    key: str = field(repr=False)
    profile: str = ""
    effort: str = "default"
    protocol: str = "default"
    label: str = ""
    limit: int | None = None


class ModelSettings:
    def __init__(self, root: Path, credential_root: Path | None = None):
        self.credential_path = (credential_root or root) / "settings.json"
        self.path = root / "settings.json"
        self.vault = WinVaultKeyring()
        self.lock = RLock()

    def account(self, url):
        identity = str(self.credential_path.resolve()).casefold() + "\n" + url
        return "TradeMemory/" + digest(identity.encode())

    def _load(self):
        data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        if "profiles" not in data:
            profiles = []
            if data.get("base_url"):
                profiles.append(dict(id="legacy", base_url=endpoint(data["base_url"]), model=data["model"],
                                     label=data["model"], limit=None, protocol="default", efforts=[], effort="default"))
            data = dict(active="legacy" if profiles else "", profiles=profiles)
        for profile in data["profiles"]:
            if (profile["protocol"] == "default"
                    and urlsplit(profile["base_url"]).hostname == "api.deepseek.com"):
                profile.update(protocol="deepseek", efforts=["off", "high", "max"])
        return data

    def _account(self, item):
        suffix = "" if item["id"] == "legacy" else "\n" + item["id"]
        return self.account(item["base_url"] + suffix)

    def profiles(self):
        with self.lock:
            data = self._load()
            for item in data["profiles"]:
                item["has_key"] = bool(self.vault.get_password(self._account(item), "api-key"))
            return data

    def config(self):
        with self.lock:
            data = self._load()
            for item in data["profiles"]:
                if item["id"] == data["active"]:
                    key = self.vault.get_password(self._account(item), "api-key")
                    return ModelConfig(item["base_url"], item["model"], key or "", item["id"],
                                       item["effort"], item["protocol"], item["label"], item.get("limit"))
            return ModelConfig("", "", "")

    def save(self, raw, model, key):
        with self.lock:
            data = self._load()
            old = next((p for p in data["profiles"] if p["id"] == data["active"]), {})
            self.update("save", {**old, "id": old.get("id",""), "base_url":raw, "model":model,
                                 "label":model, "key":key})

    def update(self, action, values):
        with self.lock:
            data = self._load()
            items = data["profiles"]
            uid = values.get("id")
            item = next((p for p in items if p["id"] == uid), None)
            if uid and not item:
                raise ValueError("配置已删除，请重新选择。")
            if action == "delete" and item:
                items.remove(item)
                if data["active"] == uid:
                    data["active"] = items[0]["id"] if items else ""
                put_json(self.path, data)
                account = self._account(item)
                if self.vault.get_password(account, "api-key"):
                    self.vault.delete_password(account, "api-key")
            elif action == "select" and item:
                if "protocol" in values:
                    protocol = values["protocol"]
                    if protocol not in EFFORTS:
                        raise ValueError("未知的思考参数协议。")
                    item.update(protocol=protocol, efforts=EFFORTS[protocol], effort="default")
                effort = values.get("effort", item["effort"])
                if effort not in ["default", *item["efforts"]]:
                    raise ValueError("此配置未启用该思考档位。")
                item["effort"] = effort
                data["active"] = uid
                put_json(self.path, data)
            elif action == "save":
                url = endpoint(values["base_url"])
                model = values["model"].strip()
                protocol = values.get("protocol", "default")
                limit = values.get("limit")
                if limit == "":
                    limit = None
                if not model or (limit is not None and (type(limit) is not int or limit < 1)):
                    raise ValueError("请填写模型名，上下文上限应为正整数。")
                efforts = values.get("efforts", [])
                if protocol not in EFFORTS or any(e not in EFFORTS[protocol] for e in efforts):
                    raise ValueError("请检查思考参数与支持档位。")
                if not item:
                    item = {"id": "legacy" if not items and not self.path.exists() else str(uuid4())}
                    items.append(item)
                previous = dict(item)
                item.update(base_url=url, model=model, label=values.get("label","").strip() or model,
                            protocol=protocol, limit=limit, efforts=efforts,
                            effort=item.get("effort") if item.get("effort") in efforts else "default")
                data["active"] = item["id"]
                account = self._account(item)
                key = values.get("key","").strip()
                old_key = self.vault.get_password(account,"api-key")
                if key:
                    self.vault.set_password(account,"api-key",key)
                try:
                    put_json(self.path,data)
                except OSError:
                    if key and old_key:
                        self.vault.set_password(account,"api-key",old_key)
                    elif key:
                        self.vault.delete_password(account,"api-key")
                    raise
                if previous.get("base_url") and previous["base_url"] != url and uid != "legacy":
                    old_account = self._account(previous)
                    if self.vault.get_password(old_account,"api-key"):
                        self.vault.delete_password(old_account,"api-key")
            else:
                raise ValueError("未知配置操作。")
            return self.profiles()

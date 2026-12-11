import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import RLock
from urllib.parse import urlsplit, urlunsplit

from dotenv import dotenv_values
from keyring.backends.Windows import WinVaultKeyring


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


class ModelSettings:
    def __init__(self, root: Path, env_file: Path | None = None):
        self.path = root / "settings.json"
        self.env = dotenv_values(env_file or Path(__file__).resolve().parents[1] / ".env",
                                 interpolate=False, encoding="utf-8-sig")
        self.vault = WinVaultKeyring()
        self.lock = RLock()

    def account(self, url):
        identity = str(self.path.resolve()).casefold() + "\n" + url
        return "TradeMemory/" + hashlib.sha256(identity.encode()).hexdigest()

    def config(self):
        with self.lock:
            data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
            raw = data.get("base_url", self.env.get("OPENAI_BASE_URL") or "")
            model = data.get("model", self.env.get("OPENAI_MODEL") or "")
            if not raw:
                return ModelConfig("", model, "")
            url = endpoint(raw)
            key = self.vault.get_password(self.account(url), "api-key")
            fallback = self.env.get("OPENAI_BASE_URL")
            if not key and fallback and endpoint(fallback) == url:
                key = self.env.get("OPENAI_API_KEY")
            return ModelConfig(url, model, key or "")

    def save(self, raw, model, key):
        url = endpoint(raw)
        if not model.strip():
            raise ValueError("模型名不能为空。")
        with self.lock:
            file = NamedTemporaryFile("w", dir=self.path.parent, encoding="utf-8", delete=False)
            tmp = Path(file.name)
            account = self.account(url)
            previous = None
            replaced_key = False
            try:
                with file:
                    json.dump({"base_url": url, "model": model.strip()}, file)
                if key.strip():
                    previous = self.vault.get_password(account, "api-key")
                    self.vault.set_password(account, "api-key", key.strip())
                    replaced_key = True
                os.replace(tmp, self.path)
            except OSError:
                if replaced_key:
                    if previous is None:
                        self.vault.delete_password(account, "api-key")
                    else:
                        self.vault.set_password(account, "api-key", previous)
                raise
            finally:
                tmp.unlink(missing_ok=True)

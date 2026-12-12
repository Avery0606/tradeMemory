"""One active Markdown document. Restores always append to its history."""
from difflib import SequenceMatcher
from uuid import uuid4

from .files import FileError, RULE


def changes(before, after):
    """Match uniquely numbered lines first. Preserve free text, including headings."""
    def partition(body):
        numbered, rest = {}, []
        lines = body.splitlines()
        ids = [match[0].upper() if (match := RULE.search(line)) else None for line in lines]
        for key, line in zip(ids, lines):
            if key and ids.count(key) == 1:
                numbered[key] = line
            elif line.strip():
                rest.append(line)
        return numbered, rest

    old, left = partition(before)
    new, right = partition(after)
    result = []

    def add(a, b):
        if a != b:
            result.append(dict(kind="修改" if a and b else "移除" if a else "新增", before=a, after=b))

    for key in dict.fromkeys([*old, *new]):
        add(old.get(key, ""), new.get(key, ""))
    for kind, a, b, c, d in SequenceMatcher(None, left, right, autojunk=False).get_opcodes():
        if kind != "equal":
            add("\n".join(left[a:b]), "\n".join(right[c:d]))
    return result


def strategy_rows(files):
    current = files.current(pin=True)
    with files.store.transaction():
        state = files.manifest()
        versions = [v for v in reversed(state["versions"]) if v["hash"]
                    and v["path"].casefold().startswith("rules/")
                    and v["path"].casefold().endswith("/交易系统.md")]
        path = current["path"] or (versions[0]["path"] if versions else "")
        rows = [v for v in versions if v["path"].casefold() == path.casefold()]
    return current, rows


def publication(files, base, content, path=None):
    if not content.strip():
        raise FileError("无法发布空策略。")
    current = files.current(pin=True)
    if current.get("id") != base or current["path"] and not base:
        raise FileError("策略版本已更新，请刷新后重试。")
    if current["content"] == content:
        raise FileError("目标内容已生效。")
    if base:
        args = dict(path=current["path"], old_text=current["content"], new_text=content)
        name = "edit"
    else:
        args = dict(path=path or "rules/我的策略/交易系统.md", content=content)
        name = "write"
    proposal = files.plan(name, args, base)
    if not proposal["main"]:
        raise FileError("目标不是交易策略。")
    return name, args, proposal


def restoration(files, target, base):
    current, versions = strategy_rows(files)
    row = next((v for v in versions if target in (v["id"], v["version"])), None)
    if not row or current.get("id") != base:
        raise FileError("目标版本不存在或当前策略已变化。")
    with files.store.transaction():
        content = files.snapshot(files.manifest(), row["id"]).decode("utf-8-sig")
    plan = publication(files, base, content, row["path"])
    return plan, dict(restored=row["id"], reason="恢复到 " + row["version"])


def publish(files, plan, attribution):
    return files.execute(*plan, str(uuid4()), attribution=attribution)["version"]

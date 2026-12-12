"""Close a previously assessed trade, then publish one versioned rule-change batch."""
import json
from typing import Literal
from uuid import uuid4

from pydantic import Field

from .judgments import Answer, RULE, structured
from ..workspace.files import FileError


class Change(Answer):
    kind: Literal["新增", "修改", "停用"]
    rule: str
    before: str
    after: str
    reason: str = Field(min_length=1)
    quote: str = Field(min_length=1)


class CloseNote(Answer):
    summary: str = Field(min_length=1)
    tags: list[str]
    changes: list[Change]


def apply_changes(body, changes, user_text, highest, source):
    edits = []
    touched = set()
    free = not RULE.search(body)
    original_lines = body.splitlines()
    for c in changes:
        if c.quote not in user_text:
            raise FileError("规则变更缺少本轮说明中的原句。")
        if c.kind == "新增":
            if c.before or c.rule or not c.after or RULE.search(c.after):
                raise FileError("新规则的编号须由工作区分配。")
            highest += 1
            rule = f"L{len(body.splitlines())+2}" if free else f"R-{highest:02}"
            after = c.after if free else f"{rule} {c.after}"
            after += f"（依据：{c.reason}；来源 {source}）"
            body += "\n\n" + after + "\n"
        else:
            rule, after = c.rule, c.after
            if free:
                if c.before not in original_lines or body.count(c.before) != 1 or not c.before.strip():
                    raise FileError("原文定位不唯一，请精确引用一行。")
                rule = "L" + str(original_lines.index(c.before) + 1)
                if rule in touched or (c.kind == "修改" and (not after or after == c.before)):
                    raise FileError("请逐行提供明确的修改内容。")
            elif (not RULE.fullmatch(rule) or rule in touched or not c.before or body.count(c.before) != 1
                    or set(RULE.findall(c.before)) != {rule}):
                raise FileError("原规则定位不唯一，未发布这批变更。")
            if not free and c.kind == "修改" and (set(RULE.findall(after)) != {rule} or after == c.before):
                raise FileError("修改须保留原编号并给出新条件。")
            if c.kind == "停用" and after:
                raise FileError("停用的规则不能带替换正文。")
            if after:
                after += f"（依据：{c.reason}；来源 {source}）"
            body = body.replace(c.before, after, 1)
            if c.kind == "停用" and rule in RULE.findall(body):
                raise FileError("正文仍有该规则的引用，请一起核对后重提。")
        touched.add(rule)
        edits.append({**c.model_dump(), "rule": rule, "after": after})
    return body, edits


async def close_trade(agent, prior, emit):
    bridge, reply = agent.bridge, agent.reply
    turn = agent.user["turn"]
    result = reply.get("close_review")
    if result is None:
        base = agent.files.current(pin=True)
        if not base.get("id"):
            raise FileError("请先建立生效交易系统。")
        origin = f"message:{agent.session}/{prior['turn']}"
        supplement = f"message:{agent.session}/{turn}"
        original = prior["assessment"]
        refs = [origin, supplement, *("material:" + i for i in original["images"])]
        parts = [{"type": "text", "text": json.dumps({"原判断": original, "本轮说明": agent.user["text"]}, ensure_ascii=False)}]
        for material in agent.user.get("attachments", []):
            refs.append(agent.append_material(parts, material["id"], material["kind"], emit, "读取收盘资料", "已载入原件"))
        refs = list(dict.fromkeys(refs))
        note = await structured(agent.config, "整理收盘复盘。只记录结果或资料不足时 changes 为空。只有用户明确提出有依据的纪律变化才生成变更。"
                                "quote 逐字摘录本轮说明。新增时 rule 和 before 留空，after 只写新条件。修改和停用时 before 精确复制原文整行（含原有编号，无编号则 rule 留空），"
                                "修改后的 after 保留原编号，停用的 after 留空。下列是当前规则资料。\n" + base["content"], parts, CloseNote)
        highest = max((int(n[2:]) for n in agent.files.historical_rules(base["path"])), default=0)
        after, edits = apply_changes(base["content"], note.changes, agent.user["text"], highest, supplement)
        changes = "\n".join(f"- {c['rule']} {c['kind']}：{c['before'] or '（新增）'} → {c['after'] or '（停用）'}。"
                            f"依据：{c['reason']}，用户原句「{c['quote']}」。" for c in edits)
        note_body = (f"# 收盘复盘\n\n摘要：{note.summary}\n\n标签：{'、'.join(note.tags)}\n\n"
                     f"原判断：{original['outcome']}，version:{original['version_id']}\n\n"
                     + ("## 规则变更提案\n" + changes + "\n\n" if edits else "")
                     + "## 原始证据\n" + "\n".join(refs))
        result = dict(base=base["id"], path=base["path"], origin=origin, supplement=supplement, refs=refs,
                      judgment_version=original["version_id"], note_path=f"reviews/收盘-{turn}.md",
                      note_body=note_body, changes=edits, after=after)
        with agent.active():
            reply["close_review"] = result
            bridge._save_reply(agent.session, reply)

    async def publish(name, args, suffix, expected=None):
        key = f"{turn}/{suffix}"
        receipt = agent.files.workflow_receipt(key)
        if receipt:
            return receipt
        call = {"id": str(uuid4()), "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}}
        saved = await agent.call(call, emit, expected_version=expected, workflow=key)
        if saved.get("failed"):
            raise FileError(saved["data"])
        return saved["version"]

    saved = await publish("write", {"path": result["note_path"], "content": result["note_body"]}, "note")
    with agent.active():
        result["note_id"] = saved["id"]
        emit("text", "收盘复盘已保存。\n")
    if not result["changes"]:
        emit("text", "本次仅记录执行结果，规则版本保持不变。")
        return
    base = bridge.open_version(result["base"])
    saved = await publish("edit", {"path": result["path"], "old_text": base["content"], "new_text": result["after"]},
                          "rules", result["base"])
    with agent.active():
        result["published"] = saved["id"]
        emit("text", f"交易系统由 {base['version']} 更新为 {saved['version']}。")

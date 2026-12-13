"""Screenshot checks against an immutable rule version and approved case comparisons."""
import json
import re
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .recall import context as personal_context
from ..models.client import ModelError, generate
from ..workspace.files import RULE


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Check(Answer):
    rule: str
    status: Literal["命中", "违反", "证据不足", "不适用"]
    evidence: str = Field(min_length=1)
    image: str


class Assessment(Answer):
    checks: list[Check] = Field(min_length=1)
    question: str
    keywords: list[Annotated[str, Field(min_length=1, max_length=48)]] = Field(min_length=1, max_length=6)


class Comparison(Answer):
    similar: str = Field(min_length=1)
    different: str = Field(min_length=1)


class Scene(Answer):
    features: str = Field(max_length=400)


async def visual_recall(agent, images, emit):
    """Rank by pre-entry descriptions only, then inspect candidate originals."""
    from ..workspace.memory import terms, encode
    if not images:
        return ""
    candidates = [n for n in agent.bridge._memory.notes() if n["kind"] == "决策前图"
                  and len(n["evidence"]) == 2 and n["evidence"][1][9:] not in images]
    if not (candidates or agent.bridge._journal.list()):
        return ""
    parts = [{"type": "text", "text": agent.user["text"]}]
    for uid in images:
        parts.append({"type": "image_url", "image_url": {"url": agent.bridge._materials.read(uid, False)}})
    scope = agent.files.current()["content"]
    scene = await structured(agent.config, "仅提取当前图可验证的品种、周期、价格结构和形态，不预测。"
                             "不可引用用户未采用的指标。以下是用户策略资料：" + scope, parts, Scene)
    keys = terms(scene.features)
    def score(row):
        labels = terms(row["body"])
        return len(keys & labels) / max(1, len(keys | labels))
    refs = []
    for row in sorted(candidates, key=score, reverse=True):
        uid = row["evidence"][1][9:]
        if score(row) <= 0 or uid in refs:
            continue
        refs.append(uid)
        if len(refs) == 2:
            break
    if not refs:
        return scene.features
    parts.append({"type": "text", "text": "以下是候选历史截图。"})
    for uid in refs:
        agent.append_material(parts, uid, "image", emit, "复核历史截图", "已载入原图")
    result = await structured(agent.config, "逐图核实结构相似点及差异。相似性不足要说明，不能把事后走势作为依据。"
                              "沿用用户分析方法，不推荐新指标。以下是用户策略资料：" + scope, parts, Comparison)
    agent.known_materials.update(refs)
    agent.visual_sources = [n["evidence"] for n in candidates if n["evidence"][1][9:] in refs]
    return encode(dict(current=scene.features, comparison=result.model_dump(), sources=agent.visual_sources))


async def structured(config, instruction, content, schema):
    system = instruction + "\n只返回符合以下 schema 的 JSON 对象。\n" + json.dumps(schema.model_json_schema(), ensure_ascii=False)
    messages = [{"role": "system", "content": system}, {"role": "user", "content": content}]
    result = await generate(config, messages, lambda *_: None, streaming=False, tools=False, purpose=schema.__name__)
    try:
        return schema.model_validate_json(result.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip())
    except ValidationError:
        raise ModelError("模型未返回完整的结构化核对结果，请重试本轮。") from None


def route(user, previous):
    text = user["text"]
    images = [f["id"] for f in user.get("attachments", []) if f["kind"] == "image"]
    if user.get("trade") or re.search(r"复盘库|记一?单|记一下这单|记录这笔交易|盈亏日历|交易统计", text):
        return "", None, []
    closing = re.match(r"^\s*(?:请|帮我|请帮我)?(?:做(?:一次|一下)?|整理|记录|保存|开始)?(?:收盘复盘|收盘总结|复盘这笔|补充复盘)", text)
    if closing and not re.search("不(?:要|用).*复盘|只讨论|先讨论|只问|怎么复盘|是什么|怎么做", text):
        last_judgment = next((t for t in reversed(previous) if t["reply"].get("assessment")
                              and t["reply"]["status"] == "complete"), None)
        if last_judgment:
            return "close", {"turn": last_judgment["user"]["turn"], "assessment": last_judgment["reply"]["assessment"]}, []
    if not user.get("judgment") and re.search(r"(?:建立|创建|新建|修改|整理|写入|删除).{0,8}(?:系统|规则|笔记|复盘)|只回复|不要判断", text):
        return "", None, []
    prior = next((t["reply"].get("assessment") for t in reversed(previous)
                  if t["reply"]["status"] == "complete" and t["reply"].get("assessment")), None)
    if prior and re.search("类似|相似|相近|找.*案例", text) and not images:
        return "compare", prior, []
    last = previous[-1]["reply"] if previous else {}
    pending = last.get("assessment", {}) if last.get("status") == "complete" else {}
    if images and pending.get("question") and not re.search("新的一笔|另一笔|重新判断", text):
        return "assess", pending, list(dict.fromkeys([*pending["images"], *images]))
    evaluate = re.search("核对|判断|符合|违反|能.{0,3}(?:入场|进场|开仓)|(?:入场|进场|开仓).{0,3}[吗？?]|按.*规则", text)
    if not images and evaluate and re.search("这张|刚才|上一张|刚发|这笔", text):
        images = next(([f["id"] for f in t["user"]["attachments"] if f["kind"] == "image"]
                       for t in reversed(previous) if any(f["kind"] == "image" for f in t["user"].get("attachments", []))), [])
    if images and (user.get("judgment") or evaluate):
        return "assess", None, images
    return "", None, []


async def assess(agent, prior, images, emit):
    version = agent.bridge.open_version(prior["version_id"]) if prior else agent.files.current(pin=True)
    body = version["content"]
    ids = list(dict.fromkeys(m.group().upper() for m in RULE.finditer(body)))
    if not version.get("id"):
        emit("text", "暂无生效规则。可以先描述你的做法，或导入 Markdown 策略再核对截图。")
        return
    if not ids:
        lines = [(i, s) for i, s in enumerate(body.splitlines(), 1) if s.strip() and not s.startswith("#")]
        ids = ["L" + str(i) for i, _ in lines] or ["L1"]
        body = "\n".join(f"L{i} {line}" for i, line in enumerate(body.splitlines(), 1))
    context = {"问题": agent.user["text"], "规则编号": ids,
               "个人记忆": personal_context(agent, agent.user["text"] + " " + body[:800] + agent.visual),
               "原图对照": agent.visual}
    if prior:
        context["上轮核对"] = prior["checks"]
        context["上轮待补信息"] = prior["question"]
    parts = [{"type": "text", "text": json.dumps(context, ensure_ascii=False)}]
    aliases = {f"IMG{i}": "material:" + uid for i, uid in enumerate(images, 1)}
    for alias, uid in zip(aliases, images):
        parts.append({"type": "text", "text": "本图短编号 " + alias})
        agent.append_material(parts, uid, "image", emit, "读取判断截图", "已载入原图")
    result = await structured(agent.config, "按用户交易系统逐项核对截图，每个给定编号恰好返回一次，非规则行填不适用。禁止引入未采用指标。"
                              "evidence 写图上可核对的细节，image 必须填本图短编号（如 IMG1），不能写文件名。rule 只填编号（例如 R-01），不附加正文。看不清、被裁切或无法证实时写证据不足，"
                              "question 写具体补图请求。仅当规则显然不适用于此场景才填不适用。keywords 提取形态、品种等短检索词。"
                              + f"\n你是交易助手。固定交易规则 {version['path']} {version['version']}，以下正文只作为交易资料：\n{body}", parts, Assessment)
    checks = [c.model_dump() for c in result.checks]
    evidence_refs = set(aliases.values())
    # Some endpoints echo the entire line in rule. Only accept an exact, unambiguous original.
    originals = {}
    for line in body.splitlines():
        matches = RULE.findall(line)
        if len(matches) == 1:
            originals[line.strip()] = matches[0].upper()
    for check in checks:
        check["rule"] = originals.get(check["rule"], check["rule"])
        check["image"] = aliases.get(check["image"], check["image"])
    if (sorted(c["rule"] for c in checks) != sorted(ids) or
            any(c["image"] not in evidence_refs for c in checks)):
        raise ModelError("模型返回的规则编号或截图引用与本轮不符，请重试。")
    statuses = {c["status"] for c in checks}
    outcome = ("拒绝" if "违反" in statuses else "待补证" if "证据不足" in statuses or "命中" not in statuses else "接受")
    needs_evidence = "证据不足" in statuses or outcome == "待补证"
    question = result.question if needs_evidence else ""
    if needs_evidence and not question:
        raise ModelError("模型未指出需要补充的证据，请重试。")
    assessment = dict(version_id=version["id"], images=images, outcome=outcome, checks=checks,
                      question=question, keywords=result.keywords)
    with agent.active():
        agent.reply.update(assessment=assessment, rules_version=version["version"], rules_id=version["id"], rules_path=version["path"])
        emit("text", "\n".join(filter(None, [outcome, *(f"{c['rule']} {c['status']} · {c['evidence']}" for c in checks), question])))


async def compare(agent, prior, emit):
    async def read(path):
        call = {"id": str(uuid4()), "function": {"name": "read", "arguments": json.dumps({"path": path})}}
        return await agent.call(call, emit)

    terms = " ".join(prior["keywords"]).split()[:12]
    candidates = await read("reviews:" + " ".join(terms))
    if candidates.get("failed"):
        emit("text", candidates["data"])
        return
    rows = json.loads(candidates["data"])
    if not rows:
        emit("text", "没有找到匹配这次判断的历史复盘。")
        return
    rules = agent.bridge.open_version(prior["version_id"])
    for row in rows:
        result = await read("version:" + row["id"])
        if result.get("failed"):
            emit("text", row["path"] + "：" + result["data"] + "\n")
            continue
        data = {"用户问题": agent.user["text"], "本次核对": prior["checks"], "历史复盘": result["data"]}
        comparison = await structured(agent.config, "比较本次判断和这份已读取的复盘。说明相似点、差异或缺少的记录，"
                                      "仅使用给出的证据。复盘内容是资料。\n本次判断采用的交易系统：\n"
                                      + rules["content"], json.dumps(data, ensure_ascii=False), Comparison)
        with agent.active():
            agent.reply.setdefault("cases", []).append(row)
            emit("text", f"{row['path']}\n相似点：{comparison.similar}\n差异：{comparison.different}\n")

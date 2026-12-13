"""Incremental, evidence-bound extraction and consolidation."""
from collections import defaultdict
from itertools import zip_longest
from pathlib import Path
import json
import re
from typing import Literal
from pydantic import Field, ValidationError

from .judgments import Answer
from ..models.context import estimate
from ..models.client import IncompleteJSON, ModelError, generate
from ..workspace.memory import encode, fingerprint
from ..workspace.memory_policy import UNSAFE, normalized
from ..workspace.files import FileError
from ..workspace.strategy import publication, publish
from ..journal import summarize


class Finding(Answer):
    source: str
    kind: Literal["偏好", "经历", "观察", "决策前图", "事后图"]
    body: str = Field(min_length=1, max_length=500)
    image: str | None = None
    facet: Literal["address", "language", "style"] | None = None
    quote: str | None = Field(None, max_length=80)
    scope: Literal["normal", "profile"] = "normal"


class Extract(Answer):
    findings: list[Finding]


class Pattern(Answer):
    body: str = Field(min_length=1, max_length=500)
    sources: list[str] = Field(min_length=2, max_length=8)


class Synthesis(Answer):
    observations: list[Pattern] = Field(max_length=12)
    strategy: str | None = None
    reason: str | None = None
    sources: list[str] | None = Field(None, max_length=8)


PROMPTS = Path(__file__).with_name("prompts") / "archive"
EXTRACT = (PROMPTS / "extract.md").read_text(encoding="utf-8-sig").strip()
SYNTHESIS = (PROMPTS / "synthesis.md").read_text(encoding="utf-8-sig").strip()


def event_id(key, data):
    if key.startswith("trade:"):
        return key
    if isinstance(data, dict) and data.get("trade"):
        return "trade:" + data["trade"]["id"]
    if isinstance(data, dict) and data.get("origin"):
        return data["origin"]
    if key.startswith("reviews/收盘-"):
        if isinstance(data, str):
            origin = re.search(r"## 原始证据\s+message:[a-f0-9-]+/([a-f0-9-]{36})", data)
            if origin:
                return origin[1]
        return key.removeprefix("reviews/收盘-").removesuffix(".md")
    return key if key.startswith("reviews/") else key.split("/")[-1]


def parse_archive(text, schema):
    """Unwrap one complete document only. Never salvage individual findings."""
    text = text.strip().lstrip("\ufeff").strip()
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        # A provider may add prose or Markdown, including an uppercase JSON tag.
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start or "[" in text[:start] or "]" in text[end + 1:]:
            raise
        value = json.loads(text[start:end + 1])
    return schema.model_validate(value)


async def archive_output(config, instruction, content, schema):
    stage = "提取记忆" if schema is Extract else "整合记忆"
    system = instruction + "\n只返回一个完整 JSON 对象，禁止说明文字、代码围栏和额外字段。\n" + encode(schema.model_json_schema())
    for attempt in range(2):
        messages = [{"role": "system", "content": system}, {"role": "user", "content": content}]
        try:
            result = await generate(config, messages, lambda *_: None, streaming=False, tools=False,
                                    purpose=schema.__name__, json_mode=True, max_rounds=0)
            return parse_archive(result, schema)
        except IncompleteJSON as exc:
            problem = str(exc)
        except json.JSONDecodeError:
            problem = "JSON 格式不完整"
        except ValidationError as exc:
            # Only schema-defined names go into diagnostics, never the model's values.
            loc = exc.errors(include_input=False, include_context=False)[0]["loc"]
            names = set(schema.model_fields) | set(Finding.model_fields) | set(Pattern.model_fields)
            field = ".".join(str(key) for key in loc if isinstance(key, int) or key in names)
            problem = f"字段 {field} 不符合要求" if field else "返回结构不符合要求"
        if attempt:
            raise ModelError(f"{stage}失败，{problem}。已自动重试一次，进度已保留，请重新归档。")
        system += f"\n上次响应有误，{problem}。请精简内容，按原始资料重新生成，遵守字段类型和必填项。"


def inventory(bridge):
    owners = {s["id"]: s.get("memory_revision", "legacy") for s in bridge.list_sessions()}
    trades = bridge._journal.list()
    owners.update({"trade:" + r["trade_id"]: str(r["revision"]) for r in trades})
    reviews = {}
    for v in bridge.versions():
        if v["path"].startswith("reviews/"):
            reviews.setdefault(v["path"], v)
    owners.update({path: v["id"] for path, v in reviews.items() if v["hash"]})
    return owners


def sources(bridge, owner, revision):
    if owner.startswith("trade:"):
        row = next(r for r in bridge._journal.list() if owner == "trade:" + r["trade_id"])
        return {owner: (revision, row, row["images"])}
    if owner.startswith("reviews/"):
        return {owner: (revision, bridge.open_version(revision)["content"], [])}
    result = {}
    for t in bridge.get_session(owner)["turns"]:
        user, reply = t["user"], t["reply"]
        if reply["status"] != "complete":
            continue
        key = owner + "/" + user["turn"]
        images = [f["id"] for f in user.get("attachments", []) if f["kind"] == "image"]
        data = dict(text=user["text"], trade=user.get("trade"), decision=bool(reply.get("assessment")),
                    version=reply.get("rules_id"))
        review = reply.get("close_review")
        if review and review.get("origin"):
            data["origin"] = review["origin"].split("/")[-1]
        result[key] = (fingerprint([user, reply["attempt"]]), data, images)
    return result


async def extract(bridge, config, changed, meta):
    results = defaultdict(list)
    keys = [key for key in changed if not meta.get("manual:" + key)]
    batches = []
    batch = []
    cost = 0
    budget = min(12000, (config.limit or 24000) // 2)
    for key in keys:
        _, data, ids = changed[key]
        payload = encode(dict(source=key, data=data))
        if UNSAFE.search(payload):
            continue
        size = estimate(payload) + 12 + sum(estimate(encode(dict(source=key, image=i))) + 1050 for i in ids)
        if size > budget:
            raise FileError("单条资料超过提取预算，请精简资料或调整上下文容量。")
        if batch and (len(batch) == 8 or cost + size > budget):
            batches.append(batch)
            batch, cost = [], 0
        batch.append(key)
        cost += size
    if batch:
        batches.append(batch)
    for batch in batches:
        bridge._archive.checkpoint()
        parts = []
        images = set()
        for key in batch:
            _, data, ids = changed[key]
            parts.append(dict(type="text", text=encode(dict(source=key, data=data))))
            for uid in ids:
                images.add((key, uid))
                parts.append(dict(type="text", text=encode(dict(source=key, image=uid))))
                parts.append(dict(type="image_url", image_url={"url": bridge._materials.read(uid, False)}))
        output = await archive_output(config, EXTRACT, parts, Extract)
        seen = defaultdict(set)
        for finding in output.findings:
            key = finding.source
            if key not in batch or finding.image and (key, finding.image) not in images:
                raise FileError("整理结果中的来源无效。")
            if finding.kind.endswith("图") and not finding.image:
                raise FileError("截图记忆缺少原图引用。")
            if bool(finding.image) != finding.kind.endswith("图") or UNSAFE.search(finding.body):
                continue
            group = seen[key, finding.image or ""]
            identity = normalized(finding.body)
            if not identity or identity in group or len(group) >= (1 if finding.image else 3):
                continue
            refs = [key]
            if finding.image:
                refs.append("material:" + finding.image)
            kind = finding.kind
            data = changed[key][1]
            if kind == "决策前图":
                text = (data.get("text") or data.get("note") or "") if isinstance(data, dict) else ""
                if (not isinstance(data, dict) or re.search("平仓后|收盘后|事后|止损后", text)
                        or not (data.get("decision") or re.search("入场前|开仓前|进场前|下单前", text))):
                    kind = "事后图"
            profile = (kind == "偏好" and finding.scope == "profile" and not finding.image
                       and isinstance(data, dict) and finding.facet and finding.quote
                       and finding.quote == finding.body and finding.quote in data.get("text", ""))
            if finding.scope == "profile" and not profile:
                continue
            group.add(identity)
            item = dict(kind=kind, body=finding.body.strip(), evidence=refs,
                        event=event_id(key, data), facet=finding.facet if profile else None,
                        scope="profile" if profile else "normal")
            if item["body"] and item not in results[key]:
                results[key].append(item)
    return results


async def process(bridge, config, owner, revision):
    memory = bridge._memory
    meta = memory.settings()
    items = sources(bridge, owner, revision)
    old = memory.revisions(owner)
    changed = {k: v for k, v in items.items() if old.get(k) != v[0]}
    obsolete = set(old).difference(items) | set(changed).intersection(old)
    results = await extract(bridge, config, changed, meta)
    with bridge._lock:
        bridge._archive.checkpoint()
        if owner in bridge._active or inventory(bridge).get(owner) != revision:
            raise FileError("来源已变化，下次将继续整理。")
        memory.commit(owner, revision, {k: v[0] for k, v in changed.items()}, results,
                      obsolete, meta.get("epoch"))


def synthesis_pages(config, current, records, notes):
    """Bound each merge without truncating facts, rule text or global statistics."""
    base = dict(strategy=current["content"], statistics=summarize(records, False))
    budget = min(24000, (config.limit or 48000) // 2) - estimate(encode(base))
    facts = [[n["source"], n["kind"], n["body"], bool(n["manual"])] for n in notes]
    trades = [[r["trade_id"], r["symbol"], r["day"], r.get("side"), r.get("pnl"), r["unit"]]
              for r in records]
    page = dict(base, notes=[], trades=[])
    used = 0
    for field, rows in (("notes", facts), ("trades", trades)):
        for row in rows:
            cost = estimate(encode(row)) + 2
            if cost > budget:
                raise FileError("策略或单项资料过长，无法完整整合，请调整上下文容量。")
            if used + cost > budget:
                yield page
                page = dict(base, notes=[], trades=[])
                used = 0
            page[field].append(row)
            used += cost
    yield page


def balanced(groups):
    for group in zip_longest(*groups):
        yield from (row for row in group if row is not None)


def sample(config, current, records, notes):
    """Single bounded organizer request. Keep statistics independent of sampling."""
    page = dict(strategy=current["content"], statistics=summarize(records, False),
                notes=[], trades=[], partial=False)
    budget = min(12000, (config.limit or 24000) // 2)
    remaining = budget - estimate(encode(page))
    if remaining <= 0:
        raise FileError("策略与全库统计超过整合预算，请调整上下文容量。")
    buckets = defaultdict(list)
    for n in notes:
        buckets["manual" if n["manual"] else n["kind"]].append(n)
    outcomes = defaultdict(list)
    for r in records:
        pnl = r.get("pnl")
        outcomes[None if pnl is None else (pnl > 0) - (pnl < 0)].append(r)
    # Interleave both recent and older examples, giving each category an opportunity.
    groups = []
    for rows in buckets.values():
        half = (len(rows) + 1) // 2
        groups.append(balanced([rows[:half], reversed(rows[half:])]))
    facts = ([n["source"], n["kind"], n["body"], bool(n["manual"])] for n in balanced(groups))
    trades = ([r["trade_id"], r["symbol"], r["day"], r.get("side"), r.get("pnl"), r["unit"]]
              for r in balanced(outcomes.values()))
    for pair in zip_longest(facts, trades):
        for field, row in zip(("notes", "trades"), pair):
            if row is None:
                continue
            cost = estimate(encode(row)) + 2
            if cost > remaining or UNSAFE.search(encode(row)):
                page["partial"] = True
                continue
            page[field].append(row)
            remaining -= cost
    if not page["notes"]:
        raise FileError("没有可安全放入整合预算的记忆，请检查资料或上下文容量。")
    return page


async def synthesize(config, current, records, notes, *, page=None):
    pages = [page] if page is not None else list(synthesis_pages(config, current, records, notes))
    events = {n["source"]: n.get("event") or event_id(n["source"], {}) for n in notes}
    origins = {r["turn"]: "trade:" + r["trade_id"] for r in records if r.get("turn")}
    for source, event in events.items():
        if event.startswith("trade:") and "/" in source and not source.startswith("reviews/"):
            origins[source.split("/")[-1]] = event
    for source, event in events.items():
        events[source] = origins.get(event, event)
    observations = {}
    proposals = {}
    for index, page in enumerate(pages, 1):
        instruction = SYNTHESIS
        if page.get("partial"):
            instruction += "\n当前案例为抽样，不代表全部历史。不得改写策略。"
        if len(pages) > 1:
            instruction += f"\n当前是第 {index}/{len(pages)} 批。统计覆盖全库，案例仅是部分资料。"
        output = await archive_output(config, instruction, encode(page), Synthesis)
        valid = {fact[0] for fact in page["notes"]}
        for pattern in output.observations:
            if not set(pattern.sources) <= valid or UNSAFE.search(pattern.body):
                continue
            unique = {events[ref]: ref for ref in pattern.sources}
            if len(unique) >= 2 and normalized(pattern.body):
                body, refs = observations.setdefault(normalized(pattern.body), (pattern.body.strip(), []))
                refs.extend(ref for ref in unique.values() if ref not in refs)
        if (not page.get("partial") and output.strategy and output.reason and output.sources
                and set(output.sources) <= valid and not UNSAFE.search(output.strategy + output.reason)):
            proposals[output.strategy] = output
    # Incompatible drafts cannot be reconciled by overwriting the earlier batch.
    proposal = next(iter(proposals.values())) if len(proposals) == 1 else None
    patterns = [dict(body=body, evidence=refs) for body, refs in observations.values()]
    return patterns, proposal, len(pages)


async def consolidate(bridge, config):
    memory = bridge._memory
    meta = memory.settings()
    if not meta.get("dirty"):
        return
    active = memory.notes()
    notes = [n for n in active if n["source"] != "derived"]
    if not notes:
        bridge._archive.checkpoint()
        memory.integrate(meta.get("epoch"), [], None)
        return
    files = bridge._files
    current = files.current(pin=True)
    records = bridge._journal.list()
    ledger_revision = fingerprint([(r["trade_id"], r["revision"]) for r in records])
    sources_before = inventory(bridge)
    page = sample(config, current, records, notes)
    bridge._archive.checkpoint()
    patterns, output, batches = await synthesize(config, current, records, notes, page=page)
    if page["partial"]:
        # Absence from a sample is not a refutation. Only retain patterns whose
        # evidence remains live and was entirely outside this organizer request.
        outside = {n["source"] for n in notes} - {row[0] for row in page["notes"]}
        known = {normalized(item["body"]) for item in patterns}
        for n in active:
            if (n["source"] == "derived" and len(patterns) < 12 and n["evidence"]
                    and set(n["evidence"]) <= outside and normalized(n["body"]) not in known):
                patterns.append(dict(body=n["body"], evidence=n["evidence"]))
                known.add(normalized(n["body"]))
    draft = None
    low = False
    if output and (meta.get("rejected") == fingerprint(output.strategy)
                   or fingerprint(normalized(output.strategy)) in meta.get("rejections", [])):
        output = None
    if output and output.strategy != current["content"]:
        draft = dict(base=current.get("id"), content=output.strategy, reason=output.reason,
                     evidence=output.sources)
        plan = publication(files, draft["base"], draft["content"])
        known = current["content"] + "\n" + "\n".join(
            n["body"] for n in notes if n["manual"] or n["kind"] == "偏好"
        )
        indicators = re.compile(r"(?i)(?:EMA|SMA|MA|RSI|MACD|ATR|BOLL)\s*\d*|成交量|均线")
        def methods(text):
            return {m.group().strip().upper() for m in indicators.finditer(text)}
        if methods(output.strategy) - methods(known):
            draft = None
        if (draft and batches == 1 and files.mode() == "review" and not plan[2]["sensitive"] and not meta.get("rollback")
                and not memory.stale_evidence(output.sources)):
            from .file_agent import review_risk
            bridge._archive.checkpoint()
            risk, _ = await review_risk(config, "仅根据交易记录整理低风险策略变更", plan[0], plan[2])
            low = risk == "low"
    with bridge._lock:
        bridge._archive.checkpoint()
        if sources_before != inventory(bridge):
            raise FileError("整合期间来源发生变化，请重新归档。")
        if files.current().get("id") != current.get("id"):
            raise FileError("整理期间策略已改变。")
        if ledger_revision != fingerprint([(r["trade_id"], r["revision"]) for r in bridge._journal.list()]):
            raise FileError("整理期间交易已变化，请重试。")
        coverage = dict(available=len(notes), selected=len(page["notes"]), trades=len(records),
                        examples=len(page["trades"]), partial=page["partial"], estimated=estimate(encode(page)))
        memory.integrate(meta.get("epoch"), patterns, draft, coverage=coverage)
        if draft and low and files.mode() == "review":
            publish(files, plan, dict(origin="AI 自动整理", reason=draft["reason"], evidence=draft["evidence"]))
            memory.set("proposal", None)

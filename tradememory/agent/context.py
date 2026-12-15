"""Stable system instructions, workspace projections and progressive tool discovery."""
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from ..models.context import estimate
from ..workspace.memory import encode

ROOT = Path(__file__).with_name("prompts")
STATIC = {name: (ROOT / f"{name}.md").read_text(encoding="utf8").strip()
          for name in ("IDENTITY", "BEHAVIOR", "MEMORY_POLICY")}
SKILLS = {p.stem: p.read_text(encoding="utf8").strip()
          for p in sorted((ROOT / "skills").glob("*.md"))}
GROUPS = {
    "strategy-analysis": ["show"],
    "chart-analysis": ["show"],
    "trade-journal": ["trade_journal", "show"],
    "trade-review": ["trade_journal", "show", "write", "edit"],
    "case-retrieval": ["trade_journal", "show"],
    "behavior-analysis": ["trade_journal", "show"],
    "strategy-evolution": ["show", "trade_journal"],
    "strategy-management": ["write", "edit", "delete", "restore_strategy", "show"],
    "memory-management": ["memory"],
}
if GROUPS.keys() != SKILLS.keys():
    raise RuntimeError("能力目录与工具配置不一致")


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Load(Request):
    skill: Literal[tuple(GROUPS)]


class Discover(Request):
    group: Literal["sources", "journal", "files", "memory", "strategy", "display"]


class Search(Request):
    query: str = ""
    category: Literal["全部", "偏好", "经历", "经验", "观察"] = "全部"


CORE = {
    "search_memory": (Search, "按关键词或类别查个人记忆及相关案例。空查询列出近期记忆。核对原话时用 read 读取 message:会话ID/消息ID。"),
    "load_skill": (Load, "加载指定能力和对应工具。"),
    "discover_tools": (Discover, "按组启用业务工具。sources 返回当前日期、来源索引、上次查询引用。"),
}


def bounded(items, budget):
    selected = []
    for item in items:
        if estimate(encode([*selected, item])) <= budget:
            selected.append(item)
    return selected


def sections(memory, current, disabled=()):
    profile, core, topics = memory.snapshot()
    strategy = {"状态": "暂无策略。用户想建立时询问整理已有方法还是从零建立。"}
    if current["content"].strip():
        strategy = {"路径": current["path"], "版本": current["version"]}
        # Only deliberately labelled synopsis fields. Never take the first N lines of rules.
        for line in current["content"].splitlines():
            label, _, value = line.lstrip("> ").partition("：")
            if label in ("核心理念", "策略摘要", "关键限制") and 0 < len(value) <= 90:
                if estimate(encode({**strategy, label: value})) <= 180:
                    strategy[label] = value
    return {
        "IDENTITY": STATIC["IDENTITY"],
        "BEHAVIOR": STATIC["BEHAVIOR"],
        "MEMORY_POLICY": STATIC["MEMORY_POLICY"],
        "SKILLS_INDEX": "\n".join(f"{key} {body.splitlines()[0]}" for key, body in SKILLS.items() if key not in disabled),
        "USER": encode(bounded(profile, 180)),
        "MEMORY": encode(dict(确认偏好=bounded(core, 400), 可查询主题=topics)),
        "STRATEGY_INDEX": encode(strategy),
    }


def discover(agent, name, args):
    if name == "load_skill":
        skill = args["skill"]
        agent.enabled.update(set(GROUPS[skill]).difference(agent.preferences.disabled_tools))
        detail = SKILLS[skill]
        if skill in {"trade-journal", "strategy-management", "trade-review"}:
            detail += "\n" + sources(agent)
        return detail
    group = args["group"]
    if group == "sources":
        return sources(agent)
    tools = {"journal": ["trade_journal", "show"], "files": ["write", "edit", "delete"],
             "memory": ["memory"], "strategy": ["restore_strategy"], "display": ["show"]}[group]
    tools = [tool for tool in tools if tool not in agent.preferences.disabled_tools]
    agent.enabled.update(tools)
    return encode(dict(enabled=tools))


def sources(agent):
    return encode(dict(today=str(date.today()), sources=agent.inventory,
                       previous_trades=agent.previous_trades, notice="历史快照，详情需重新 get"))

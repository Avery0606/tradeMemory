"""Per-workspace Agent preferences. Only fixed options enter model instructions."""
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .context import SKILLS
from ..workspace.storage import put_json

STYLES = {
    "default": "",
    "brief": "用简洁中文回复，先给结论，再列关键证据与信息缺口。",
    "detail": "详细说明结论、依据、反例与未确定的条件，分段表达。",
    "ask": "资料不足时，每次只追问一个最重要的问题。",
}
TOOLS = {
    "search_memory": "检索记忆",
    "read": "读取文档与来源",
    "write": "新建文档",
    "edit": "编辑文档",
    "delete": "删除文档",
    "trade_journal": "查询与维护复盘库",
    "memory": "维护个人记忆",
    "show": "展示交易、统计和图片",
    "restore_strategy": "恢复策略版本",
}


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    visual: bool = True
    dictate: bool = False
    speak: bool = False
    style: Literal["default", "brief", "detail", "ask"] = "default"
    disabled_skills: list[str] = Field(default_factory=list)
    disabled_tools: list[str] = Field(default_factory=list)
    mcp: str = ""

    @field_validator("disabled_skills", "disabled_tools")
    @classmethod
    def validate_names(cls, names, info):
        choices = SKILLS if info.field_name == "disabled_skills" else TOOLS
        if not set(names) <= choices.keys() or len(set(names)) != len(names):
            raise ValueError("未知或重复的能力")
        return names

    @field_validator("mcp")
    @classmethod
    def validate_mcp(cls, value):
        if not value:
            return value
        match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})(/[a-zA-Z0-9_/-]{1,120})", value)
        if not match or int(match[1]) > 65535:
            raise ValueError("请使用本机 MCP 地址")
        return value


class AgentSettings:
    def __init__(self, root):
        self.path = root / "agent.json"

    def read(self):
        if not self.path.exists():
            return Preferences()
        return Preferences.model_validate_json(self.path.read_bytes())

    def update(self, patch=None):
        data = self.read().model_dump()
        if patch is not None:
            if not isinstance(patch, dict):
                raise ValueError()
            data = Preferences.model_validate({**data, **patch}).model_dump()
            put_json(self.path, data)
        return dict(values=data, skills={k: v.splitlines()[0].lstrip("# ") for k,v in SKILLS.items()},
                    tools=TOOLS)

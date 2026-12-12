"""Local trade journal. Only approved tool proposals may mutate the ledger."""
import json
from datetime import date
from decimal import Decimal
from uuid import uuid4
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .workspace.sessions import timestamp
from .workspace.files import FileError
from .workspace.storage import put_json


class TradeCall(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    operation: Literal["search", "get", "statistics", "calendar", "create", "update", "delete"]
    trade_id: str | None = None
    revision: int | None = None
    symbol: str | None = Field(None, pattern=r"^[A-Za-z0-9._/-]{1,24}$")
    unit: str | None = Field(None, pattern=r"^[A-Za-z]{1,10}$")
    side: Literal["多", "空"] | None = None
    day: str | None = None
    entry: float | None = Field(None, gt=0)
    exit: float | None = Field(None, gt=0)
    pnl: float | None = None
    note: str | None = Field(None, max_length=4000)
    tags: list[str] | None = Field(None, max_length=20)
    images: list[str] | None = Field(None, max_length=50)
    cover: str | None = None
    add_images: list[str] | None = None
    remove_images: list[str] | None = None
    keyword: str | None = None
    start: str | None = None
    end: str | None = None
    offset: int = Field(0, ge=0)


DESCRIPTION = """复盘库。search 按交易品种、方向、日期范围 start/end、keyword 检索，每页20条。
get 按 trade_id 查详情。statistics/calendar 分单位统计。create 一单一条，必填 symbol、day(YYYY-MM-DD)、unit(盈亏币种)。
update/delete 必须先 get，传 trade_id、revision。update 仅传变化字段。add_images 追加、remove_images 移除截图。images 为完整有序附件ID列表，
cover 为其中一个ID。缺少盈亏 pnl 不推算。"""


def dump(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True)


def summarize(rows, daily):
    groups = {}
    for row in rows:
        key = (row["day"] if daily else "", row["unit"])
        groups.setdefault(key, []).append(row.get("pnl"))
    result = []
    for (day, unit), values in groups.items():
        known = [Decimal(str(v)) for v in values if v is not None]
        wins = [v for v in known if v > 0]
        losses = [v for v in known if v < 0]
        result.append(dict(day=day, unit=unit, count=len(values), known=len(known),
                           pnl=float(sum(known)) if known else None, wins=len(wins), losses=len(losses),
                           win_rate=len(wins)/len(known) if known else None,
                           payoff=float(-sum(wins)*len(losses)/(sum(losses)*len(wins))) if wins and losses else None))
    return result


class Journal:
    def __init__(self, store, materials):
        self.store = store
        self.path = store.directory.parent / "trades.json"
        self.materials = materials

    def _read(self):
        return json.loads(self.path.read_text(encoding="utf8")) if self.path.exists() else {}

    def list(self):
        with self.store.transaction():
            return sorted(self._read().values(), key=lambda r: (r["day"],r["created"]), reverse=True)

    def plan(self, args, session, turn, known):
        op = args["operation"]
        for field in ("day", "start", "end"):
            if value := args.get(field):
                if date.fromisoformat(value).isoformat() != value:
                    raise FileError("日期须为 YYYY-MM-DD。")
        old = None
        if op in ("get","update","delete"):
            with self.store.transaction():
                old = self._read().get(args.get("trade_id"))
        if op in ("get", "update", "delete") and not old:
            raise FileError("找不到该交易，请重新查询。")
        if op in ("get", "search", "statistics", "calendar"):
            path = dict(get="交易详情", search="检索交易", statistics="交易统计", calendar="盈亏日历")[op]
            if old:
                path += f" · {old['symbol']} · {old['day']}"
            return dict(path=path, stamp="", preview=dump(args), sensitive=False)
        if op != "create" and args.get("revision") != old["revision"]:
            raise FileError("交易版本不匹配，请重新获取。")
        if op == "create":
            if args.get("trade_id") or not all(args.get(k) for k in ("symbol","day","unit")):
                raise FileError("新增需提供交易品种、日期和盈亏单位，无需传 ID。")
            old = None
        row = dict(old or dict(session=session, turn=turn, images=[], tags=[]))
        for key in ("symbol","unit","side","day","entry","exit","pnl","note","tags","images","cover"):
            if key in args and op != "delete":
                row[key] = args[key]
        if args.get("add_images") or args.get("remove_images"):
            if op!="update" or "images" in args:
                raise FileError("追加或移除截图请用 update，勿同时传 images。")
            remove = set(args.get("remove_images") or [])
            if remove.difference(row["images"]):
                raise FileError("要移除的图片不属于该交易。")
            row["images"] = [i for i in row["images"] if i not in remove] + (args.get("add_images") or [])
        if not all(row.get(k) for k in ("symbol","unit","day")):
            raise FileError("品种、日期和盈亏单位不能为空。")
        row["symbol"], row["unit"] = row["symbol"].upper(), row["unit"].upper()
        row["tags"] = row.get("tags") or []
        if any(len(t)>40 for t in row["tags"]):
            raise FileError("单个标签不能超过40字。")
        previous = (old or {}).get("images", [])
        images = row["images"] = list(dict.fromkeys(row["images"] or []))
        if len(images)>50:
            raise FileError("单笔交易最多关联 50 张图片。")
        for uid in set(images)-set(previous):
            if uid not in known or self.materials.describe(uid)["kind"] != "image":
                raise FileError("只能添加当前对话中的图片附件。")
        if args.get("cover") and args["cover"] not in images:
            raise FileError("封面必须属于该笔交易。")
        if row.get("cover") not in images:
            row["cover"] = images[0] if images else None
        removed = op == "delete" or bool(set(previous)-set(images))
        verb = dict(create="新增",update="修改",delete="删除")[op]
        labels = dict(symbol="品种",day="日期",unit="盈亏单位",side="方向",entry="入场价",exit="出场价",
                      pnl="盈亏",tags="标签",note="笔记",images="关联截图",cover="封面")
        changes = []
        for field,label in labels.items():
            before, after = (old or {}).get(field), row.get(field)
            if op=="delete" or before!=after:
                prefix = (dump(before)+" → ") if op=="update" else ""
                changes.append(f"{label}　{prefix}{dump(after)}")
        if not changes:
            raise FileError("交易内容没有变化。")
        preview = "\n".join(changes)
        return dict(path=f"{verb}交易 · {row['symbol']} · {row['day']}", stamp=dump(old),
                    preview=preview+("\n保留原始附件。" if removed else ""), sensitive=removed, row=row)

    def execute(self, args, plan):
        op = args["operation"]
        uid = args.get("trade_id")
        if op in ("search","statistics","calendar","get"):
            if op == "get":
                data = next((r for r in self.list() if r["trade_id"] == uid), None)
            else:
                symbol = (args.get("symbol") or "").upper().replace("/", "")
                rows = [r for r in self.list()
                        if (args.get("start") or "") <= r["day"] <= (args.get("end") or "9999-12-31")
                        and (not args.get("symbol") or symbol == r["symbol"].replace("/", ""))
                        and all(not args.get(k) or args[k].upper()==r.get(k) for k in ("unit","side","day"))
                        and (args.get("keyword") or "").lower() in
                        " ".join([r["symbol"],r.get("note") or "",*r["tags"]]).lower()]
                offset = args.get("offset",0)
                data = (dict(total=len(rows), items=[{k:r.get(k) for k in ("trade_id","revision","symbol","side","day","unit","pnl")}
                            for r in rows[offset:offset+20]]) if op=="search" else summarize(rows,op=="calendar"))
            if data is None:
                raise FileError("交易已不存在。")
            result = dict(kind="text",data=dump(data),summary="已查询")
            if op in ("search", "get"):
                matches = data["items"] if op == "search" else [data]
                result["trades"] = [
                    {k:r.get(k) for k in ("trade_id","symbol","side","day","unit","pnl")} for r in matches
                ]
                result["summary"] = f"找到 {len(matches)} 笔交易"
            return result
        with self.store.transaction():
            ledger = self._read()
            if dump(ledger.get(uid)) != plan["stamp"]:
                raise FileError("审批期间交易已变化，请重新查询。")
            row = plan["row"]
            if op == "create":
                if any(r["turn"] == row["turn"] for r in ledger.values()):
                    raise FileError("本轮已记过一笔交易，请查询后修改或另发一条消息。")
                uid = str(uuid4())
            if op == "delete":
                del ledger[uid]
            else:
                row.setdefault("created",timestamp())
                row.update(trade_id=uid, revision=row.get("revision",0)+1)
                ledger[uid] = row
            put_json(self.path, ledger)
        return dict(kind="text",data=dump({"deleted":uid} if op=="delete" else row),
                    summary=plan["path"]+"成功",trade_id=None if op=="delete" else uid)

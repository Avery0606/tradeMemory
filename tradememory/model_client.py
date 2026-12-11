import asyncio
import base64
import json
import secrets
from io import BytesIO
from urllib.parse import urlsplit

import httpx
import openai
from PIL import Image, ImageDraw, ImageFont
from pydantic import BaseModel, ConfigDict, ValidationError


class ModelError(Exception):
    """A message safe to display in the workspace."""


def public_error(exc):
    if isinstance(exc, ModelError):
        return str(exc)
    if isinstance(exc, (openai.APITimeoutError, httpx.TimeoutException)):
        return "请求超时，请重试。"
    if isinstance(exc, openai.APIStatusError):
        descriptions = {400: "端点拒绝了请求内容或此项能力", 401: "API Key 鉴权失败",
                        402: "账户余额不足", 403: "端点拒绝访问", 404: "端点或模型不存在",
                        422: "端点无法处理请求内容", 429: "请求受到限流"}
        return f"{descriptions.get(exc.status_code, '模型服务返回错误')}（HTTP {exc.status_code}）。"
    if isinstance(exc, (openai.APIConnectionError, httpx.TransportError)):
        return "连接失败或响应流中断，请检查网络后重试。"
    return "模型请求失败，请检查设置及服务状态。"


class TokenArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


TOOLS = {"get_test_token": (TokenArgs, lambda: secrets.token_hex(4), "生成一个本地随机测试口令。")}
MAX_TOOL_ROUNDS = 4
REQUEST_TIMEOUT = 40


def history(turns, target, materials):
    messages = []
    for turn in turns:
        user, reply = turn["user"], turn["reply"]
        if user["turn"] == target:
            parts = []
            if user["text"]:
                parts.append({"type": "text", "text": user["text"]})
            for file in user.get("attachments", []):
                data = materials.read(file["id"], False)
                if file["kind"] == "image":
                    parts.append({"type": "image_url", "image_url": {"url": data}})
                else:
                    parts.append({"type": "text", "text": f"{file['name']}\n{data}"})
            messages.append({"role": "user", "content": parts if user.get("attachments") else user["text"]})
            return messages
        if reply["status"] == "complete":
            text = user["text"] or "、".join(f["name"] for f in user.get("attachments", []))
            messages.extend([{"role": "user", "content": text}, {"role": "assistant", "content": reply["text"]}])
    raise ModelError("找不到本轮消息。")


async def generate(config, messages, emit, *, streaming=True, tools=True, max_rounds=MAX_TOOL_ROUNDS):
    if not (config.key and config.model and config.base_url):
        raise ModelError("请先在模型设置中填写端点、模型名和 API Key。")
    options = {}
    if urlsplit(config.base_url).hostname == "api.deepseek.com":
        options["extra_body"] = {"thinking": {"type": "disabled"}}
    if tools:
        options["tools"] = [{"type": "function", "function": {
            "name": name, "description": desc, "parameters": args.model_json_schema()
        }} for name, (args, _, desc) in TOOLS.items()]
    async with openai.AsyncOpenAI(base_url=config.base_url, api_key=config.key, max_retries=0,
                                  http_client=httpx.AsyncClient(follow_redirects=False, timeout=REQUEST_TIMEOUT)) as client:
        for step in range(max_rounds + 1):
            await asyncio.sleep(0)
            response = await client.chat.completions.create(model=config.model, messages=messages,
                                                           stream=streaming, **options)
            calls = {}
            text = ""
            finish = None
            if streaming:
                async with response:
                    async for chunk in response:
                        if not chunk.choices:
                            continue
                        choice = chunk.choices[0]
                        finish = choice.finish_reason or finish
                        delta = choice.delta
                        if delta.content:
                            text += delta.content
                            emit("text", delta.content)
                        for item in delta.tool_calls or []:
                            call = calls.setdefault(item.index, {"id": "", "type": "function",
                                                                 "function": {"name": "", "arguments": ""}})
                            call["id"] += item.id or ""
                            if item.function:
                                call["function"]["name"] += item.function.name or ""
                                call["function"]["arguments"] += item.function.arguments or ""
            else:
                choice = response.choices[0]
                finish = choice.finish_reason
                text = choice.message.content or ""
                if text:
                    emit("text", text)
                calls = {i: c.model_dump(exclude_none=True) for i, c in enumerate(choice.message.tool_calls or [])}
            if finish == "stop" and not calls and text.strip():
                return text
            if finish != "tool_calls" or not calls:
                raise ModelError("响应流中断或回答未完整结束，请重试。")
            if step >= max_rounds:
                raise ModelError("已达到本轮工具调用次数上限。")
            messages.append({"role": "assistant", "content": text or None, "tool_calls": list(calls.values())})
            for call in calls.values():
                await asyncio.sleep(0)
                name = call["function"]["name"]
                action = {"id": call["id"], "name": name, "status": "running", "result": ""}
                emit("action", action.copy())
                if name not in TOOLS:
                    action.update(status="failed", result="未知工具")
                else:
                    schema, run, _ = TOOLS[name]
                    try:
                        args = schema.model_validate_json(call["function"]["arguments"])
                        value = await asyncio.to_thread(run, **args.model_dump())
                        action.update(status="complete", result=value)
                    except ValidationError:
                        action.update(status="failed", result="工具参数无效")
                    except Exception:
                        action.update(status="failed", result="工具执行失败")
                emit("action", action.copy())
                messages.append({"role": "tool", "tool_call_id": call["id"],
                                 "content": json.dumps({"status": action["status"], "result": action["result"]})})


def marker_image(marker):
    image = Image.new("RGB", (380, 100), "white")
    ImageDraw.Draw(image).text((20, 15), marker, font=ImageFont.load_default(size=54), fill="black")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


async def probe(config, kind):
    expected = str(secrets.randbelow(900000) + 100000)
    if kind == "text":
        content = f"仅回复以下数字：{expected}"
    elif kind == "image":
        content = [{"type": "text", "text": "仅回复图上的数字。"},
                   {"type": "image_url", "image_url": {"url": marker_image(expected)}}]
    elif kind == "tools":
        content = "调用 get_test_token 一次，然后原样输出结果中的口令。"
        expected = ""
    else:
        raise ModelError("未知检测类型。")

    def observe(event, data):
        nonlocal expected
        if event == "action" and data["status"] == "complete":
            expected = data["result"]

    answer = await generate(config, [{"role": "user", "content": content}], observe,
                            streaming=False, tools=kind == "tools")
    if not expected or expected not in answer:
        raise ModelError("端点返回了回答，但没有正确返回测试口令。")

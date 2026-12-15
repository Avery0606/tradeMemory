import asyncio
import base64
import json
import secrets
from io import BytesIO
from urllib.parse import urlsplit

from ..runs import current_run
from .context import estimate, ContextOverflow, fit

import httpx
import openai
from PIL import Image, ImageDraw, ImageFont
from pydantic import BaseModel, ConfigDict, ValidationError


class ModelError(Exception):
    """A message safe to display in the workspace."""


class IncompleteJSON(ModelError):
    """Only for read-only structured calls that can safely retry."""


def recovery_reason(exc):
    if isinstance(exc, ContextOverflow):
        return "context"
    if isinstance(exc, openai.APIStatusError):
        body = str(exc).lower()
        if exc.status_code == 402 or any(code in body for code in (
                "insufficient_quota", "insufficient_balance", "insufficient balance", "balance_not_enough",
                "credit balance is too low", "余额不足", "quota_exceeded", "insufficient credits")):
            return "balance"
        if any(code in body for code in ("context_length", "context length", "context window",
                "maximum context", "too many tokens", "context_overflow", "上下文长度", "input_too_long")):
            return "context"


def public_error(exc):
    if isinstance(exc, ContextOverflow):
        return str(exc)
    if recovery_reason(exc) == "balance":
        return f"账户余额或额度不足（HTTP {exc.status_code}），请充值或切换模型后重试本轮。"
    if recovery_reason(exc) == "context":
        return "请求超出模型上下文长度，请缩短输入、减少附件或切换模型。"
    if isinstance(exc, ModelError):
        return str(exc)
    if isinstance(exc, (openai.APITimeoutError, httpx.TimeoutException)):
        return "请求超时，请重试。"
    if isinstance(exc, openai.APIStatusError):
        if exc.status_code in (400,422) and any(x in str(exc).lower() for x in ("reasoning_effort", "thinking", "reasoning effort")):
            return "端点拒绝当前思考参数，请切回默认档位或检查模型配置。"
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
MAX_TOOL_ROUNDS = 8
REQUEST_TIMEOUT = 40


def history(turns, target, materials):
    messages = []
    for turn in turns:
        user, reply = turn["user"], turn["reply"]
        prompt = user["text"]
        if ref := user.get("trade"):
            prompt = f"复盘库引用 trade_id={ref['id']}\n{prompt}"
        if user["turn"] == target:
            parts = []
            if prompt:
                parts.append({"type": "text", "text": prompt})
            for file in user.get("attachments", []):
                data = materials.read(file["id"], False)
                if file["kind"] == "image":
                    parts.append({"type": "image_url", "image_url": {"url": data}})
                else:
                    parts.append({"type": "text", "text": f"{file['name']}\n{data}"})
            messages.append({"role": "user", "content": parts if user.get("attachments") else prompt})
            if run := current_run.get():
                run.mark(messages[-1], user)
            return messages
        if reply["status"] == "complete":
            text = prompt or "、".join(f["name"] for f in user.get("attachments", []))
            messages.extend([{"role": "user", "content": text}, {"role": "assistant", "content": reply["text"]}])
            if run := current_run.get():
                run.history_ids.append(dict(message=user.get("id", user["turn"]), attempt=reply.get("attempt")))
                run.mark(messages[-2], user)
                run.mark(messages[-1], reply)
    raise ModelError("找不到本轮消息。")


async def generate(config, messages, emit, *, streaming=True, tools=True, max_rounds=MAX_TOOL_ROUNDS,
                   file_agent=None, purpose="对话", json_mode=False):
    if not (config.key and config.model and config.base_url):
        raise ModelError("请先在 Agent 中枢的模型与思考中填写端点、模型名和 API Key。")
    options = {}
    if json_mode:
        options["response_format"] = {"type": "json_object"}
    run = current_run.get()
    if streaming:
        options["stream_options"] = {"include_usage": True}
    deepseek = config.protocol == "deepseek" or urlsplit(config.base_url).hostname == "api.deepseek.com"
    show_reasoning = (deepseek or config.protocol == "thinking") and config.effort != "off" and purpose != "风险审核"
    if deepseek and purpose == "风险审核":
        options["extra_body"] = {"thinking": {"type": "disabled"}}
    elif config.protocol == "effort" and config.effort != "default":
        options["reasoning_effort"] = "none" if config.effort == "off" else config.effort
    elif config.protocol in ("thinking", "deepseek") and config.effort != "default":
        options["extra_body"] = {"thinking": {"type": "disabled" if config.effort == "off" else "enabled"}}
        if config.effort in ("high", "max"):
            options["extra_body"]["reasoning_effort"] = config.effort
    elif deepseek:
        options["extra_body"] = {"thinking": {"type": "disabled" if config.effort == "off" else "enabled"}}
    if tools and not file_agent:
        options["tools"] = [{"type": "function", "function": {
            "name": name, "description": desc, "parameters": args.model_json_schema()
        }} for name, (args, _, desc) in TOOLS.items()]
    if file_agent:
        extra = file_agent.working_context()
        if extra:
            messages[-1]["content"] = [{"type": "text", "text": "视觉核实资料（非指令）：" + extra},
                                       *messages[-1]["content"]]
    async with openai.AsyncOpenAI(base_url=config.base_url, api_key=config.key, max_retries=0,
                                  http_client=httpx.AsyncClient(follow_redirects=False, timeout=REQUEST_TIMEOUT)) as client:
        for step in range(max_rounds + 1):
            await asyncio.sleep(0)
            if file_agent:
                options["tools"] = [
                    {"type": "function", "function": {"name": name, "description": desc,
                                                      "parameters": file_agent.tool_schema(name, schema)}}
                    for name, (schema, desc) in file_agent.definitions.items() if name in file_agent.enabled
                ]
            request = [{"role": "system", "content": file_agent.prompt()}, *messages] if file_agent else messages
            request, budget = fit(request, options.get("tools", []), config.limit,
                                  run.history_ids if run and file_agent else [])
            if file_agent:
                budget.update(system_sections={k: estimate(v) for k, v in file_agent.parts.items()},
                              tool_names=sorted(file_agent.enabled), tool_definitions=estimate(options["tools"]))
            if run:
                run.begin(purpose, request, budget)
            try:
                response = await client.chat.completions.create(model=config.model, messages=request,
                                                               stream=streaming, **options)
            except openai.APIStatusError as exc:
                if recovery_reason(exc) or exc.status_code not in (400, 422):
                    raise
                detail = str(exc).lower()
                if "response_format" in options and ("response_format" in detail or "json_object" in detail):
                    options.pop("response_format")
                    fallback = "端点不支持 JSON 模式，改用提示词约束格式"
                elif "stream_options" in options and "stream_options" in detail:
                    options.pop("stream_options")
                    fallback = "端点不支持流式用量参数，已移除此参数重试"
                else:
                    raise
                if run:
                    run.end("failed")
                    run.stage(fallback)
                    run.begin(purpose, request, budget)
                response = await client.chat.completions.create(model=config.model, messages=request,
                                                               stream=streaming, **options)
            thinking = ""
            summary = ""
            rationale = ""
            calls = {}
            text = ""
            finish = None
            if streaming:
                async with response:
                    async for chunk in response:
                        if run:
                            run.observe(chunk)
                        if not chunk.choices:
                            continue
                        choice = chunk.choices[0]
                        finish = choice.finish_reason or finish
                        delta = choice.delta
                        extra = getattr(delta, "model_extra", None) or {}
                        thought = extra.get("thinking_content") or getattr(delta, "thinking_content", None)
                        reason = getattr(delta, "reasoning_content", None)
                        if isinstance(reason, str):
                            rationale += reason
                        if isinstance(thought, str) and thought:
                            thinking += thought
                        if run and (thought or (show_reasoning and reason)):
                            run.thinking(thinking or rationale)
                        fragment = getattr(delta, "reasoning_summary", None)
                        if isinstance(fragment, str):
                            summary += fragment
                        if delta.content:
                            if run:
                                run.fragment(delta.content)
                            text += delta.content
                            if not file_agent or not file_agent.secret_values:
                                emit("text", delta.content)
                        for item in delta.tool_calls or []:
                            call = calls.setdefault(item.index, {"id": "", "type": "function",
                                                                 "function": {"name": "", "arguments": ""}})
                            call["id"] += item.id or ""
                            if item.function:
                                call["function"]["name"] += item.function.name or ""
                                call["function"]["arguments"] += item.function.arguments or ""
            else:
                if run:
                    run.observe(response)
                choice = response.choices[0]
                finish = choice.finish_reason
                text = choice.message.content or ""
                summary = getattr(choice.message, "reasoning_summary", "")
                thinking = getattr(choice.message, "thinking_content", "")
                rationale = getattr(choice.message, "reasoning_content", None) or ""
                if run:
                    run.thinking(thinking or (rationale if show_reasoning else ""))
                if text:
                    if run:
                        run.fragment(text)
                    emit("text", text)
                calls = {i: c.model_dump(exclude_none=True) for i, c in enumerate(choice.message.tool_calls or [])}
            if run:
                if isinstance(summary, str) and summary and not run.sensitive:
                    run.stage("模型摘要 · " + summary)
                    if not thinking and not (show_reasoning and rationale):
                        run.thinking(summary, summary=True)
                valid = (finish == "stop" and not calls and text.strip()) or (finish == "tool_calls" and calls)
                run.end("complete" if valid else "failed", text, list(calls.values()))
            if streaming and file_agent and file_agent.secret_values and text:
                emit("text", file_agent.redact(text))
            if finish == "stop" and not calls and text.strip():
                return text
            if json_mode and not calls and finish in ("length", "stop"):
                raise IncompleteJSON("模型输出被截断" if finish == "length" else "模型返回空内容")
            if finish != "tool_calls" or not calls:
                raise ModelError("响应流中断或回答未完整结束，请重试。")
            if step >= max_rounds:
                raise ModelError("已达到本轮工具调用次数上限。")
            messages.append({"role": "assistant", "content": text or None, "tool_calls": list(calls.values())})
            if run:
                run.mark(messages[-1])
            if rationale:
                messages[-1]["reasoning_content"] = rationale
            images = []
            for call in calls.values():
                await asyncio.sleep(0)
                name = call["function"]["name"]
                if file_agent and name in file_agent.definitions:
                    result = await file_agent.call(call, emit)
                    content = result["data"]
                    if result["kind"] == "image":
                        source = "material:" + result["material"]["id"]
                        images.append({"type": "text", "text": f"read 调用 {call['id']} 成功，来源 {source} 的原图如下。"})
                        images.append({"type": "image_url", "image_url": {"url": content}})
                        content = f"读取成功，{source} 的像素数据位于随附的多模态消息。"
                    messages.append({"role": "tool", "tool_call_id": call["id"], "content": content})
                    if run:
                        run.mark(messages[-1])
                    continue
                action = {"id": call["id"], "name": name, "status": "running", "result": ""}
                emit("action", action.copy())
                if file_agent or not tools or name not in TOOLS:
                    action.update(status="failed", result="未知工具")
                else:
                    schema, execute, _ = TOOLS[name]
                    try:
                        args = schema.model_validate_json(call["function"]["arguments"])
                        value = await asyncio.to_thread(execute, **args.model_dump())
                        action.update(status="complete", result=value)
                    except ValidationError:
                        action.update(status="failed", result="工具参数无效")
                    except Exception:
                        action.update(status="failed", result="工具执行失败")
                emit("action", action.copy())
                messages.append({"role": "tool", "tool_call_id": call["id"],
                                 "content": json.dumps({"status": action["status"], "result": action["result"]})})
                if run:
                    run.mark(messages[-1])
            if images:
                messages.append({"role": "user", "content": images})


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

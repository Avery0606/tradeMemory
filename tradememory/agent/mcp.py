"""Single local Streamable HTTP endpoint. Never forward credentials or follow redirects."""
import asyncio
import json

import httpx
from pydantic import Field

from .context import Request
from ..workspace.files import FileError


class McpCall(Request):
    tool: str = Field(default="", max_length=128)
    arguments: dict = Field(default_factory=dict)


async def exchange(endpoint, tool="", arguments=None):
    headers = {"Accept":"application/json, text/event-stream"}
    async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=6) as client:
        async def rpc(method, params, uid=None):
            data = dict(jsonrpc="2.0", method=method, params=params)
            if uid is not None:
                data["id"] = uid
            async with client.stream("POST", endpoint, headers=headers, json=data) as response:
                response.raise_for_status()
                if uid is None:
                    return
                if method == "initialize" and (sid := response.headers.get("Mcp-Session-Id")):
                    headers["Mcp-Session-Id"] = sid
                stream = response.headers.get("content-type","").startswith("text/event-stream")
                buf = bytearray()
                size = 0
                async for chunk in response.aiter_bytes():
                    size += len(chunk)
                    buf.extend(chunk)
                    if size > 512_000:
                        raise ValueError()
                    if stream:
                        while b"\n" in buf:
                            line, _, buf = buf.partition(b"\n")
                            if line.startswith(b"data:"):
                                event = json.loads(line[5:])
                                if event.get("id") == uid:
                                    return event["result"]
                payload = json.loads(buf)
                if payload["id"] != uid:
                    raise ValueError()
                return payload["result"]

        handshake = await rpc("initialize", dict(protocolVersion="2025-06-18", capabilities={},
                              clientInfo=dict(name="TradeMemory",version="1.1.0")), 1)
        if handshake["protocolVersion"] not in ("2025-03-26","2025-06-18","2025-11-25"):
            raise ValueError()
        headers["MCP-Protocol-Version"] = handshake["protocolVersion"]
        await rpc("notifications/initialized", {})
        if not tool:
            tools = []
            params = {}
            for uid in range(2, 12):
                result = await rpc("tools/list", params, uid)
                for item in result["tools"]:
                    if not isinstance(item["name"], str) or not item["name"].strip():
                        raise ValueError()
                    tools.append(dict(name=item["name"], description=item.get("description",""),
                                      inputSchema=item["inputSchema"]))
                if not result.get("nextCursor"):
                    return tools
                params = {"cursor":result["nextCursor"]}
            raise ValueError()
        result = await rpc("tools/call", dict(name=tool, arguments=arguments), 2)
        if result.get("isError"):
            raise ValueError()
        return json.dumps(result.get("structuredContent",result.get("content",[])),ensure_ascii=False)[:16000]


async def request(endpoint, **args):
    try:
        return await asyncio.wait_for(exchange(endpoint, **args), timeout=15)
    except (httpx.HTTPError, TimeoutError, ValueError, AttributeError, KeyError, TypeError) as exc:
        raise FileError("MCP 请求失败，请检查本机服务、协议和工具参数。") from exc

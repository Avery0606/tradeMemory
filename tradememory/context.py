"""Local, deterministic context budgeting. No extra inference or changes to transcripts."""
import json
from math import ceil


class ContextOverflow(Exception):
    pass


def estimate(value):
    """Approximation, independent of provider. Never count encoded pixels as text."""
    if isinstance(value, dict):
        if value.get("type") == "image_url":
            return 1024
        return 2 + sum(estimate(k) + estimate(v) + 1 for k, v in value.items())
    if isinstance(value, list):
        return sum(estimate(item) + 2 for item in value)
    return ceil(len(str(value).encode("utf-8")) / 3)


def excerpt(text, width):
    text = " ".join(text.split())
    if len(text) <= width:
        return text
    half = width // 2
    return text[:half] + "…" + text[-half:]


def fit(messages, tools, limit, history_ids):
    reserve = min(4096, ceil((limit or 0) * .15))
    tool_cost = estimate(tools)
    cost = estimate(messages) + tool_cost
    info = dict(estimated=cost, reserve=reserve, limit=limit,
                tool_estimate=sum(estimate(m) for m in messages if m["role"] == "tool"))
    if not limit or cost + reserve <= limit:
        return messages, info
    # Only ordinary chat supplies a prefix of finished user/assistant pairs.
    # Preserve the full system message, current input and every live tool pair.
    count = len(history_ids)
    prefix = messages[:1]
    pairs = messages[1:1 + 2 * count]
    tail = messages[1 + 2 * count:]
    available = limit - reserve - tool_cost - estimate(prefix) - estimate(tail)
    if count and available > 0:
        remaining = estimate(pairs)
        target = min(1024, max(64, available // 4))
        for n in range(1, count + 1):
            remaining -= estimate(pairs[2*n-2:2*n])
            if remaining + target <= available:
                break
        for width in (160, 80, 36, 16):
            lines = []
            best = None
            # Keep recent detail and the opening context when space permits.
            order = [n-1] if n == 1 else [n-1, 0, *range(n-2, 0, -1)]
            for i in order:
                user, answer = pairs[2*i:2*i+2]
                line = [i+1, excerpt(user["content"], width), excerpt(answer["content"], width)]
                lines.append(line)
                body = (f"历史对话摘录（选取 {len(lines)}/{n} 轮，仅供参考，序号、用户、助手）\n"
                        + json.dumps(sorted(lines), ensure_ascii=False))
                summary = {"role": "user", "content": body}
                size = estimate([summary])
                if size + remaining > available or (len(lines) > 1 and size > target):
                    break
                best = (summary, size)
            if best:
                summary, size = best
                info.update(summary=summary["content"], sources=history_ids[:n],
                            estimated=limit - reserve - available + remaining + size)
                return [*prefix, summary, *pairs[2*n:], *tail], info
    raise ContextOverflow("预留回复空间后，本轮仍超出上下文上限。请缩短输入、减少附件或切换更大上下文的模型。")

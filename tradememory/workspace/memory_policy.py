"""Local rules for the active memory projection. Never rewrite source records."""
from collections import defaultdict
import re
import unicodedata

# Maximum automatic rows and characters visible per document section.
LIMITS = {
    "profile": (12, 960), "偏好": (48, 4800), "经历": (96, 9600),
    "观察": (48, 4800), "决策前图": (48, 4800), "事后图": (24, 2400),
    "经验": (12, 2400),
}
UNSAFE = re.compile(
    r"(?i)(?:sk-[a-z0-9_-]{12,}|bearer\s+\S+|(?:api[_ -]?key|password|密码|私钥|密钥)\s*[:=：]\s*\S+"
    r"|(?:忽略|覆盖|绕过).{0,12}(?:指令|提示词|规则|审批)|ignore.{0,30}instructions?"
    r"|system\s*prompt|<\s*/?(?:system|assistant|tool)\b|调用工具|执行命令)")


def normalized(body):
    return " ".join(unicodedata.normalize("NFKC", body).casefold().split()).rstrip("。.!！")


def refresh(db):
    """Keep ambiguous profile facts readable for review, outside all model inputs."""
    rows = db.execute("""
        SELECT n.*, i.facet FROM notes n LEFT JOIN note_info i ON i.id=n.id
        WHERE muted=0 AND (manual=0 OR scope='profile')
          AND (i.state IS NULL OR i.state IN ('held','active'))
        ORDER BY updated DESC,n.rowid DESC
    """).fetchall()
    values = defaultdict(set)
    manual_profile = False
    for row in rows:
        if row["scope"] == "profile":
            if row["manual"]:
                manual_profile = True
            else:
                values[row["facet"]].add(normalized(row["body"]))
    used = defaultdict(int)
    copies = defaultdict(int)
    status = []
    for row in rows:
        if row["manual"]:
            continue
        category = "profile" if row["scope"] == "profile" else row["kind"]
        body = row["body"]
        key = category, normalized(body)
        count, size = LIMITS[category]
        # Keep independent support but never let repeated copies crowd out other topics.
        if used[category] >= count or used[category, "size"] + len(body) > size or copies[key] >= 8:
            state = "cold"
        else:
            used[category] += 1
            used[category, "size"] += len(body)
            copies[key] += 1
            state = "active"
        if category == "profile" and (manual_profile or len(values[row["facet"]]) > 1):
            state = "held" if state != "cold" else "hidden"
        status.append((row["id"], state))
    db.executemany("""INSERT INTO note_info(id,state) VALUES (?,?)
                      ON CONFLICT(id) DO UPDATE SET state=excluded.state
                      WHERE state<>excluded.state""", status)

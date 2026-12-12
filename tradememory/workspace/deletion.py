"""Collect immutable evidence before removing the transcript under the session lock."""
import json
from uuid import UUID

from .files import SOURCE, FileError
from .storage import digest, put_json


def impact(files, session, active):
    session = str(UUID(session))
    path = files.safe(f"sessions/{session}.jsonl")
    if not path.exists():
        return None, {}
    summary, *rows = files.store.read(session)
    messages = {m.get("id", m["turn"]): m for m in rows if m["role"] == "user"}
    attachments = {f["id"] for m in messages.values() for f in m.get("attachments", [])}
    retained, documents, images = {}, set(), set()

    def scan(name, content):
        for ref in SOURCE.finditer(content):
            material, _, owner, mid = ref.groups()
            if owner == session and mid in messages:
                retained[mid] = messages[mid]
                documents.add(name)
            if material in attachments:
                images.add(material)
                documents.add(name)

    state = files.manifest()
    paths = set()
    for version in state["versions"]:
        paths.add(version["path"])
        if version["hash"]:
            scan(version["path"], files.snapshot(state, version["id"]).decode("utf-8-sig"))
    for name in paths:
        current = files.document(name)
        if current.is_file():
            scan(name, current.read_text(encoding="utf-8-sig"))
    info = dict(id=session, title=summary["title"], turns=len(messages), documents=sorted(documents),
                references=len(retained), materials=len(attachments), cited=len(images),
                running=bool(active), waiting=bool(active and active.get("approval")))
    stamp = [info, list(messages), sorted(retained), active and active["attempt"]]
    info["revision"] = digest(json.dumps(stamp, sort_keys=True).encode())
    return info, retained


def remove(files, session, retained):
    session = str(UUID(session))
    if retained:
        put_json(files.internal(f"evidence/{session}.json"), retained)
    # The unlink is the visibility boundary. Until then the original remains authoritative.
    files.safe(f"sessions/{session}.jsonl").unlink()
    pending = False
    try:
        folder = files.internal(f"runs/{session}")
        paths = list(folder.glob("*/*.json"))
    except (OSError, FileError):
        return {"deleted": True, "cleanup_pending": True}
    for path in paths:
        try:
            turn, attempt = UUID(path.parent.name), UUID(path.stem)
            files.internal(f"runs/{session}/{turn}/{attempt}.json").unlink(missing_ok=True)
        except (OSError, ValueError, FileError):
            pending = True
    return {"deleted": True, "cleanup_pending": pending}

"""Exercise relocation with disposable data and no real credentials."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from tradememory.desktop.bridge import DesktopBridge
from tradememory.workspace.location import Location
from tradememory.workspace.sessions import SessionStore


with TemporaryDirectory() as temp, patch.dict(os.environ, LOCALAPPDATA=temp):
    parent = Path(temp).resolve()
    target = parent / "本地 资料"
    target.mkdir()
    location = Location()
    with location.open() as original:
        bridge = DesktopBridge(SessionStore(original / "sessions"), location)
        account = bridge._settings.account("https://example.org")
        session = bridge.create_session()
        memory = original / ".trade-state/memory.sqlite3"
        snapshot = memory.read_bytes()
        bridge._window = Mock()
        bridge._window.create_file_dialog.return_value = None
        assert not bridge.change_location(False)["pending"]
        bridge._window.create_file_dialog.return_value = (str(original / "rules"),)
        assert bridge.change_location(False)["notice"]
        bridge._window.create_file_dialog.return_value = (str(target),)
        assert bridge.change_location(False)["pending"] == str(target)
        assert not bridge.change_location(True)["pending"]
        location.schedule(target)
        with Location().open() as concurrent:
            assert concurrent == original and not any(target.iterdir())
        (original / "materials/late.png").write_bytes(b"late")
    with patch("tradememory.workspace.location.shutil.copyfileobj", side_effect=OSError("disk full")):
        failed = Location()
        with failed.open() as root:
            assert root == original and "disk full" in failed.notice
            assert not any(target.iterdir()) and memory.read_bytes() == snapshot
            failed.schedule(target)
    (target / "unrelated").write_text("keep")
    retry = Location()
    with retry.open() as root:
        assert root == original and (target / "unrelated").read_text() == "keep"
        (target / "unrelated").unlink()
        retry.schedule(target)
    moved = Location()
    with moved.open() as root:
        assert root == target and not any(original.iterdir())
        assert (root / ".trade-state/memory.sqlite3").read_bytes() == snapshot
        assert (root / "materials/late.png").read_bytes() == b"late"
        reopened = DesktopBridge(SessionStore(root / "sessions"), moved)
        assert reopened._settings.account("https://example.org") == account
        assert reopened.list_sessions()[0]["id"] == session["id"]
    target.rename(parent / "offline")
    try:
        with Location().open():
            raise AssertionError("missing drive silently replaced")
    except OSError:
        assert not target.exists()
    (parent / "offline").rename(target)
    for dest in (original, target):
        current = Location()
        with current.open():
            current.schedule(dest)
        with Location().open() as root:
            assert root == dest and (root / "materials/late.png").exists()
    print("Location migration, restart, refusal, cancellation, rollback and identity passed.")

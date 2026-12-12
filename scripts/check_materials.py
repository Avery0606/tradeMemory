"""Verify 022–029 with real temporary files and two fresh desktop processes."""

import base64
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import webview
from PIL import Image

from check_conversations import DesktopCheck
from tradememory.desktop import create_window


class MaterialCheck(DesktopCheck):
    def pick(self, *paths):
        root = self.cdp("DOM.getDocument")["root"]["nodeId"]
        node = self.cdp("DOM.querySelector", nodeId=root, selector="input[type=file]")["nodeId"]
        self.cdp("DOM.setFileInputFiles", nodeId=node, files=[str(p) for p in paths])

    def count(self, n):
        self.wait(f"document.querySelectorAll('.draft-files .material-card').length === {n}")

    def import_files(self):
        a = self.js("current()")
        src = self.root / "inputs"
        src.mkdir()
        other = src / "other"
        other.mkdir()
        files = [src / "chart.png", src / "photo.jpg", src / "notes.txt", src / "复盘.md", other / "notes.txt"]
        Image.new("RGB", (480, 120), "navy").save(files[0])
        Image.new("RGB", (64, 96), "orange").save(files[1])
        files[2].write_bytes("相同片段\r\n\r\n相同片段".encode("utf-8-sig"))
        files[3].write_text("交易复盘", encoding="utf-8")
        files[4].write_text("同名另一份资料", encoding="utf-8")
        self.js("""
            document.querySelector('input[type=file]').addEventListener('click', e => {
                window.pickerRequested = true; e.preventDefault();
            }, {once:true});
            document.querySelector('.compose-tools button').click();
        """)
        self.wait("window.pickerRequested === true")
        self.pick(*files)
        self.count(5)
        ids = self.js("[...document.querySelectorAll('.draft-files .material-card')].map(e=>e.dataset.material)")
        assert len(set(ids)) == 5
        for path, uid in zip(files, ids):
            meta = json.loads((self.root / "materials" / uid / "info.json").read_text(encoding="utf-8"))
            assert meta["name"] == path.name and (self.root / meta["path"]).read_bytes() == path.read_bytes()
        print("022 four formats, relative paths, duplicate names and byte-identical originals")

        invalid = src / "unsupported.pdf"
        invalid.write_text("test")
        self.pick(invalid, src / "gone.txt")
        self.wait("document.querySelector('.import-errors')?.textContent.includes('unsupported.pdf') && document.querySelector('.import-errors').textContent.includes('gone.txt')")
        self.wait("document.querySelector('.import-errors').textContent.includes('仅支持') && document.querySelector('.import-errors').textContent.includes('无法读取')")
        self.count(5)
        print("023 unsupported and missing files reported individually; valid files retained")

        self.click(".draft-files .material-card:last-child .remove-material")
        self.count(4)
        self.click(".new-chat")
        self.wait(f"current() !== {json.dumps(a)}")
        b = self.js("current()")
        self.count(0)
        self.select(a)
        self.count(4)
        self.select(b)
        print("024 removal and session-specific attachment drafts")

        target = self.js("(()=>{const r=d().getBoundingClientRect();return {x:r.x+6,y:r.y+6}})()")
        drag = dict(items=[], files=[str(files[0])], dragOperationsMask=1)
        for kind in ("dragEnter", "dragOver", "drop"):
            self.cdp("Input.dispatchDragEvent", type=kind, data=drag, **target)
        self.count(1)
        self.wait("document.querySelector('.draft-files img')?.naturalWidth > 0")
        drop_thumb = self.js("document.querySelector('.draft-files img').src")
        self.select(a)
        self.wait("document.querySelector('.draft-files img')?.naturalWidth > 0")
        assert drop_thumb == self.js("document.querySelector('.draft-files img').src")
        self.select(b)
        self.click(".remove-material")
        print("025 native browser drag and drop preserves page and matches picker preview")

        encoded = base64.b64encode(files[0].read_bytes()).decode()
        self.js(f"""
            window.pasteImage = () => {{
              const transfer = new DataTransfer();
              const bytes = Uint8Array.from(atob({json.dumps(encoded)}), c=>c.charCodeAt(0));
              transfer.items.add(new File([bytes], '截图.png', {{type:'image/png'}}));
              d().dispatchEvent(new ClipboardEvent('paste', {{bubbles:true,cancelable:true,clipboardData:transfer}}));
            }};
            pasteImage()
        """)
        self.count(1)
        self.click(".remove-material")
        self.count(0)
        allowed = self.js("""
            const clipboard = new DataTransfer(); clipboard.setData('text/plain','普通文字');
            d().dispatchEvent(new ClipboardEvent('paste',{bubbles:true,cancelable:true,clipboardData:clipboard}))
        """)
        assert allowed
        self.js("d().focus()")
        self.cdp("Input.insertText", text="普通文字")
        self.wait("d().value === '普通文字'")
        self.fill("")
        self.js("pasteImage()")
        self.count(1)
        print("026 removable clipboard image; plain text paste remains in the editor")

        uid = self.js("document.querySelector('.draft-files .material-card').dataset.material")
        self.js("document.querySelector('#diagnostics').open=true")
        self.click(".simulate input")
        self.click(".send")
        self.wait("statusOfReply() === 'failed'")
        self.click(".retry")
        self.wait("statusOfReply() === 'complete'")
        users = [r for r in self.read(b) if r.get("role") == "user"]
        assert len(users) == 1 and users[0]["text"] == "" and [f["id"] for f in users[0]["attachments"]] == [uid]
        self.select(a)
        self.send("相似消息")
        self.wait("statusOfReply() === 'complete'")
        self.send("相似消息")
        self.wait("statusOfReply() === 'complete'")
        (self.root / "checks.json").write_text(json.dumps([a, b, uid, ids[2]]))
        for file in files:
            file.unlink()  # Fixture sources are gone on the next launch.

    def reopen(self):
        a, b, uid, txt = json.loads((self.root / "checks.json").read_text())
        self.select(b)
        button = f'.message-files [data-material="{uid}"] .open-material'
        self.click(button)
        self.wait("document.querySelector('.original-image img')?.naturalWidth === 480")
        print("027 image-only message and original attachment ID survive retry and restart")
        dimensions = self.js("(()=>{const e=document.querySelector('.original-image img');return [e.width,e.height,e.naturalWidth,e.naturalHeight]})()")
        assert dimensions[0] == 4 * dimensions[1] and dimensions[2:] == [480, 120]
        self.js("const stage=document.querySelector('.original-image'); for(let i=0;i<12;i++)stage.dispatchEvent(new WheelEvent('wheel',{deltaY:-100,clientX:innerWidth/2,clientY:innerHeight/2,bubbles:true,cancelable:true}))")
        self.wait("parseInt(document.querySelector('.zoom-tools output').textContent)>100")
        self.js("window.beforePan=document.querySelector('.original-image img').style.transform")
        point = self.js("(()=>{const r=document.querySelector('.original-image').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()")
        x, y = point
        self.cdp("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", buttons=1, clickCount=1)
        self.cdp("Input.dispatchMouseEvent", type="mouseMoved", x=x+50, y=y+40, buttons=1)
        self.cdp("Input.dispatchMouseEvent", type="mouseReleased", x=x+50, y=y+40, button="left")
        self.wait("document.querySelector('.original-image img').style.transform!==beforePan")
        self.key("Escape", 27)
        self.wait("!document.querySelector('dialog[open]') && document.activeElement.matches('.open-material')")
        self.click(button)
        self.click("dialog[open] header button")
        self.wait("!document.querySelector('dialog[open]') && document.activeElement.matches('.open-material')")
        print("028 original image ratio, Escape, close button and focus restoration")

        self.select(a)
        self.click(f'.message-files [data-material="{txt}"] .open-material')
        self.wait("document.querySelector('mark')?.dataset.line === '3' && document.querySelector('mark').textContent === '相同片段'")
        self.wait("document.querySelector('mark').previousElementSibling.textContent.includes('相同片段')")
        self.click("dialog[open] header button")
        self.wait("!document.querySelector('dialog[open]') && document.activeElement.matches('.open-material')")
        for child in ("first-child", "last-child"):
            message_id = self.js(f"document.querySelector('article:{child} .message-source').id")
            self.click(f"article:{child} .message-link")
            self.wait(f"document.activeElement.id === {json.dumps(message_id)}")
        print("029 exact source line and stable IDs distinguish identical messages")


def launch(root, phase):
    window = create_window(root, sample=True)
    failures = []
    completed = []

    def check():
        try:
            test = MaterialCheck(window, root)
            test.setup()
            if phase == "import":
                test.import_files()
            else:
                test.reopen()
            completed.append(True)
        except Exception as error:
            failures.append(error)
        finally:
            window.destroy()
    webview.start(check, gui="edgechromium")
    if failures:
        raise failures[0]
    assert completed


if __name__ == "__main__":
    if len(sys.argv) == 3:
        launch(Path(sys.argv[1]), sys.argv[2])
    else:
        with TemporaryDirectory() as root:
            for phase in ("import", "reopen"):
                subprocess.run([sys.executable, __file__, root, phase], check=True, timeout=100)

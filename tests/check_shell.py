"""Exercise the actual native form, notification icon, preferences and prompt editor."""
from pathlib import Path
from tempfile import TemporaryDirectory
import time

from support.desktop import DesktopCheck, run_window
from tradememory.desktop import create_window


def check(root):
    window = create_window(root)
    bridge = window._js_api

    def verify():
        from System import Action
        from System.Windows.Forms import FormWindowState as State
        shell = bridge._shell
        t = DesktopCheck(window, root)
        t.setup()
        form = window.native
        menu = shell.tray.ContextMenuStrip
        assert shell.tray.Visible
        assert [i.Text for i in menu.Items if i.Text] == [
            "打开", "新对话", "记一单", "复盘库", "交易策略", "设置", "退出"]

        def check_menu():
            from System.Drawing import Point
            menu.Show(Point(300, 300))
            try:
                assert menu.Width >= menu.Items["strategy"].Width
                assert menu.Items["exit"].Bounds.Bottom <= menu.Height
            finally:
                menu.Close()

        def double_click():
            from System import EventArgs
            from System.Reflection import BindingFlags
            method = shell.tray.GetType().GetMethod("OnDoubleClick", BindingFlags.Instance | BindingFlags.NonPublic)
            method.Invoke(shell.tray, [EventArgs.Empty])

        form.Invoke(Action(check_menu))

        def select(name):
            form.Invoke(Action(lambda: menu.Items[name].PerformClick()))

        def wait(predicate):
            deadline = time.monotonic() + 6
            while not predicate():
                if time.monotonic() > deadline:
                    raise AssertionError("Native window state did not change")
                time.sleep(.05)

        assert str(form.FormBorderStyle) == "None"
        t.click('.window-buttons button:nth-child(2)')
        wait(lambda: form.WindowState == State.Maximized)
        print("Maximized", form.Bounds, t.js("[outerWidth,outerHeight,screen.availWidth,screen.availHeight]"))
        t.wait("!!document.querySelector('[aria-label=还原]')")
        t.click('.window-buttons button:nth-child(2)')
        wait(lambda: form.WindowState == State.Normal)
        t.click('.window-buttons button:first-child')
        wait(lambda: form.WindowState == State.Minimized)
        form.Invoke(Action(shell.show))
        wait(lambda: form.WindowState == State.Normal)
        form.Invoke(Action(form.Close))
        t.wait("!!document.querySelector('.close-window[open]')")
        t.click(".close-window input")
        t.click(".close-window .primary")
        wait(lambda: not form.Visible and shell.tray.Visible)
        assert bridge.close_preference() == "tray"
        form.Invoke(Action(double_click))
        wait(lambda: form.Visible and shell.tray.Visible)
        t.click('.window-buttons button:last-child')
        wait(lambda: not form.Visible and shell.tray.Visible)
        select("open")
        wait(lambda: form.Visible and shell.tray.Visible)
        t.fill("保留这份草稿")
        previous = t.js("current()")
        t.click('.window-buttons button:last-child')
        wait(lambda: not form.Visible and shell.tray.Visible)
        select("journal")
        wait(lambda: form.Visible and shell.tray.Visible)
        t.wait("document.querySelector('.journal').offsetWidth>0")
        select("strategy")
        t.wait("!!document.querySelector('.strategy')")
        select("trade")
        t.wait("d().value==='帮我在复盘库记一单，' && document.activeElement===d()")
        select("chat")
        t.wait("d().value==='' && document.activeElement===d()")
        t.click(f'.thread[data-session="{previous}"]')
        t.wait("d().value==='保留这份草稿'")
        select("settings")
        t.wait("!!document.querySelector('.model-settings[open]')")
        t.click("[data-tab=general]")
        t.wait("document.querySelector('#close-action').value==='tray'")
        t.js("const select=document.querySelector('#close-action');select.value='ask';select.dispatchEvent(new Event('change'))")
        wait(lambda: bridge.close_preference() == "ask")
        t.click(".model-settings header button")
        t.click("#agent-hub")
        t.click("[data-region=memory]")
        t.click(".library-open")
        t.wait("!!document.querySelector('.library nav button')")
        t.click(".library nav button:nth-child(2)")
        t.click(".library .actions button")
        t.js("const note=document.querySelector('.library textarea');note.value='## 档案\\n\\n使用中文回复';note.dispatchEvent(new Event('input'))")
        t.click(".library .actions .primary")
        t.wait("document.querySelector('.library .markdown h2')?.textContent==='档案'")
        assert bridge._memory.snapshot()[0] == ["使用中文回复"]
        doc = bridge.memory_library()[1]
        assert bridge.save_memory_document(doc["name"], "称呼小杉", doc["version"]).get("document")
        assert bridge.save_memory_document(doc["name"], "旧草稿", doc["version"]).get("error")
        assert bridge._memory.snapshot()[0] == ["称呼小杉"]
        print("Native chrome, tray restore, remembered close, prompt editing and conflict protection passed")

    run_window(window, verify)
    assert bridge._shell.menu.control.IsDisposed, "Tray menu was not released on close"


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        check(Path(folder))

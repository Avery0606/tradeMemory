"""Windows chrome and notification area. Native controls live on the Forms thread."""
import ctypes
from pathlib import Path
from threading import Thread

from .tray import TrayMenu


class WindowApi:
    def window_action(self, action):
        self._shell.dispatch(action)

    def is_maximized(self):
        from System.Windows.Forms import FormWindowState
        return self._window.native.WindowState == FormWindowState.Maximized

    def close_preference(self, choice=None):
        with self._memory.db() as db:
            if choice in ("ask", "tray", "exit"):
                self._memory.put(db, "close_action", choice)
            return self._memory.get(db, "close_action", "ask")


class Shell:
    exiting = False

    def __init__(self, window):
        self.window = window
        window.events.before_show += self.install

    def install(self):
        from System.Drawing import Icon
        from System.Windows.Forms import NotifyIcon

        form = self.window.native
        form.Icon = Icon(str(Path(__file__).resolve().parents[2] / "packaging/TradeMemory.ico"))
        self.menu = TrayMenu(form, self.menu_click)
        self.tray = NotifyIcon()
        self.tray.Text = "TradeMemory"
        self.tray.Icon = form.Icon
        self.tray.ContextMenuStrip = self.menu.control
        self.tray.DoubleClick += self.show
        self.tray.Visible = True
        form.FormClosing += self.closing
        form.FormClosed += self.dispose

    def dispose(self, sender, event):
        self.tray.Dispose()
        self.menu.dispose()

    def closing(self, sender, event):
        from System.Windows.Forms import CloseReason
        if not self.exiting and event.CloseReason == CloseReason.UserClosing and self.window.events.loaded.is_set():
            event.Cancel = True
            Thread(target=self.window.run_js, args=("window.dispatchEvent(new Event('request-close'))",),
                   daemon=True).start()

    def show(self, sender=None, event=None):
        from System.Windows.Forms import FormWindowState
        form = self.window.native
        form.Show()
        if form.WindowState == FormWindowState.Minimized:
            form.WindowState = FormWindowState.Normal
        form.Activate()

    def menu_click(self, item, event):
        action = item.Name
        if action == "exit":
            self.quit()
            return
        self.show()
        if action != "open" and self.window.events.loaded.is_set():
            script = f"window.dispatchEvent(new CustomEvent('tray-action', {{detail:'{action}'}}))"
            Thread(target=self.window.run_js, args=(script,), daemon=True).start()

    def quit(self, sender=None, event=None):
        self.exiting = True
        self.window.native.Close()

    def dispatch(self, action):
        from System import Action
        self.window.native.BeginInvoke(Action(lambda: self.perform(action)))

    def perform(self, action):
        from System.Windows.Forms import FormWindowState as State, Screen
        form = self.window.native
        if action == "exit":
            self.quit()
        elif action == "tray":
            form.Hide()
        elif action == "minimize":
            form.WindowState = State.Minimized
        elif action == "maximize":
            if form.WindowState == State.Maximized:
                form.WindowState = State.Normal
            else:
                bounds = Screen.FromControl(form).WorkingArea
                bounds.X = bounds.Y = 0
                form.MaximizedBounds = bounds
                form.WindowState = State.Maximized
        elif action in ("drag", "w", "e", "n", "nw", "ne", "s", "sw", "se"):
            user = ctypes.windll.user32
            if user.GetAsyncKeyState(1) & 0x8000:
                hit = 2 if action == "drag" else 10 + ("w", "e", "n", "nw", "ne", "s", "sw", "se").index(action)
                user.ReleaseCapture()
                user.SendMessageW(ctypes.c_void_p(form.Handle.ToInt64()), 0xA1, hit, user.GetMessagePos())

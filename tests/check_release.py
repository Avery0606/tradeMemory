"""Run the MSI payload in an empty workspace, without developer paths in the app environment."""
import base64
import ctypes
import winreg
from contextlib import contextmanager
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from support.endpoint import endpoint, frame, tool
from tradememory.models.client import marker_image
from tradememory.models.settings import ModelSettings


def respond(payload):
    messages = payload["messages"]
    last = messages[-1]
    system = messages[0]["content"]
    if payload.get("stream"):
        assert payload["thinking"]["type"]=="enabled"
        if last["role"] == "user":
            return 200, [frame(calls=[tool(0,"load_skill",'{"skill":"strategy-management"}',"s")],end="tool_calls")]
        if last["tool_call_id"] != "s":
            thought=frame()
            thought["choices"][0]["delta"]["reasoning_content"]="测试模型思考字段"
            return 200, [thought,frame("已建档。",end="stop")]
        ref = re.search(r"material:[0-9a-f-]{36}",last["content"]).group()
        args = [dict(path="rules/首版/交易系统.md",content="R-01 收盘大于100"),
                dict(path="reviews/历史.md",content="摘要：收盘突破。\n标签：突破\n" + ref + "#L2")]
        return 200, [frame(calls=[tool(i,"write",json.dumps(a),f"w{i}") for i,a in enumerate(args)],end="tool_calls")]
    if "整理收盘复盘" in system:
        body = dict(summary="收盘回落。", tags=["突破"], changes=[dict(kind="修改",rule="R-01",before="R-01 收盘大于100",
                    after="R-01 收盘大于130",reason="收盘回落",quote="确认改为大于130")])
    elif isinstance(last["content"],list):
        ref = next(p["text"] for p in last["content"] if p.get("text","").startswith("material:"))
        body = dict(checks=[dict(rule="R-01",status="违反" if "大于130" in system else "命中",evidence="收盘120",image=ref)],
                    question="",keywords=["突破"])
    else:
        body = dict(similar="均为突破。",different="收盘数值不同。")
    return 200, {"choices":[{"message":{"role":"assistant","content":json.dumps(body)},"finish_reason":"stop"}]}


def isolated_copy(msi, root, name, key):
    """Keep the original payload and installation tables, isolate product identity and destinations."""
    import msilib
    import shutil

    def guid():
        return "{" + str(uuid4()).upper() + "}"

    path = root / "isolated.msi"
    shutil.copyfile(msi, path)
    db = msilib.OpenDatabase(str(path), msilib.MSIDBOPEN_TRANSACT)
    def change(table, column, value, where=""):
        view = db.OpenView(f"UPDATE `{table}` SET `{column}`=? " + where)
        record = msilib.CreateRecord(1)
        record.SetString(1, value)
        view.Execute(record)
        view.Close()

    upgrade = guid()
    for prop, value in (("ProductCode", guid()), ("ProductName", name), ("UpgradeCode", upgrade)):
        change("Property", "Value", value, f"WHERE `Property`='{prop}'")
    change("Component", "ComponentId", guid(), "WHERE `Component`='Application'")
    for table in ("Registry", "RegLocator"):
        change(table, "Key", key)
    change("Shortcut", "Name", name)
    change("Directory", "DefaultDir", name, "WHERE `Directory`='INSTALLDIR'")
    # UpgradeCode is part of the Upgrade table primary key. Recreate the row.
    db.OpenView("DELETE FROM `Upgrade`").Execute(None)
    version = db.OpenView("SELECT `Value` FROM `Property` WHERE `Property`='ProductVersion'")
    version.Execute(None)
    msilib.add_data(db, "Upgrade", [(upgrade, None, version.Fetch().GetString(1), None, 1, None, "PREVIOUSVERSIONS")])
    version.Close()
    summary = db.GetSummaryInformation(1)
    summary.SetProperty(msilib.PID_REVNUMBER, guid())
    summary.Persist()
    db.Commit()
    return path


@contextmanager
def deploy(msi, root, install, isolated=False):
    name = "TradeMemory"
    key_path = r"Software\TradeMemory\Desktop"
    if isolated:
        name = "TM" + uuid4().hex[:6]
        key_path = "Software\\" + name
        msi = isolated_copy(msi, root, name, key_path)
        install = True
    target = root / "payload"
    target.mkdir()
    log = root / "msi.log"
    if install:
        import msilib
        db = msilib.OpenDatabase(str(msi), msilib.MSIDBOPEN_READONLY)
        query = db.OpenView("SELECT `Value` FROM `Property` WHERE `Property`='ProductCode'")
        query.Execute(None)
        code = query.Fetch().GetString(1)
        query.Close()
        del query, db
        if ctypes.windll.msi.MsiQueryProductStateW(code) != -1:
            raise RuntimeError("此版本已安装，请使用默认的隔离解包验收。")
        programs = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 2, None, 0, programs) != 0:
            raise RuntimeError("无法定位当前用户的开始菜单。")
        shortcut = Path(programs.value) / (name + ".lnk")
        if shortcut.exists():
            raise RuntimeError("已有同名快捷方式，请使用隔离解包验收。")
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path):
                raise RuntimeError("已有安装目录记录，请使用隔离解包验收。")
        except FileNotFoundError:
            pass
    action = "/i" if install else "/a"
    directory = "INSTALLDIR=" if install else "TARGETDIR="
    command = ["msiexec.exe",action,str(msi),"/qn","REBOOT=ReallySuppress","/l*v",str(log),directory + str(target)]
    result = subprocess.run(command, timeout=90)
    if result.returncode:
        raise RuntimeError(f"MSI {action} failed ({result.returncode}): " +
                           log.read_text(encoding="utf-16",errors="replace")[-2000:])
    try:
        if install:
            assert shortcut.is_file()
        exe, = target.rglob("TradeMemory.exe")
        yield exe
    finally:
        if install:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
                recorded = Path(winreg.QueryValueEx(key,"Path")[0])
            if recorded.resolve() != target.resolve():
                raise RuntimeError("安装记录不属于验收目录，停止清理。")
            subprocess.run(["msiexec.exe","/x",code,"/qn","REBOOT=ReallySuppress"],check=True,timeout=90)
            assert not shortcut.exists(), "shortcut survived uninstall"
            assert not (target / "TradeMemory.exe").exists(), "executable survived uninstall"
            print("Temporary per-user installation, shortcut and uninstall passed")


def verify(msi, exe, root, server):
    assert hashlib.sha256(exe.read_bytes()).digest() == hashlib.sha256(msi.with_name(exe.name).read_bytes()).digest()
    workspace = root / "workspace"
    (root / "history.md").write_text("# 历史复盘\n突破后收盘确认",encoding="utf-8")
    for name,value in [("chart","CLOSE 120"),("close","CLOSE 95")]:
        (root / (name + ".png")).write_bytes(base64.b64decode(marker_image(value).split(",")[1]))
    env = {k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","VIRTUAL_ENV","CONDA","NODE_","UV_"))}
    env["PATH"] = str(Path(os.environ["SystemRoot"]) / "System32") + os.pathsep + os.environ["SystemRoot"]
    env["PYTHONNOUSERSITE"] = "1"
    server.respond = respond
    try:
        for phase in ("first","restart"):
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0))
                port = sock.getsockname()[1]
            env["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = f"--remote-debugging-port={port}"
            if os.environ.get("GITHUB_ACTIONS"):
                env["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] += " --disable-gpu"
                env["WEBVIEW2_USER_DATA_FOLDER"] = str(root / "WebView2")
            process = subprocess.Popen([str(exe),"--data-dir",str(workspace)],cwd=root,env=env)
            try:
                subprocess.run(["node",str(Path(__file__).with_name("release_window.mjs")),str(port),
                                phase,str(root),server.url],check=True,timeout=200)
                inspect = (f"Get-CimInstance Win32_Process -Filter 'ParentProcessId={process.pid}' | "
                           "ForEach-Object { (Get-Process -Id $_.ProcessId).Modules | "
                           "ForEach-Object { $_.FileName } } | ConvertTo-Json -Compress")
                modules = json.loads(subprocess.check_output(["powershell.exe","-NoProfile","-Command",inspect],text=True))
                native = [Path(m) for m in modules]
                python_dll, = [p for p in native if re.fullmatch(r"python3[0-9]+\.dll",p.name,re.I)]
                bundle = python_dll.parent
                assert bundle.name.startswith("_MEI") and all(p.is_relative_to(bundle) for p in native if p.suffix.lower() == ".pyd")
                assert not any(p.is_relative_to(Path(__file__).resolve().parents[1]) for p in native)
            except subprocess.SubprocessError:
                print("Desktop exit code:", process.poll(), "workspace initialized:", workspace.exists(), flush=True)
                subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                                "Get-Process TradeMemory,msedgewebview2 -ErrorAction SilentlyContinue | "
                                "Select-Object Id,ProcessName,MainWindowTitle,Responding | Format-Table"], timeout=15)
                raise
            finally:
                # Close only the native window belonging to this onefile bootloader's child.
                script = (f"Get-CimInstance Win32_Process -Filter 'ParentProcessId={process.pid}' | "
                          "ForEach-Object { (Get-Process -Id $_.ProcessId).CloseMainWindow() | Out-Null }")
                subprocess.run(["powershell.exe","-NoProfile","-Command",script],timeout=20)
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    subprocess.run(["taskkill.exe","/PID",str(process.pid),"/T","/F"],check=True,capture_output=True)
                    process.wait(timeout=10)
                    raise AssertionError("Native window failed to close with saved exit preference")
        print("058–060 verified MSI executable, clean PATH, first run and restart")
    finally:
        cfg = ModelSettings(workspace)
        account = cfg.account(server.url)
        if cfg.vault.get_password(account,"api-key"):
            cfg.vault.delete_password(account,"api-key")


if __name__ == "__main__":
    with TemporaryDirectory() as folder, endpoint() as server:
        msi = Path(sys.argv[1]).resolve()
        with deploy(msi, Path(folder), "--install" in sys.argv, "--install-isolated" in sys.argv) as exe:
            verify(msi, exe, Path(folder), server)

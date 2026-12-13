"""Build the portable desktop executable and its per-user Windows Installer package."""
import argparse
import subprocess
import sys
import tomllib
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5


ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"


def guid(name):
    return "{" + str(uuid5(NAMESPACE_URL, "tradememory/windows/" + name)).upper() + "}"


def installer(version):
    import msilib as msi
    from msilib import schema, sequence

    path = DIST / f"TradeMemory-{version}-x64.msi"
    db = msi.init_database(str(path), schema, "TradeMemory", guid("product/" + version), version, "TradeMemory")
    msi.add_tables(db, sequence)
    cab = msi.CAB("TradeMemory.cab")
    feature = msi.Feature(db, "Desktop", "TradeMemory", "TradeMemory Desktop", 1)
    target = msi.Directory(db, cab, None, str(DIST), "TARGETDIR", "SourceDir")
    local = msi.Directory(db, cab, target, ".", "LocalAppDataFolder", ".")
    programs = msi.Directory(db, cab, local, ".", "Programs", "Programs")
    app = msi.Directory(db, cab, programs, ".", "INSTALLDIR", "TradeMem|TradeMemory")
    msi.Directory(db, cab, target, ".", "ProgramMenuFolder", ".")
    app.start_component("Application", feature, 4, uuid=guid("component"))
    file_id = app.add_file("TradeMemory.exe")
    msi.add_data(db, "Registry", [("InstallPath", 1, r"Software\TradeMemory\Desktop", "Path", "[INSTALLDIR]", "Application")])
    msi.add_data(db, "RegLocator", [("ExistingInstallPath", 1, r"Software\TradeMemory\Desktop", "Path", 2)])
    msi.add_data(db, "AppSearch", [("INSTALLDIR", "ExistingInstallPath")])
    db.OpenView("UPDATE `Component` SET `KeyPath`='InstallPath' WHERE `Component`='Application'").Execute(None)
    msi.add_data(db, "Shortcut", [("TradeMemoryStart", "ProgramMenuFolder", "TradeMem|TradeMemory", "Application",
                                   f"[#{file_id}]", None, None, None, None, None, 1, "INSTALLDIR")])
    msi.add_data(db, "Property", [("UpgradeCode", guid("upgrade")), ("ARPNOMODIFY", "1")])
    msi.add_data(db, "Upgrade", [(guid("upgrade"), None, version, None, 1, None, "PREVIOUSVERSIONS")])
    msi.add_data(db, "Property", [("SecureCustomProperties", "PREVIOUSVERSIONS")])
    db.OpenView("UPDATE `InstallExecuteSequence` SET `Sequence`=1520 WHERE `Action`='RemoveExistingProducts'").Execute(None)
    cab.commit(db)
    db.Commit()
    print(path, flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--msi-only", action="store_true")
    args = parser.parse_args()
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    if not args.msi_only:
        subprocess.run(["npm.cmd", "--prefix", "web", "run", "build"], cwd=ROOT, check=True)
        subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed",
                        "--icon", str(ROOT / "packaging/TradeMemory.ico"), "--name", "TradeMemory", "--specpath", "build", "--paths", str(ROOT),
                        "--add-data", f"{ROOT / 'packaging/TradeMemory.ico'};packaging",
                        "--add-data", f"{ROOT / 'web/dist'};web/dist", "--collect-all", "webview",
                        "--add-data", f"{ROOT / 'tradememory/agent/prompts'};tradememory/agent/prompts",
                        "--collect-all", "pythonnet", "--collect-all", "clr_loader",
                        "--hidden-import", "webview.platforms.winforms", "--hidden-import", "webview.platforms.edgechromium",
                        "packaging/launcher.py"], cwd=ROOT, check=True)
    installer(version)


if __name__ == "__main__":
    main()

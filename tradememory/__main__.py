import argparse
from pathlib import Path

from contextlib import nullcontext

from .workspace.location import Location
from .workspace.storage import initialize_data_dir


def main() -> int:
    parser = argparse.ArgumentParser(description="TradeMemory desktop workspace")
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--check", action="store_true", help="initialize storage and exit")
    args = parser.parse_args()
    try:
        location = None if args.data_dir else Location()
        workspace = location.open() if location else nullcontext(initialize_data_dir(args.data_dir))
        with workspace as root:
            print(f"TradeMemory ready. Data: {root}", flush=True)
            if not args.check:
                from .desktop import run_desktop

                run_desktop(root, location)
    except (OSError, ValueError, KeyError, TypeError) as error:
        if not args.check:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, f"无法打开工作区，请检查数据盘和存储位置。\n{error}", "TradeMemory", 16)
        parser.exit(1, f"TradeMemory: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

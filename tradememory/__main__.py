import argparse
from pathlib import Path

from .workspace.storage import default_data_dir, initialize_data_dir


def main() -> int:
    parser = argparse.ArgumentParser(description="TradeMemory desktop workspace")
    parser.add_argument("--data-dir", type=Path, default=default_data_dir())
    parser.add_argument("--check", action="store_true", help="initialize storage and exit")
    args = parser.parse_args()
    try:
        root = initialize_data_dir(args.data_dir)
        print(f"TradeMemory ready. Data: {root}", flush=True)
        if not args.check:
            from .desktop import run_desktop

            run_desktop(root)
    except OSError as error:
        parser.exit(1, f"TradeMemory: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

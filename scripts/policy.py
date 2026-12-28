"""Pin or roll back an offline snapshot. Serving remains fixed."""

import argparse
from pathlib import Path

from tensorshift.routing.adaptive import read_snapshot, rollback, write_snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--pin", type=Path)
    choice.add_argument("--rollback", action="store_true")
    args = parser.parse_args()
    args.file.parent.mkdir(parents=True, exist_ok=True)
    if args.pin:
        write_snapshot(args.file, read_snapshot(args.pin))
    else:
        rollback(args.file)
    print("Offline snapshot", read_snapshot(args.file).snapshot_id)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit("No compatible snapshot or previous revision.") from None

"""Verify the exact M08/R03 file roster from the reviewed local rc1 archive."""

import json
import sys
from pathlib import Path


def main(directory: Path) -> None:
    acceptance = json.loads(Path("dist/acceptance.json").read_bytes())
    if acceptance["revision"] != "5c520760a77a1346c322e4c112d8ace80cfcfefd":
        raise ValueError("Unexpected rc1 reference")
    files = acceptance["walkthrough"]["byte_identical"]
    if {study: len(names) for study, names in files.items()} != {
        "mock-v1": 7,
        "predictive-v1": 8,
    }:
        raise ValueError("Unexpected rc1 study roster")
    for study, names in files.items():
        for name in names:
            if (
                Path(name).name != name
                or (directory / study / name).read_bytes()
                != (Path("reports") / study / name).read_bytes()
            ):
                raise ValueError(f"Different archived result in {study}")
        print(study, len(names), "byte-identical files")


if __name__ == "__main__":
    main(Path(sys.argv[1]))

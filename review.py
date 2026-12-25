"""Print a hiring snapshot comparison using local JSON input."""

import argparse
import json
from pathlib import Path
import sys

from signals import review


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", type=Path, default=Path(__file__).with_name("example.json"))
    args = parser.parse_args()
    try:
        report = review(json.loads(args.file.read_text(encoding="utf-8")))
    except (OSError, TypeError, ValueError) as exc:
        print(f"Invalid review file: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

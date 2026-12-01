"""Command-line interface for H-ROTS."""

import argparse
import json
from pathlib import Path
import sys

from . import __version__, convert, decode, parse, serialize


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="h-rots", description="Convert HTML tables into semantic RAG records."
    )
    parser.add_argument("input", nargs="?", default="-", help="UTF-8 input file, or - for stdin")
    parser.add_argument("-o", "--output", default="-", help="UTF-8 output file, or - for stdout")
    parser.add_argument("--mode", choices=("fullpath", "compact", "json", "decode"), default="fullpath",
                        help="decode reads Compact text and writes JSON")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    try:
        raw = sys.stdin.buffer.read().decode("utf-8-sig") if args.input == "-" else Path(args.input).read_text(encoding="utf-8-sig")
        if args.mode == "json":
            result = json.dumps(parse(raw), ensure_ascii=False, indent=2)
        elif args.mode == "decode":
            result = json.dumps(decode(raw), ensure_ascii=False, indent=2)
        elif args.mode == "compact":
            result = serialize(parse(raw), mode="compact")
        else:
            result = convert(raw, mode="fullpath")
        if args.output == "-":
            sys.stdout.buffer.write((result + "\n").encode("utf-8"))
        else:
            Path(args.output).write_text(result + "\n", encoding="utf-8")
    except (OSError, ValueError) as exc:
        parser.exit(2, f"h-rots: {exc}\n")
    return 0

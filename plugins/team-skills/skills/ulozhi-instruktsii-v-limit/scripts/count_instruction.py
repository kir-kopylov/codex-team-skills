#!/usr/bin/env python3
"""Считает объём неизменённого текста UTF-8 по выбранной единице."""

import argparse
from pathlib import Path
import sys


def measure(text: str, unit: str) -> int:
    if unit == "codepoints":
        return len(text)
    if unit == "utf16":
        return len(text.encode("utf-16-le")) // 2
    if unit == "bytes":
        return len(text.encode("utf-8"))
    raise ValueError("Неизвестная единица измерения")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Посчитать объём точного текста UTF-8 вместе с переводами строк."
    )
    parser.add_argument("file", help="Файл UTF-8 или дефис для стандартного ввода.")
    parser.add_argument("--unit", required=True, choices=("codepoints", "utf16", "bytes"))
    parser.add_argument("--limit", type=int, help="Предельный размер.")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 0:
        parser.error("Лимит не может быть отрицательным.")
    try:
        raw = sys.stdin.buffer.read() if args.file == "-" else Path(args.file).read_bytes()
        text = raw.decode("utf-8")
    except (OSError, UnicodeError):
        print("Не удалось прочитать текст UTF-8.", file=sys.stderr)
        return 2
    size = measure(text, args.unit)
    suffix = "" if args.limit is None else f"; лимит: {args.limit}; запас: {args.limit - size}"
    print(f"Объём: {size}{suffix}")
    return int(args.limit is not None and size > args.limit)


if __name__ == "__main__":
    raise SystemExit(main())

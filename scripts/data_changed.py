"""So sánh file JSON dữ liệu trong working tree với bản trong HEAD, bỏ qua các key chỉ là timestamp.

Dùng: python3 scripts/data_changed.py FILE [--ignore KEY ...]
Exit 0 = có thay đổi đáng commit; exit 1 = không đổi (hoặc chỉ khác key bị bỏ qua).
Khi chỉ khác timestamp, working file được khôi phục về bản HEAD (xoá diff rác).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any


def strip_keys(data: Any, ignore: set[str]) -> Any:
    """Bỏ các key ở cấp gốc (updated_at...) — không đệ quy để không đụng dữ liệu trận."""
    if isinstance(data, dict):
        return {k: v for k, v in data.items() if k not in ignore}
    return data


def meaningful_change(old_text: str | None, new_text: str, ignore: set[str]) -> bool:
    if old_text is None:
        return True
    try:
        old = strip_keys(json.loads(old_text), ignore)
        new = strip_keys(json.loads(new_text), ignore)
    except ValueError:
        return old_text != new_text
    return old != new


def head_text(path: str) -> str | None:
    r = subprocess.run(["git", "show", f"HEAD:{path}"], capture_output=True, text=True, encoding="utf-8")
    return r.stdout if r.returncode == 0 else None


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: data_changed.py FILE [--ignore KEY ...]", file=sys.stderr)
        return 2
    path = argv[0]
    ignore = {"updated_at"}
    if "--ignore" in argv:
        ignore = set(argv[argv.index("--ignore") + 1:])
    p = Path(path)
    if not p.is_file():
        return 1
    new_text = p.read_text(encoding="utf-8")
    old_text = head_text(path)
    if meaningful_change(old_text, new_text, ignore):
        return 0
    subprocess.run(["git", "checkout", "--", path], check=True)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""So sánh file JSON dữ liệu trong working tree với một bản trong git (HEAD hoặc --ref).

Dùng: python3 scripts/data_changed.py FILE [--ref REF] [--ignore KEY ...] [--volatile]

Exit 0 = có thay đổi đáng kể; exit 1 = không đổi; exit 2 = sai tham số.

Hai mức so sánh:
  * mặc định: chỉ bỏ qua các key root trong --ignore (mặc định `updated_at`). Dùng để quyết định có
    PUBLISH lên nhánh data không — `*_fetched_at` của scores.json điều khiển quota nên phải được lưu lại.
  * --volatile: bỏ thêm các trường chỉ là số liệu/thời điểm đồng bộ (views_count, last_synced, ...,
    live_fetched_at, request_count). Dùng để quyết định có DEPLOY Pages không.

Chỉ khi REF là HEAD, không dùng --volatile và file chỉ khác timestamp thì working file được khôi phục về HEAD.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

# Trường chỉ đổi theo thời điểm đồng bộ / lượt xem — không đáng để deploy lại site (xoá ở mọi độ sâu).
VOLATILE_ANY_DEPTH = frozenset({"views_count", "last_synced", "created_at", "updated_at"})
# Trường root điều khiển throttle quota của scores.json (vẫn publish, nhưng không cần deploy).
VOLATILE_ROOT = frozenset({"fixtures_fetched_at", "live_fetched_at", "request_count"})


def strip_keys(data: Any, ignore: set[str]) -> Any:
    """Bỏ các key ở cấp gốc (updated_at...) — không đệ quy để không đụng dữ liệu trận."""
    if isinstance(data, dict):
        return {k: v for k, v in data.items() if k not in ignore}
    return data


def strip_volatile(data: Any) -> Any:
    """Bỏ trường biến động: key root của VOLATILE_ROOT và key của VOLATILE_ANY_DEPTH ở mọi độ sâu."""
    def walk(x: Any) -> Any:
        if isinstance(x, dict):
            return {k: walk(v) for k, v in x.items() if k not in VOLATILE_ANY_DEPTH}
        if isinstance(x, list):
            return [walk(i) for i in x]
        return x

    if isinstance(data, dict):
        data = {k: v for k, v in data.items() if k not in VOLATILE_ROOT}
    return walk(data)


def meaningful_change(
    old_text: str | None, new_text: str, ignore: set[str], volatile: bool = False
) -> bool:
    if old_text is None:
        return True
    try:
        old = strip_keys(json.loads(old_text), ignore)
        new = strip_keys(json.loads(new_text), ignore)
    except ValueError:
        return old_text != new_text
    if volatile:
        old, new = strip_volatile(old), strip_volatile(new)
    return old != new


def head_text(path: str, ref: str = "HEAD") -> str | None:
    r = subprocess.run(["git", "show", f"{ref}:{path}"], capture_output=True, text=True, encoding="utf-8")
    return r.stdout if r.returncode == 0 else None


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--ref", default="HEAD")
    ap.add_argument("--ignore", nargs="+", default=["updated_at"], metavar="KEY")
    ap.add_argument("--volatile", action="store_true", help="bỏ thêm trường biến động (mức quyết định deploy)")
    return ap


def main(argv: list[str]) -> int:
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as e:  # argparse thoát code 2 khi sai tham số
        return int(e.code or 0)
    p = Path(args.file)
    if not p.is_file():
        return 1
    new_text = p.read_text(encoding="utf-8")
    old_text = head_text(args.file, args.ref)
    if meaningful_change(old_text, new_text, set(args.ignore), args.volatile):
        return 0
    if args.ref == "HEAD" and not args.volatile:
        subprocess.run(["git", "checkout", "--", args.file], check=True)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""Bỏ object lồng trong matches.json, chạy ngay trước khi publish."""
import json
from pathlib import Path

from sportsh_lib import slim_match


def main():
    path = Path("matches.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    data["results"] = [slim_match(m) for m in data["results"]]
    tmp = path.with_suffix(".tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)  # lỗi giữa chừng không để lại .tmp
    print("slim:", len(data["results"]), "trận,", path.stat().st_size, "bytes")


if __name__ == "__main__":
    main()

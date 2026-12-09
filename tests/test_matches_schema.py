"""Schema/contract test cho matches.json (dạng rút gọn, vẫn nhận dạng lồng cũ) — offline."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_f = ROOT / "matches.json"
if not _f.is_file():  # snapshot nằm ở nhánh data; CI chạy scripts/pull_data.sh trước
    pytest.skip("matches.json không có (chưa pull từ nhánh data)", allow_module_level=True)
DATA = json.loads(_f.read_text(encoding="utf-8"))
RESULTS = DATA["results"]


def test_envelope():
    assert isinstance(DATA, dict)
    assert isinstance(RESULTS, list) and RESULTS
    assert DATA["count"] == len(RESULTS)
    datetime.fromisoformat(DATA["updated_at"].replace("Z", "+00:00"))


def test_required_fields_and_types():
    for r in RESULTS:
        assert isinstance(r["id"], int), r.get("id")
        assert isinstance(r["status"], str) and r["status"], r["id"]
        datetime.fromisoformat(str(r["start_time"]).replace("Z", "+00:00"))
        for k in ("home_team", "away_team"):
            assert r.get(f"{k}_name") or (r.get(k) or {}).get("name"), (r["id"], k)
        assert r.get("sport_slug") or (r.get("sport") or {}).get("slug"), r["id"]
        assert "tournament_name" in r or isinstance(r.get("tournament"), dict), r["id"]


def test_ids_unique():
    ids = [r["id"] for r in RESULTS]
    assert len(ids) == len(set(ids))


def test_optional_fields_types_when_present():
    expect = {"pin_order": int, "commentators": list, "commentator_streams": list, "sync_source": str}
    for r in RESULTS:
        for k, t in expect.items():
            if k in r and r[k] is not None:
                assert isinstance(r[k], t), (r["id"], k, type(r[k]).__name__)

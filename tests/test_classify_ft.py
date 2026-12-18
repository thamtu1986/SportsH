"""classify(): nguồn ghi hết giờ (FT/AET/PEN…) ở trường thời gian thì trận đã xong, dù cờ live của nguồn còn kẹt."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

HTML = (Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="cần Node.js")


def _extract(name: str) -> str:
    i = HTML.index(f"function {name}(")
    depth, k = 0, HTML.index("{", i)
    while True:
        c = HTML[k]
        depth += c == "{"
        depth -= c == "}"
        k += 1
        if depth == 0:
            return HTML[i:k]


def cat(m):
    src = (
        "const LIVE_FLAG_MAX_MIN = 720, LIVE_FLAG_STALE_MIN = 360, PLACEHOLDER_STALE_MIN = {};"
        "const sportSlug = () => 'football'; const hardLiveMaxMin = () => 200, softLiveMaxMin = () => 150;"
        "const scoreIsPlaceholder = () => false; const channelsSnapshotStale = () => false;\n"
        + _extract("classify")
        + "\nconsole.log(JSON.stringify(classify(JSON.parse(process.argv[1]))));"
    )
    r = subprocess.run(["node", "-e", src, json.dumps(m)], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def start_ago(minutes: int) -> str:
    import datetime as dt
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_ft_text_with_stuck_live_flag_is_done():
    m = {"status": "live", "_liveFlag": True, "match_time": "FT", "start_time": start_ago(160)}
    assert cat(m) == "done"


def test_other_full_time_texts_are_done():
    for t in ("AET", "PEN", "Full Time", "Kết thúc", "Hết giờ"):
        assert cat({"status": "live", "_liveFlag": True, "match_time": t, "start_time": start_ago(150)}) == "done", t


def test_running_clock_or_half_time_stays_live():
    for t in ("45'", "67", "HT", "90+3'"):
        assert cat({"status": "live", "_liveFlag": True, "match_time": t, "start_time": start_ago(60)}) == "live", t


def test_soop_bida_is_not_affected_by_match_time_text():
    m = {"_source": "soop_bida", "status": "live", "match_time": "FT", "start_time": start_ago(30)}
    assert cat(m) == "live"

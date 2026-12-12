"""Cờ LIVE của Giờ Vàng: pipeline (apply_live_flags) + client (classify) bằng Node."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from sportsh_lib import apply_live_flags  # noqa: E402

NOW = datetime(2026, 12, 12, 2, 38, tzinfo=timezone.utc)
HTML = (Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")


def mk(blv, start, **kw):
    return {"source": "giovang", "blv": blv, "start_time": start, **kw}


def test_live_suffix_becomes_flag_and_is_stripped():
    it = mk("Riko + Cầy LIVE", "2026-12-11T21:00:00Z")
    st = apply_live_flags([it], now=NOW)
    assert st == {"live": 1, "not_live": 0}
    assert it["blv"] == "Riko + Cầy"
    assert it["live_flag"] is True and it["match_status"] == "live" and it["status"] == "live"


def test_past_start_without_live_is_flagged_not_live():
    it = mk("Cú", "2026-12-12T01:00:00Z")  # 98 phút trước
    apply_live_flags([it], now=NOW)
    assert it["live_flag"] is False


def test_within_grace_or_future_is_untouched():
    a = mk("Cú", "2026-12-12T02:20:00Z")  # 18 phút trước
    b = mk("Cú", "2026-12-12T05:00:00Z")
    apply_live_flags([a, b], now=NOW)
    assert "live_flag" not in a and "live_flag" not in b


def test_other_sources_and_existing_live_status_untouched():
    c = {"source": "cola", "blv": "X LIVE", "start_time": "2026-12-12T01:00:00Z"}
    d = mk("Cú", "2026-12-12T01:00:00Z", match_status="live")
    apply_live_flags([c, d], now=NOW)
    assert "live_flag" not in c and c["blv"] == "X LIVE"
    assert "live_flag" not in d


def _extract(name):
    i = HTML.index(f"function {name}(")
    depth, k = 0, HTML.index("{", i)
    while True:
        c = HTML[k]
        depth += c == "{"
        depth -= c == "}"
        k += 1
        if depth == 0:
            return HTML[i:k]


@pytest.mark.skipif(shutil.which("node") is None, reason="cần Node.js")
def test_classify_trusts_flag_over_time_windows():
    src = (
        "const sportSlug = () => 'boxing'; const isLongEvent = () => false;\n"
        "const PLACEHOLDER_STALE_MIN = {}; const scoreIsPlaceholder = () => false;\n"
        + HTML[HTML.index("    const LIVE_FLAG_MAX_MIN"):HTML.index("    function softLiveMaxMin")]
        + _extract("softLiveMaxMin") + "\n" + _extract("hardLiveMaxMin") + "\n" + _extract("classify")
        + "\nconst now = Date.now();"
          "\nconst at = (min) => new Date(now - min * 60000).toISOString();"
          "\nconst o = (flag, min, status) => ({_external: true, _liveFlag: flag, status, start_time: at(min), match_time: ''});"
          "\nconsole.log(JSON.stringify(["
          "classify(o(true, 338, 'live')), classify(o(true, -22, 'live')), classify(o(true, 800, 'live')),"
          "classify(o(false, 98, 'scheduled')), classify(o(false, 400, 'scheduled')),"
          "classify(o(null, 338, 'live'))]));"
    )
    r = subprocess.run(["node", "-e", src], capture_output=True, text=True, check=True)
    assert json.loads(r.stdout) == ["live", "live", "done", "soon", "done", "done"]

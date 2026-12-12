"""Giờ Vàng live.json: pipeline (giovang_live) + overlay phía client (Node)."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from giovang_live import apply_live, parse_live  # noqa: E402

HTML = (ROOT / "index.html").read_text(encoding="utf-8")
SAMPLE = json.loads((ROOT / "tests" / "data_samples" / "giovang_live.sample.json").read_text(encoding="utf-8"))


def stream(home, away, start, **kw):
    return {"source": "giovang", "home": home, "away": away, "start_time": start, **kw}


def test_parse_live_reads_teams_score_and_flag():
    fx = parse_live(SAMPLE)
    assert len(fx) == 5 and all(f["live"] for f in fx)
    nba = next(f for f in fx if f["home"] == "Boston Celtics")
    assert (nba["hs"], nba["as"]) == (62, 50)
    assert next(f for f in fx if f["home"] == "Los Angeles Kings")["home"] == "Los Angeles Kings"  # đã bỏ khoảng trắng thừa


def test_apply_live_overrides_stale_score_and_marks_live():
    it = stream("Boston Celtics", "San Antonio Spurs", "2026-12-12T01:00:00Z", home_score=28, away_score=21, match_status="live")
    st = apply_live([it], parse_live(SAMPLE))
    assert st["matched"] == 1
    assert (it["home_score"], it["away_score"]) == (62, 50) and it["live_flag"] is True


def test_apply_live_handles_swapped_order_session_names_and_long_boxing():
    boxing = stream("Anthony Joshua", "Tyson Fury", "2026-12-11T21:00:00Z")
    wtt = stream("WTT Finals 2026", "Day 4 · Session 07", "2026-12-12T03:00:00Z")
    nhl = stream("Los Angeles Kings", "San Jose Sharks", "2026-12-12T03:00:00Z")
    apply_live([boxing, wtt, nhl], parse_live(SAMPLE))
    assert boxing["live_flag"] and wtt["live_flag"] and nhl["live_flag"]
    assert (boxing["home_score"], boxing["away_score"]) == (0, 0)


def test_apply_live_ignores_other_sources_wrong_time_and_other_matches():
    cola = {"source": "cola", "home": "Boston Celtics", "away": "San Antonio Spurs", "start_time": "2026-12-12T01:00:00Z"}
    late = stream("Boston Celtics", "San Antonio Spurs", "2026-12-12T05:00:00Z")
    other = stream("Henry", "Collard", "2026-12-12T01:00:00Z")
    apply_live([cola, late, other], parse_live(SAMPLE))
    assert "live_flag" not in cola and "live_flag" not in late and "live_flag" not in other


def test_parse_live_tolerates_garbage():
    assert parse_live(None) == [] and parse_live({"response": "x"}) == [] and parse_live({"response": [1, {}]}) == []


def test_pipeline_wired_fail_safe():
    src = (ROOT / "scripts" / "fetch_channels.py").read_text(encoding="utf-8")
    assert "giovang_live" in src and 'print("WARN giovang_live"' in src
    assert src.index("giovang_live:") < src.index("apply_live_flags(streams")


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
def test_client_overlay_updates_score_status_and_never_goes_backwards():
    consts = HTML[HTML.index("    const GV_MATCH_TOL_MS"):HTML.index("    let gvOverlay")]
    src = (
        "const normTeamKey = (s) => String(s||'').toLowerCase().normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').replace(/[^a-z0-9]+/g,' ').trim();\n"
        + consts + _extract("gvBuildOverlay") + "\n" + _extract("gvNameMatch") + "\n" + _extract("applyGvOverlay")
        + "\nconst J = JSON.parse(process.argv[1]); const now = Date.now();"
          "\nconst ov = gvBuildOverlay(J, now);"
          "\nconst t = (s) => Date.parse(s);"
          "\nconst L = ["
          "{home_team_name:'Boston Celtics',away_team_name:'San Antonio Spurs',start_time:'2026-12-12T01:00:00Z',status:'live',home_score:28,away_score:21},"
          "{home_team_name:'Tyson Fury',away_team_name:'Anthony Joshua',start_time:'2026-12-11T21:00:00Z',status:'finished'},"
          "{home_team_name:'WTT Finals 2026',away_team_name:'Day 4 Session 07',start_time:'2026-12-12T03:00:00Z',status:'scheduled'},"
          "{home_team_name:'Boston Celtics',away_team_name:'San Antonio Spurs',start_time:'2026-12-12T01:00:00Z',status:'live',home_score:70,away_score:60},"
          "{home_team_name:'Henry',away_team_name:'Collard',start_time:'2026-12-12T01:00:00Z',status:'scheduled'}];"
          "\nconst ch = applyGvOverlay(L, ov, now);"
          "\nconsole.log(JSON.stringify({ch, nba:[L[0].home_score,L[0].away_score], box:[L[1].status,L[1]._liveFlag], wtt:[L[2].status,L[2]._liveFlag],"
          " keep:[L[3].home_score,L[3].away_score], none:[L[4].status,L[4]._liveFlag||null]}));"
    )
    # đặt "bây giờ" quanh 02:38Z bằng cách làm mới ts overlay; TTL tính theo Date.now() nên truyền now thật cho cả hai
    r = subprocess.run(["node", "-e", src, json.dumps(SAMPLE)], capture_output=True, text=True, check=True)
    out = json.loads(r.stdout)
    assert out["ch"] is True
    assert out["nba"] == [62, 50]
    assert out["box"] == ["live", True] and out["wtt"] == ["live", True]
    assert out["keep"] == [70, 60]            # tỷ số mới hơn không bị kéo lùi
    assert out["none"] == ["scheduled", None]


def test_client_poll_wired():
    assert "startGvPoll();" in HTML and "applyGvOverlay(allMatches, gvOverlay, Date.now());" in HTML
    assert 'document.visibilityState === "visible"' in HTML


def test_gv_type_assigns_sport_when_league_has_no_keyword():
    from sportsh_lib import assign_sports
    it = stream("Tyson Fury", "Anthony Joshua", "2026-12-11T21:00:00Z", league="Battle of Britain", name="04:00 - 12/12 | Tyson Fury VS Anthony Joshua (Battle of Britain) | Riko + Cầy LIVE")
    apply_live([it], parse_live(SAMPLE))
    assert it["gv_type"] == "vothuat"
    assign_sports([it])
    assert it["sport_slug"] == "boxing" and it["sport_basis"] == "source_type"


def test_league_rules_for_weight_class_superlega_and_motorsport():
    from sportsh_lib import detect_sport
    assert detect_sport(league="Unified World Light Heavyweight Championship") == "boxing"
    assert detect_sport(league="Italy SuperLega") == "volleyball"
    assert detect_sport(league="Fia Awards 2026") == "other"
    assert detect_sport(league="Hạng Nhất Việt Nam") is None
    assert detect_sport(league="Ngoại hạng Anh", home="Lightweight FC") is None  # tên đội không kích hoạt luật giải


def test_player_failure_message_lists_each_cdn_host():
    assert "tried.log" in HTML and "hlsFailMessage(code, origin, tried.size, tried.log)" in HTML
    assert "lỗi mạng/CORS" in HTML

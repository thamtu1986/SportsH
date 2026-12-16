"""Gom thẻ cùng trận (cùng đội + cùng giờ khác nguồn), đối chiếu tỷ số giữa nguồn, và FT.  Chạy mã thật trong index.html bằng Node."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

HTML = (Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="cần Node.js")


def _fn(name: str) -> str:
    i = HTML.index(f"function {name}(")
    depth, k = 0, HTML.index("{", i)
    while True:
        c = HTML[k]
        depth += c == "{"
        depth -= c == "}"
        k += 1
        if depth == 0:
            return HTML[i:k]


def _code() -> str:
    pre = HTML[HTML.index("const _normMemo"):HTML.index("/** Khóa nới lỏng")]
    block = HTML[HTML.index("    // Một đội không thể đá hai trận cùng giờ"):HTML.index("    function dedupeExternalMatches")]
    return pre + "\n".join(_fn(n) for n in ("_teamMarkers", "_dice", "_teamCompat", "_sameFixtureMatch")) + "\n" + block


def run(matches, reconcile=False):
    js = (
        "const sportSlug = m => m.sport || 'football'; const scoreIsStale = m => !!m._stale;\n"
        + _code()
        + "\nconst L = JSON.parse(process.argv[1]); teamSlots = buildTeamSlots(L);"
        + ("reconcileScores(L); console.log(JSON.stringify(L));" if reconcile else
           "console.log(JSON.stringify(clusterFixtures(L).map(g => g.map(m => L.indexOf(m)))));")
    )
    r = subprocess.run(["node", "-e", js, json.dumps(matches)], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def T(h, a, src, t="2026-12-14T15:15:00Z", **kw):
    return {"home_team_name": h, "away_team_name": a, "_source": src, "start_time": t, **kw}


def test_same_team_same_kickoff_two_sources_is_one_fixture():
    # ca thực: "Mil-Mugan FK" = "İmişli FK"; "Masr" = "ZED FC"
    assert run([T("FC Neftci Baku", "Mil-Mugan FK", "cola"), T("FC Neftci Baku", "İmişli FK", "gavang")]) == [[0, 1]]
    g = run([T("Masr", "Petrojet", "chuoichien", "2026-12-14T15:00:00Z"),
             T("ZED FC", "Petrojet", "gavang", "2026-12-14T15:00:00Z"),
             T("ZED FC", "Petrojet", "saoke", "2026-12-14T15:00:00Z")])
    assert g == [[0, 1, 2]]


def test_no_false_merge_generic_name_same_source_other_time_other_sport():
    assert run([T("Al Ahli", "Quantum Hawks", "cola"), T("Al Ahli", "Wxyz Dmpq", "gavang")]) == [[0], [1]]       # tên chung chung
    assert run([T("Petrojet", "Alpha Wolves", "cola"), T("Petrojet", "Zxcv Bnml", "cola")]) == [[0], [1]]         # cùng nguồn
    assert run([T("FC Neftci Baku", "Aaaa Bbbb", "cola"), T("FC Neftci Baku", "Zxcv Bnml", "gavang", "2026-12-14T16:00:00Z")]) == [[0], [1]]
    assert run([T("FC Neftci Baku", "Aaaa Bbbb", "cola"), T("FC Neftci Baku", "Zxcv Bnml", "gavang", sport="basketball")]) == [[0], [1]]


def test_ambiguous_when_a_source_lists_the_team_twice_at_the_same_time():
    ms = [T("Petrojet", "Quantum Hawks", "cola"), T("Petrojet", "Bjorn Zulu", "cola"), T("Petrojet", "Wxyz Dmpq", "gavang")]
    g = run(ms)
    assert [1, 2] not in g and [0, 2] not in g


def test_score_reconciliation_takes_the_higher_total_and_orients_it():
    x = T("Senegal U17", "France U17", "xoiche", "2026-12-14T12:30:00Z", home_score=0, away_score=0)
    y = T("Pháp U17", "Senegal U17", "gavang", "2026-12-14T12:30:00Z", home_score=0, away_score=1)   # đảo chiều
    out = run([x, y], reconcile=True)
    assert (out[0]["home_score"], out[0]["away_score"]) == (1, 0)


def test_missing_score_is_filled_and_stale_source_is_not_a_donor():
    x = T("Lyon Rovers", "Basel Hawks", "xoiche", "2026-12-14T12:30:00Z", home_score=None, away_score=None)
    y = T("Lyon Rovers", "Basel Hawks", "cola", "2026-12-14T12:30:00Z", home_score=3, away_score=1)
    assert (run([x, y], reconcile=True)[0]["home_score"], run([x, y], reconcile=True)[0]["away_score"]) == (3, 1)
    a = T("Lyon Rovers", "Basel Hawks", "xoiche", "2026-12-14T12:30:00Z", home_score=1, away_score=0, _stale=True)
    b = T("Lyon Rovers", "Basel Hawks", "cola", "2026-12-14T12:30:00Z", home_score=0, away_score=0)
    out = run([a, b], reconcile=True)
    assert (out[1]["home_score"], out[1]["away_score"]) == (0, 0)


def test_multiview_candidates_keep_same_fixture_adjacent_and_cdn_hint_present():
    seg = HTML[HTML.index("function mvBuildCandidates"):HTML.index("function mvOptLabel")]
    assert "clusterFixtures(part)" in seg
    assert "digitalcdn" in HTML
    assert "Luồng này lấy từ «" in HTML
    assert "teamSlots = buildTeamSlots(allMatches);\n        reconcileScores(allMatches);" in HTML


def test_abbreviation_utd_and_vietnamized_name_merge_cards():
    # ca thực: "Yangon Utd vs Sơn Vương" (Cola) và "Yangon United vs Shan United" (Gà Vàng)
    assert run([T("Yangon Utd", "Sơn Vương", "cola"), T("Yangon United", "Shan United", "gavang")]) == [[0, 1]]
    # chỉ riêng tên Việt hoá cũng đủ nhận ra đối thủ
    assert run([T("Yangon United", "Sơn Vương", "cola"), T("Yangon United", "Shan United", "gavang")]) == [[0, 1]]

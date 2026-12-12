"""findScoreOverlay (chỉ mục + nhớ đệm) phải cho kết quả GIỐNG HỆT bản tham chiếu cũ và nhanh hơn rõ rệt."""
from __future__ import annotations

import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "index.html").read_text(encoding="utf-8")
REF = (ROOT / "tests" / "data_samples" / "score_overlay_reference.js").read_text(encoding="utf-8")
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="cần Node.js")


def _new_block() -> str:
    i = HTML.index("    // Chuẩn hoá tên đội có nhớ đệm")
    return HTML[i:HTML.index("    function applyScoreOverlay(m) {")]


def _run(block: str, data: dict) -> dict:
    src = (
        "const sportSlug=()=>'football'; let scoreOverlay=[];\n" + block +
        "\nconst D=JSON.parse(require('fs').readFileSync(0,'utf8')); scoreOverlay=D.s; const t=Date.now();"
        "\nconst out=D.m.map(m=>{const r=findScoreOverlay(m);return r?[r.item.home,r.item.away,r.swapped]:null});"
        "\nconsole.log(JSON.stringify({ms:Date.now()-t,out}));"
    )
    r = subprocess.run(["node", "-e", src], input=json.dumps(data), capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def _dataset(n_items=300, seed=7):
    rnd = random.Random(seed)
    names = [f"Club{c}{k}" for c in "ABCDEFGHIJ" for k in range(40)] + ["Dep. Alaves", "Deportivo Alaves", "Ajax FC", "Ajax", "Real Sociedad B", "Real Sociedad"]
    leagues = ["La Liga", "Premier League", "Serie A", "V-League", "Bundesliga"]
    items, matches = [], []
    for _ in range(n_items):
        h, a = rnd.sample(names, 2)
        lg, day = rnd.choice(leagues), rnd.randint(8, 12)
        items.append({"home": h, "away": a, "league": lg, "date": f"2026-12-{day:02d}", "home_score": rnd.randint(0, 4), "away_score": rnd.randint(0, 4), "status": "FT"})
        base = {"start_time": f"2026-12-{day:02d}T12:00:00Z", "tournament_name": lg}
        matches.append({"home_team_name": h, "away_team_name": a, **base})            # khớp thẳng
        matches.append({"home_team_name": a, "away_team_name": h, **base})            # đảo chiều
        matches.append({"home_team_name": h + " FC", "away_team_name": a.upper(), **base})  # nới lỏng
        matches.append({"home_team_name": h, "away_team_name": a, "start_time": f"2026-12-{day:02d}T12:00:00Z", "tournament_name": "Khác"})  # sai giải
        matches.append({"home_team_name": h, "away_team_name": a, "tournament_name": lg})  # không giờ
    matches.append({"home_team_name": "Alaves", "away_team_name": "Ajax", "start_time": "2026-12-10T12:00:00Z", "tournament_name": "La Liga"})
    return {"m": matches, "s": items}


def test_new_matches_reference_exactly():
    d = _dataset()
    ref, new = _run(REF, d), _run(_new_block(), d)
    assert sum(1 for x in ref["out"] if x) > 200          # không phải so khớp rỗng
    assert new["out"] == ref["out"]


def test_new_is_much_faster_than_reference():
    d = _dataset(n_items=600)
    ref, new = _run(REF, d), _run(_new_block(), d)
    assert new["out"] == ref["out"]
    assert new["ms"] * 3 < max(ref["ms"], 30), (ref["ms"], new["ms"])


def test_xoiche_pages_fetched_in_parallel_when_count_known():
    assert "Promise.allSettled(pages.map((u) => fetchJson(u)))" in HTML
    assert 'u.searchParams.set("page", String(n));' in HTML
    assert "Math.min(8, Math.ceil(data.count / more.length))" in HTML
    assert "safetyLoop === 0 && !allMatches.length" in HTML   # không vẽ lại bằng riêng trang 1 khi đã có snapshot

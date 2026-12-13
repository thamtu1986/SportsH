"""sortMatches() trong index.html chạy bằng Node: live (mới bắt đầu nhất) → sắp tới (gần nhất) → đã kết thúc."""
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


def order(matches):
    src = (
        "const classify = (m) => m.cat; const sportSlug = (m) => m.sport || 'football';"
        "const hasWatchableStream = (m) => !!m.link;\n"
        + _extract("sortMatches")
        + "\nconst L = JSON.parse(process.argv[1]);"
          "\nconsole.log(JSON.stringify(sortMatches(L).map(m => m.id)));"
    )
    r = subprocess.run(["node", "-e", src, json.dumps(matches)], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def mk(i, cat, start, **kw):
    return {"id": i, "cat": cat, "start_time": start, **kw}


def test_live_newest_first_then_soon_nearest_then_done_last():
    ms = [
        mk("done_old", "done", "2026-12-10T01:00:00Z"),
        mk("soon_far", "soon", "2026-12-10T20:00:00Z"),
        mk("live_old", "live", "2026-12-10T07:00:00Z"),
        mk("done_new", "done", "2026-12-10T05:00:00Z"),
        mk("live_new", "live", "2026-12-10T09:30:00Z"),
        mk("soon_near", "soon", "2026-12-10T12:00:00Z"),
    ]
    assert order(ms) == ["live_new", "live_old", "soon_near", "soon_far", "done_new", "done_old"]


def test_finished_with_link_does_not_outrank_live_without_link():
    """Hành vi cũ xếp 'có link' lên trước mọi thứ → trận FT có link nằm trên trận live không link."""
    ms = [mk("ft_link", "done", "2026-12-10T05:00:00Z", link=True),
          mk("live_nolink", "live", "2026-12-10T08:00:00Z")]
    assert order(ms) == ["live_nolink", "ft_link"]


def test_missing_start_time_goes_to_end_of_its_group():
    ms = [mk("live_none", "live", None), mk("live_t", "live", "2026-12-10T08:00:00Z"), mk("done", "done", "2026-12-10T01:00:00Z")]
    assert order(ms) == ["live_t", "live_none", "done"]


def test_link_first_within_each_state_group_but_state_order_kept():
    """Trong cùng nhóm trạng thái, trận đã có link lên trước dù bắt đầu sớm/muộn hơn; nhóm trạng thái vẫn live → sắp tới → xong."""
    ms = [
        mk("live_nolink_new", "live", "2026-12-10T09:30:00Z"),
        mk("live_link_old", "live", "2026-12-10T07:00:00Z", link=True),
        mk("soon_nolink_near", "soon", "2026-12-10T12:00:00Z"),
        mk("soon_link_far", "soon", "2026-12-10T20:00:00Z", link=True),
        mk("done_link", "done", "2026-12-10T01:00:00Z", link=True),
    ]
    assert order(ms) == ["live_link_old", "live_nolink_new", "soon_link_far", "soon_nolink_near", "done_link"]


def test_ties_prefer_link_then_football():
    t = "2026-12-10T08:00:00Z"
    ms = [mk("b_nolink", "live", t), mk("a_link_tennis", "live", t, link=True, sport="tennis"),
          mk("c_link_football", "live", t, link=True)]
    assert order(ms) == ["c_link_football", "a_link_tennis", "b_nolink"]


def test_does_not_mutate_input():
    ms = [mk("x", "done", "2026-12-10T01:00:00Z"), mk("y", "live", "2026-12-10T02:00:00Z")]
    order(ms)
    assert [m["id"] for m in ms] == ["x", "y"]


def _run(js_body, *fn_names, prelude=""):
    src = prelude + "\n".join(_extract(n) for n in fn_names) + "\n" + js_body
    r = subprocess.run(["node", "-e", src], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def test_long_event_window_for_badminton_tabletennis_and_sessions():
    body = """
const mk = (o) => Object.assign({}, o);
console.log(JSON.stringify([
  softLiveMaxMin(mk({sport_slug: "badminton"})), softLiveMaxMin(mk({sport_slug: "tabletennis"})),
  softLiveMaxMin(mk({_session: true, sport_slug: "football"})),
  softLiveMaxMin(mk({sport_slug: "football"})), softLiveMaxMin(mk({sport_slug: "basketball"})),
  hardLiveMaxMin(mk({sport_slug: "badminton"})) > softLiveMaxMin(mk({sport_slug: "badminton"})),
]));"""
    prelude = "const sportSlug = (m) => m.sport_slug || 'football';\n"
    # LONG_EVENT_* là const nằm giữa các hàm → nạp nguyên đoạn từ index.html
    start = HTML.index("const LONG_EVENT_SPORTS")
    consts = HTML[start:HTML.index("function softLiveMaxMin")]
    out = _run(body, "softLiveMaxMin", "hardLiveMaxMin", prelude=prelude + consts)
    assert out == [480, 480, 480, 150, 180, True]

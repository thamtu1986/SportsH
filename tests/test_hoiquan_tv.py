import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import hoiquan_tv  # noqa: E402

PROXY = "/api/proxy?url=https%3A%2F%2Flivecdn321.cdnfastter.xyz%2Flive%2Flive_abc%2Findex.m3u8%3Ftoken%3Dt-k_1%26expires%3D1852800615"
REAL = "https://livecdn321.cdnfastter.xyz/live/live_abc/index.m3u8?token=t-k_1&expires=1852800615"


def _match(**kw):
    m = {
        "id": 101327, "status": "scheduled", "is_live": False, "start_time": "2026-12-21T15:00:00+07:00",
        "home_team": {"name": "Macarthur FC", "logo": "https://x/h.jpg", "score": 0},
        "away_team": {"name": "Central Coast Mariners", "logo": "https://x/a.jpg", "score": 0},
        "tournament": {"name": "A-League Men"},
        "streams": [{"id": 1, "commentator_name": "BLV Tam Mao", "stream_url": PROXY}],
    }
    m.update(kw)
    return m


def test_real_stream_url_decodes_proxy():
    assert hoiquan_tv.real_stream_url(PROXY) == REAL
    assert hoiquan_tv.real_stream_url(REAL) == REAL
    assert hoiquan_tv.real_stream_url("/api/proxy?url=http%3A%2F%2Fx%2Fa.m3u8") == ""
    assert hoiquan_tv.real_stream_url("") == ""


def test_scheduled_match_has_event_and_stream():
    ev, st = hoiquan_tv.parse_matches({"matches": [_match()]})
    assert len(ev) == 1 and len(st) == 1
    e = ev[0]
    assert e["source"] == "hoiquan" and e["status"] == "scheduled" and e["league"] == "A-League Men"
    assert e["start_time"] == "2026-12-21T08:00:00Z" and e["time_label"] == "15:00 - 21/12"
    assert "home_score" not in e
    assert st[0]["url"] == REAL and st[0]["blv"] == "BLV Tam Mao" and st[0]["name"].endswith("| BLV Tam Mao")


def test_live_match_keeps_score_and_flag():
    m = _match(status="live", is_live=True)
    m["home_team"]["score"], m["away_team"]["score"] = 2, 1
    ev, _ = hoiquan_tv.parse_matches({"matches": [m]})
    assert ev[0]["status"] == "live" and ev[0]["live_flag"] is True
    assert (ev[0]["home_score"], ev[0]["away_score"]) == (2, 1)


def test_cancelled_and_bad_rows_dropped():
    ev, st = hoiquan_tv.parse_matches({"matches": [_match(status="cancelled"), "x", _match(home_team={"name": ""})]})
    assert ev == [] and st == []
    assert hoiquan_tv.parse_matches({"error": 1}) == ([], [])


def test_pipeline_and_client_wiring():
    from test_sutbong_tv import _validation_line_allows
    root = Path(__file__).resolve().parent.parent
    fc = (root / "scripts" / "fetch_channels.py").read_text(encoding="utf-8")
    html = (root / "index.html").read_text(encoding="utf-8")
    assert "fetch_hoiquan()" in fc and _validation_line_allows(fc, "hoiquan")
    assert 'ch.source === "hoiquan"' in html and 'hoiquan:    ["Hội Quán"' in html
    from sportsh_lib import host_allowed
    assert host_allowed("https://hoiquantv.tv/")


def test_each_match_has_unique_event_url():
    ev, _ = hoiquan_tv.parse_matches({"matches": [_match(id=1), _match(id=2), _match(id=3)]})
    assert len({e["url"] for e in ev}) == 3 and all(e["url"].startswith("https://hoiquantv.tv/#") for e in ev)


def test_client_plays_hoiquan_through_cors_open_proxy():
    html = (Path(__file__).resolve().parent.parent / "index.html").read_text(encoding="utf-8")
    assert "validateStreamUrl(aliasCdnHost(viaHoiquanProxy(url)))" in html
    assert "validateStreamUrl(ch.url) ? viaHoiquanProxy(ch.url)" in html
    assert 'x.hostname === "streamgate.101livestream.com" && x.pathname === "/api/proxy"' in html

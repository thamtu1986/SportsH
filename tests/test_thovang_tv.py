"""Unit tests for Thỏ Vàng collector (offline)."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path

import thovang_tv

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 12, 29, 8, 0, 0, tzinfo=timezone.utc)


def test_key_pair_formula():
    t = "2026-12-29T07:48:49"
    expected = "82c2eb27c33cc1bc3a22f1f3fac70333"
    assert hashlib.md5(("gUKxyZ43dZ3t9jmJFM" + t).encode()).hexdigest() == expected
    body = thovang_tv.list_body(now=datetime(2026, 12, 29, 7, 48, 49, tzinfo=timezone.utc))
    assert body["time"] == t
    assert body["keyCert"] == expected


def _sample():
    return {
        "dataList": [
            {
                "id": 338414,
                "beginTime": "2026-12-30T02:30:00",
                "status": 0,
                "mhn": "Tottenham",
                "man": "Brighton",
                "league": "Premier League",
                "mhnLogoUrl": "https://media.api-sports.io/football/teams/47.png",
                "manLogoUrl": "https://media.api-sports.io/football/teams/51.png",
                "title": "Trực tiếp bóng đá: Tottenham - Brighton",
                "sportType": 1,
                "idols": [
                    {
                        "id": 348615,
                        "title": "Trực tiếp bóng đá: Tottenham - Brighton",
                        "fullName": "Li Ô Leo",
                        "status": 1,
                        "scheduleUuid": "cb41731d-f730-4443-ab8c-4c4b20907dab",
                    }
                ],
            },
            {
                "id": 1,
                "beginTime": "2026-12-29T07:00:00",
                "status": 1,
                "mhn": "Home FC",
                "man": "Away FC",
                "league": "Test League",
                "title": "Trực tiếp: Home FC - Away FC",
                "sportType": 1,
                "idols": [{"id": 99, "fullName": "BLV Test", "title": "Trực tiếp: Home FC - Away FC", "status": 1}],
            },
        ]
    }


def test_scheduled_event_link():
    ev, st = thovang_tv.parse_list(_sample(), now=NOW)
    assert st == []
    scheduled = [e for e in ev if e["status"] == "scheduled"]
    assert len(scheduled) >= 1
    e = next(x for x in scheduled if x["home"] == "Tottenham")
    assert e["source"] == "thovang"
    assert e["blv"] == "Li Ô Leo"
    assert e["league"] == "Premier League"
    assert e["sport_slug"] == "football"
    assert "348615" in e["url"]
    assert e["url"].startswith("https://sv1.thexxyz.uk/live/")
    assert e["match_id"] == "348615"


def test_live_with_stream_callback():
    HLS = "https://cdn.example.com/live/abc.m3u8"

    def fetch(idol_id):
        return HLS if str(idol_id) == "99" else ""

    ev, st = thovang_tv.parse_list(_sample(), now=NOW, fetch_stream=fetch)
    live = [e for e in ev if e["status"] == "live"]
    assert any(e["home"] == "Home FC" for e in live)
    assert len(st) == 1
    assert st[0]["url"] == HLS and st[0]["blv"] == "BLV Test"


def test_extract_stream_from_watch():
    assert thovang_tv.extract_stream_from_watch({"code": -1, "data": None}) == ""
    assert (
        thovang_tv.extract_stream_from_watch(
            {"code": 0, "data": {"playUrl": "https://x.com/a.m3u8"}}
        )
        == "https://x.com/a.m3u8"
    )
    assert thovang_tv.extract_stream_from_watch({"data": {"hls": "https://x.com/promo/x.m3u8"}}) == "https://x.com/promo/x.m3u8"


def test_pipeline_and_client_wiring():
    fc = (ROOT / "scripts" / "fetch_channels.py").read_text(encoding="utf-8")
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "fetch_thovang()" in fc and "thovang_tv" in fc
    assert 'data-source="thovang"' in html
    assert "thovang:" in html
    from sportsh_lib import host_allowed

    assert host_allowed("https://sv1.thexxyz.uk/")
    assert host_allowed("https://thovangtvus.net/")


def test_pipeline_uses_safe_http_and_client_labels():
    fc = (ROOT / "scripts" / "fetch_channels.py").read_text(encoding="utf-8")
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    start = fc.index("def fetch_thovang():")
    body = fc[start:fc.index("fetch_thovang()\n", start + 20)]
    assert "post_json(" in body and "urlopen" not in body
    assert "THOVANG_MAX_WATCH" in fc and '"thovang")' in fc.split("SHARED_STREAM_SOURCES =")[1].split("\n")[0]
    assert 'thovang: "Thỏ Vàng"' in html and '.tab[data-source="thovang"].active' in html and "|| tv ||" in html


def test_match_path_matches_real_site_url():
    # URL thật quan sát được: https://sv1.thexxyz.uk/live/Truc-tiep-Bong-chuyen-GS-Caltex-Heungkuk-348714
    assert thovang_tv._match_path("Trực tiếp Bóng chuyền: GS Caltex - Heungkuk", 348714) == "/live/Truc-tiep-Bong-chuyen-GS-Caltex-Heungkuk-348714"
    assert thovang_tv._match_path("Trực tiếp bóng đá: Đà Nẵng - Hà Nội", 5) == "/live/Truc-tiep-bong-da-Da-Nang-Ha-Noi-5"
    assert thovang_tv._match_path("", 7) == "/live/Truc-tiep-7"

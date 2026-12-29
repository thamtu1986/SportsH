import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import khoga_tv  # noqa: E402

NOW = datetime(2026, 12, 22, 5, 0, tzinfo=timezone.utc)   # 12:00 giờ Việt Nam
HLS = "https://livecdn321.cdnfastter.xyz/live/live_a/index.m3u8?token=t-k_1&expires=1852800615"


def _m(**kw):
    m = {
        "id": 841163, "slug": "dewa-united-vs-bali-united-22-12-2026-841163", "status": "scheduled",
        "start_time": "2026-12-22T15:30:00+07:00", "home_score": 0, "away_score": 0, "is_active": True,
        "home_team": {"name": "Dewa United", "logo": "https://x/h.jpg"},
        "away_team": {"name": "Bali United", "logo": "https://x/a.jpg"},
        "tournament": {"name": "Liga 1"}, "sport": {"slug": "football"},
        "commentators": [{"name": "BLV Tam Mao", "stream_url": HLS}],
        "primary_stream_url": "", "backup_stream_url": "",
    }
    m.update(kw)
    return m


def test_scheduled_match_event_and_stream():
    ev, st = khoga_tv.parse_results([_m()], now=NOW)
    assert len(ev) == 1 and len(st) == 1
    e = ev[0]
    assert e["source"] == "khoga" and e["status"] == "scheduled" and e["league"] == "Liga 1" and e["sport_slug"] == "football"
    assert e["url"] == "https://khoga.live/truc-tiep/dewa-united-vs-bali-united-22-12-2026-841163"
    assert e["start_time"] == "2026-12-22T08:30:00Z" and e["time_label"] == "15:30 - 22/12" and "home_score" not in e
    assert st[0]["url"] == HLS and st[0]["blv"] == "BLV Tam Mao"


def test_live_keeps_score_and_flag():
    ev, _ = khoga_tv.parse_results([_m(status="live", home_score=2, away_score=1)], now=NOW)
    assert ev[0]["status"] == "live" and ev[0]["live_flag"] is True and (ev[0]["home_score"], ev[0]["away_score"]) == (2, 1)


def test_window_and_status_filters():
    far = _m(start_time="2026-12-25T15:30:00+07:00")
    old_fin = _m(status="finished", start_time="2026-12-03T03:15:00+07:00")
    recent_fin = _m(status="finished", start_time="2026-12-22T09:00:00+07:00")
    ev, st = khoga_tv.parse_results([far, old_fin, _m(status="postponed"), _m(is_active=False), recent_fin], now=NOW)
    assert [e["status"] for e in ev] == ["finished"] and st == []


def test_primary_backup_and_bad_urls():
    m = _m(commentators=[{"name": "A", "stream_url": "http://insecure/a.m3u8"}], primary_stream_url=HLS, backup_stream_url="https://x/a.flv")
    _, st = khoga_tv.parse_results([m], now=NOW)
    assert [(s["blv"], s["url"]) for s in st] == [("Chính", HLS)]


def test_pipeline_and_client_wiring():
    fc = (ROOT / "scripts" / "fetch_channels.py").read_text(encoding="utf-8")
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    from test_sutbong_tv import _validation_line_allows
    assert "fetch_khoga()" in fc and _validation_line_allows(fc, "khoga")
    assert 'data-source="khoga"' in html and 'ch.source === "khoga"' in html and "|| kg ||" in html
    from sportsh_lib import host_allowed
    assert host_allowed("https://khoga.live/") and host_allowed("https://khoga.tv/")

import re
from datetime import datetime, timezone
from pathlib import Path

import sutbong_tv

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = (ROOT / "tests" / "data_samples" / "sutbong_home.sample.html").read_text(encoding="utf-8")
NOW = datetime(2026, 12, 20, 4, 0, tzinfo=timezone.utc)


def test_parse_live_finished_scheduled():
    rows = sutbong_tv.parse_home(SAMPLE, NOW)
    by = {r["status"]: r for r in rows}
    assert {"live", "finished", "scheduled"} <= set(by)
    live = by["live"]
    assert live["source"] == "sutbong" and live["live_flag"] is True
    assert live["url"].startswith("https://sutbong.live/truc-tiep/") and live["url"].endswith("/")
    assert live["home_score"] is not None and live["away_score"] is not None
    assert live["start_time"].endswith("Z") and live["time_label"]
    assert "home_score" not in by["scheduled"]


def test_vn_time_converted_to_utc_and_cancelled_skipped():
    rows = sutbong_tv.parse_home(SAMPLE, NOW)
    live = next(r for r in rows if r["status"] == "live")
    assert live["time_label"] == "09:00 - 20/12" and live["start_time"] == "2026-12-20T02:00:00Z"
    assert all("Huỷ" not in r["name"] for r in rows)
    assert len({r["url"] for r in rows}) == len(rows)


def test_sport_mapping_and_garbage():
    rows = sutbong_tv.parse_home(SAMPLE, NOW)
    assert {r["sport_slug"] for r in rows} <= {"football", "basketball"}
    assert sutbong_tv.parse_home("<html>no cards</html>", NOW) == []
    assert sutbong_tv.parse_home("", NOW) == []


def _validation_line_allows(fc: str, source: str) -> bool:
    """Dòng kiểm tra host trong fetch_channels.py: item.get("source") in (...) and host_allowed(u) — không phụ thuộc thứ tự/số nguồn trong tuple."""
    for line in fc.splitlines():
        m = re.search(r'item\.get\("source"\) in \(([^)]*)\) and host_allowed\(u\)', line)
        if m and f'"{source}"' in m.group(1):
            return True
    return False


def test_pipeline_and_client_wiring():
    fc = (ROOT / "scripts" / "fetch_channels.py").read_text(encoding="utf-8")
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "fetch_sutbong_events()" in fc and _validation_line_allows(fc, "sutbong")
    assert 'ch.source === "sutbong"' in html and "|| sb ||" in html
    from sportsh_lib import host_allowed
    assert host_allowed("https://sutbong.live/") and host_allowed("https://sutbongtv.com/")
    for dom in ("sutbong1.live", "bongda24.live", "tructiepbongda24h.site", "tructiepus.site"):
        assert host_allowed(f"https://{dom}/")
    assert sutbong_tv.SUTBONG_DOMAINS[0] == "tructiepbongda24h.site" and "sutbong1.live" in sutbong_tv.SUTBONG_DOMAINS


def test_fill_cola_twins():
    from sportsh_lib import fill_cola_twins
    api = {"source": "cola", "url": "https://live05.wecile.app/live/111.m3u8", "match_status": "live", "start_time": "T", "league": "NBA"}
    m3u = {"source": "cola", "url": "https://live05.yefpwmc.app/live/111_tsc.m3u8"}
    other = {"source": "cola", "url": "https://live05.yefpwmc.app/live/222_tsc.m3u8"}
    items = [api, m3u, other]
    assert fill_cola_twins(items) == 3 and len(items) == 3
    assert m3u["match_status"] == "live" and m3u["status"] == "live" and m3u["league"] == "NBA"
    assert "match_status" not in other


def test_living_room_and_build_streams():
    rows = {"data": [
        {"id": 168740, "stream": "https://pull12.scstream.net/live/stream-1_lhd.flv?auth_key=1-0-0-abc"},
        {"id": 999, "stream": "ftp://bad/x.m3u8"},
        {"id": 555, "stream": ""},
    ]}
    rooms = sutbong_tv.parse_living_room(rows)
    assert rooms == {"168740": "https://pull.niues.live/live/stream-1_lhd.m3u8?auth_key=1-0-0-abc"}
    items = sutbong_tv.parse_home(SAMPLE, NOW)
    live = next(r for r in items if r["status"] == "live")
    assert any(b["uid"] == "168740" for b in live.get("blvs", []))
    streams, amb = sutbong_tv.build_streams(items, rooms)
    assert len(streams) == 1 and amb == 0
    s = streams[0]
    assert s["url"] == rooms["168740"] and s["name"].endswith("| ĐAN HÓI") and s["match_id"] == live["match_id"]
    assert "blvs" not in s and s["source"] == "sutbong"
    # BLV có mặt ở 2 trận live cùng lúc → không đoán
    twin = dict(live, match_id="x", url="https://sutbong.live/truc-tiep/x/")
    streams2, amb2 = sutbong_tv.build_streams([live, twin], rooms)
    assert streams2 == [] and amb2 == 2
    assert sutbong_tv.parse_living_room(None) == {} and sutbong_tv.parse_living_room([1, "x"]) == {}


def test_parse_home_on_tructiepbongda24h_sample():
    """Mẫu thật rút gọn (5 thẻ) từ tructiepbongda24h.site ngày 01/01/2027: 2 live, 1 đã kết thúc, 1 huỷ (bỏ), 1 sắp diễn ra."""
    html = (ROOT / "tests" / "data_samples" / "sutbong_home_24h.sample.html").read_text(encoding="utf-8")
    now = datetime(2027, 1, 1, 9, 14, tzinfo=timezone.utc)
    items = sutbong_tv.parse_home(html, now, base="https://tructiepbongda24h.site")
    assert [i["status"] for i in items] == ["live", "live", "finished", "scheduled"]
    first = items[0]
    assert (first["home"], first["away"]) == ("Western Sydney Wanderers FC", "Macarthur FC")
    assert (first["home_score"], first["away_score"]) == (2, 1) and first["start_time"] == "2027-01-01T08:00:00Z"
    assert first["url"] == "https://tructiepbongda24h.site/truc-tiep/western-sydney-wanderers-fc-vs-macarthur-fc-01-01-2027/"
    assert len(first["blvs"]) >= 3 and all(i["url"].startswith("https://tructiepbongda24h.site/truc-tiep/") for i in items)
    assert not any("Huỷ" in i["name"] for i in items)

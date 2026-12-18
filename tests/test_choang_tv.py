from __future__ import annotations

import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import choang_tv as ch  # noqa: E402
from sportsh_lib import ALLOWED_HOSTS  # noqa: E402

NOW = datetime(2026, 12, 16, 5, 0, tzinfo=timezone.utc)   # 12:00 giờ VN


def row(i=11521, **kw):
    base = {
        "id": i, "name1": "Bùi Trường An (BẮC NINH)", "name2": "Đỗ Trọng Hoàng (HÀ NỘI)",
        "league": "Giải VĐ các CLB Billiards & Snooker Quốc gia 2026 - Cúp VTV10",
        "score1": 8, "score2": 4, "caster": "BLV Xinh Yeu",
        "time": "2026-12-16 11:30:00+07", "live": True, "ongoing": False, "end": False, "category": "Billiard",
    }
    base.update(kw)
    return base


M3U8 = "https://cdn.sports-cas889abxfileposo.site/live/live11521/index.m3u8"


def test_parse_time_variants():
    utc = datetime(2026, 12, 16, 4, 30, tzinfo=timezone.utc)
    assert ch.parse_time("2026-12-16 11:30:00+07") == utc
    assert ch.parse_time("2026-12-16T11:30:00+0700") == utc
    assert ch.parse_time("2026-12-16T04:30:00Z") == utc
    assert ch.parse_time("2026-12-16 11:30") == utc            # thiếu múi giờ → giờ VN
    assert ch.parse_time("2026-12-16 11:30:00-05") == datetime(2026, 12, 16, 16, 30, tzinfo=timezone.utc)
    assert ch.parse_time("YYYY-MM-DD") is None and ch.parse_time(None) is None and ch.parse_time("2026-13-40 99:99") is None


def test_day_keys_are_real_dates_in_vn_time():
    assert ch.day_keys(datetime(2026, 12, 16, 5, 0, tzinfo=timezone.utc)) == ["2026-12-16", "2026-12-17"]
    # 01:30 VN ngày 17: thêm hôm qua vì trận khai cuộc tối 16 có thể còn đang đấu
    assert ch.day_keys(datetime(2026, 12, 16, 18, 30, tzinfo=timezone.utc)) == ["2026-12-16", "2026-12-17", "2026-12-18"]


def test_extract_rows_tolerates_shapes_and_ignores_errors():
    r = row()
    assert ch.extract_rows([r]) == [r]
    assert ch.extract_rows({"code": 0, "data": [r]}) == [r]
    assert ch.extract_rows({"data": {"list": [r, {"foo": 1}]}}) == [r]
    assert ch.extract_rows({"code": -1, "message": "Ngày không hợp lệ"}) == []
    assert ch.extract_rows("<html>") == [] and ch.extract_rows(None) == []


def test_extract_live_url_only_accepts_valid_hls():
    assert ch.extract_live_url({"data": {"id": 1, "liveUrl": M3U8}}) == M3U8
    assert ch.extract_live_url({"liveUrl": "http://x.example.com/a.m3u8"}) == ""      # không phải https
    assert ch.extract_live_url({"liveUrl": "https://x.example.com/page"}) == ""        # không phải .m3u8
    assert ch.extract_live_url({"liveUrl": None}) == "" and ch.extract_live_url([]) == ""


def test_status_mapping_with_time_sanity():
    start = ch.parse_time("2026-12-16 11:30:00+07")
    assert ch.map_status(row(end=True), start, NOW) == "finished"
    assert ch.map_status(row(), start, NOW) == "live"
    assert ch.map_status(row(live=False, ongoing=True), start, NOW) == "live"
    assert ch.map_status(row(live=False, ongoing=False), start, NOW) == "scheduled"
    future = ch.parse_time("2026-12-16 20:00:00+07")
    assert ch.map_status(row(), future, NOW) == "scheduled"                      # cờ live nhưng chưa tới giờ
    stale = ch.parse_time("2026-12-15 08:00:00+07")
    assert ch.map_status(row(), stale, NOW) == "finished"                        # cờ kẹt > 10 giờ


def test_build_items_live_with_hls_matches_documented_sample():
    items, st = ch.build_items([row()], {"11521": M3U8}, NOW)
    assert len(items) == 1
    it = items[0]
    assert it["url"] == M3U8 and it["source"] == "choang" and it["match_id"] == "11521"
    assert (it["home"], it["away"]) == ("Bùi Trường An (BẮC NINH)", "Đỗ Trọng Hoàng (HÀ NỘI)")
    assert (it["home_score"], it["away_score"]) == (8, 4)
    assert it["blv"] == "BLV Xinh Yeu" and it["sport_slug"] == "snooker" and it["sport_basis"] == "source"
    assert it["status"] == it["match_status"] == "live" and it["start_time"] == "2026-12-16T04:30:00Z"
    assert it["time_label"] == "11:30 - 16/12" and st["with_hls"] == 1


def test_build_items_without_hls_falls_back_to_match_page():
    it = ch.build_items([row()], {}, NOW)[0][0]
    assert it["url"] == "https://choangtv25.com/match/11521"


def test_scheduled_has_no_score_and_old_or_far_matches_are_dropped():
    sch = row(2, live=False, time="2026-12-16 15:00:00+07", score1=0, score2=0)
    far = row(3, live=False, time="2026-12-19 15:00:00+07")
    old_fin = row(4, end=True, live=False, time="2026-12-16 02:00:00+07")
    new_fin = row(5, end=True, live=False, time="2026-12-16 09:00:00+07")
    items, st = ch.build_items([sch, far, old_fin, new_fin], {}, NOW)
    by = {i["match_id"]: i for i in items}
    assert set(by) == {"2", "5"}
    assert by["2"]["home_score"] is None and by["2"]["status"] == "scheduled"
    assert by["5"]["status"] == "finished" and by["5"]["home_score"] == 8


def test_duplicate_ids_and_rows_without_names_are_ignored():
    items, _ = ch.build_items([row(1), row(1), {"id": 9}], {}, NOW)
    assert [i["match_id"] for i in items] == ["1"]


def test_live_ids_only_live_and_capped():
    rows = [row(i) for i in range(1, 40)] + [row(100, live=False)]
    ids = ch.live_ids(rows, NOW)
    assert len(ids) == ch.MAX_DETAIL_CALLS and "100" not in ids


def test_wiring_host_allowlist_pipeline_and_client():
    assert "api.choangtv25.com" in ALLOWED_HOSTS
    fc = (ROOT / "scripts" / "fetch_channels.py").read_text(encoding="utf-8")
    assert "fetch_choang()" in fc and 'item.get("source") == "choang"' in fc
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert 'choang:     ["Choáng TV"' in html and 'data-source="choang"' in html
    assert '"https://choangtv25.com/match/" + encodeURIComponent(m._matchId)' in html


def test_collector_module_makes_no_network_calls_itself():
    src = (ROOT / "scripts" / "choang_tv.py").read_text(encoding="utf-8")
    for bad in ("urllib", "requests", "http.client", "socket"):
        assert bad not in src


def test_live_flag_is_set_so_client_does_not_infer_from_start_time():
    items, _ = ch.build_items([row(i=1), row(i=2, live=False, time="2026-12-16 15:00:00+07")], {}, NOW)
    by = {it["match_id"]: it for it in items}
    assert by["1"]["match_status"] == "live" and by["1"]["live_flag"] is True
    assert by["2"]["match_status"] == "scheduled" and by["2"]["live_flag"] is False
    done, _ = ch.build_items([row(i=3, end=True, time="2026-12-16 10:00:00+07")], {}, NOW)
    assert done and "live_flag" not in done[0]


def test_long_running_live_match_is_kept_live_and_client_classifies_it_live():
    if shutil.which("node") is None:
        return
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    def ext(n):
        i = html.index(f"function {n}(")
        d, k = 0, html.index("{", i)
        while True:
            c = html[k]
            d += c == "{"
            d -= c == "}"
            k += 1
            if d == 0:
                return html[i:k]
    src = ("const sportSlug=()=>'snooker'; const isLongEvent=()=>false; const PLACEHOLDER_STALE_MIN={}; const scoreIsPlaceholder=()=>false;\n"
           + html[html.index("    const LIVE_FLAG_MAX_MIN"):html.index("    function softLiveMaxMin")]
           + ext("softLiveMaxMin") + "\n" + ext("hardLiveMaxMin") + "\n" + ext("classify")
           + "\nconst at=(m)=>new Date(Date.now()-m*60000).toISOString();"
             "\nconsole.log(JSON.stringify([240,420].map(m=>classify({_external:true,_source:'choang',_liveFlag:true,status:'live',start_time:at(m),match_time:''}))));")
    out = subprocess.run(["node", "-e", src], capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == ["live", "live"]


def test_status_flags_tolerate_alternate_field_names():
    start = ch.parse_time("2026-12-16 11:30:00+07")
    base = row(live=False, ongoing=False)
    assert ch.map_status({**base, "isLive": 1}, start, NOW) == "live"
    assert ch.map_status({**base, "status": "live"}, start, NOW) == "live"
    assert ch.map_status({**base, "status": "ended"}, start, NOW) == "finished"
    assert ch.map_status({**base, "isEnd": True}, start, NOW) == "finished"


def test_stale_channels_snapshot_caps_trust_in_live_flag():
    """channels.json cũ >60 phút (cron GitHub trễ): cờ live chỉ tin tới khung cứng; cờ từ live.json vừa lấy thì vẫn tin."""
    if shutil.which("node") is None:
        return
    html = (ROOT / "index.html").read_text(encoding="utf-8")

    def ext(n):
        i = html.index(f"function {n}(")
        d, k = 0, html.index("{", i)
        while True:
            c = html[k]
            d += c == "{"
            d -= c == "}"
            k += 1
            if d == 0:
                return html[i:k]
    src = ("const sportSlug=()=>'snooker'; const isLongEvent=()=>false; const PLACEHOLDER_STALE_MIN={}; const scoreIsPlaceholder=()=>false;\n"
           + html[html.index("    const LIVE_FLAG_MAX_MIN"):html.index("    function softLiveMaxMin")]
           + ext("softLiveMaxMin") + "\n" + ext("hardLiveMaxMin") + "\n" + ext("classify")
           + "\nconst at=(m)=>new Date(Date.now()-m*60000).toISOString();"
             "\nconst mk=(min,extra)=>Object.assign({_external:true,_source:'choang',_liveFlag:true,status:'live',start_time:at(min),match_time:''},extra||{});"
             "\nconst r=[];"
             "\nlastChannelsAt=new Date(Date.now()-10*60000).toISOString(); r.push(classify(mk(300)));"   # mới → tin 12h
             "\nlastChannelsAt=new Date(Date.now()-300*60000).toISOString();"
             "\nr.push(classify(mk(120)), classify(mk(300)), classify(mk(300,{_flagFresh:true})));"
             "\nconsole.log(JSON.stringify(r));")
    out = subprocess.run(["node", "-e", src], capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == ["live", "live", "done", "live"]

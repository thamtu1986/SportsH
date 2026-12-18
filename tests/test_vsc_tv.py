import copy
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import vsc_tv  # noqa: E402
from sportsh_lib import host_allowed, validate_stream_url  # noqa: E402

SAMPLE = json.loads((ROOT / "tests" / "data_samples" / "vsc_matches.sample.json").read_text(encoding="utf-8"))
NOW = datetime(2026, 12, 17, 22, 0, tzinfo=timezone.utc)  # 05:00 18/12 giờ VN


def run(payload, now=NOW):
    ms, teams, comps, _ = vsc_tv.extract(payload)
    return vsc_tv.build_items(ms, teams, comps, now)


def test_host_allowed_and_query():
    assert host_allowed("https://vscvn.com/api/matches/")
    q = vsc_tv.build_query(NOW, 2)
    assert q.startswith("https://vscvn.com/api/matches/?page=2&limit=50")
    assert q.count("statuses=") == 2 and "isIncludedRelation=true" in q
    assert "returnList" not in q and "companyIds" not in q  # không xin tỷ lệ cược
    assert "fromDate=2026-12-17T23%3A00%3A00%2B07%3A00" in q  # NOW - 6h = 23:00 VN hôm qua


def test_sample_finished_and_scheduled_without_hls():
    items, st = run(SAMPLE)
    assert st["live"] == 0 and st["with_hls"] == 0
    assert st["finished"] == 3 and st["scheduled"] == 3
    fin = [i for i in items if i["match_status"] == "finished"]
    assert all(i["url"].startswith("https://vscvn.com/#") for i in items)  # trận xong: không phát lại HLS cũ
    f0 = next(i for i in fin if i["match_id"] == "4wyrn4h63162q86")
    assert (f0["home"], f0["away"]) == ("Al Riyadh", "Al Ittihad")
    assert f0["league"] == "Saudi Pro League" and f0["logo"].startswith("https://")
    assert (f0["home_score"], f0["away_score"]) == (0, 2)
    assert f0["league"] and f0["sport_slug"] == "football" and f0["source"] == "vuasan"
    assert "live_flag" not in f0
    sc = [i for i in items if i["match_status"] == "scheduled"]
    assert all(i["live_flag"] is False and i["home_score"] is None for i in sc)
    assert [i["start_time"] for i in sc] == sorted(i["start_time"] for i in sc)


def test_live_match_emits_one_item_per_streaming_commentator():
    p = copy.deepcopy(SAMPLE)
    m = next(x for x in p["data"]["matches"] if x["id"] == "4wyrn4h63162q86")
    m["info"].pop("ended")
    m["info"]["statusId"] = 4
    m["info"]["matchTime"] = "2026-12-18T04:10:00+07:00"  # bắt đầu 50 phút trước
    items, st = run(p)
    live = [i for i in items if i["match_status"] == "live"]
    assert st["live"] == 2 and st["with_hls"] == 2
    assert {i["blv"] for i in live} == {"Lưu Bang", "Nhà Đài"}
    assert all(i["live_flag"] is True and validate_stream_url(i["url"]) for i in live)
    assert all("token=TOKEN" in i["url"] for i in live)  # ưu tiên linkHls (có token)
    assert len({i["url"] for i in live}) == 2 and {i["match_id"] for i in live} == {"4wyrn4h63162q86"}


def test_live_without_streaming_links_falls_back_to_event_item():
    p = copy.deepcopy(SAMPLE)
    m = next(x for x in p["data"]["matches"] if x["id"] == "318q66hxedx7qo9")  # isStreaming=false, available=false
    m["info"].pop("ended")
    m["info"]["statusId"] = 3
    m["info"]["matchTime"] = "2026-12-18T04:15:00+07:00"
    items, st = run(p)
    live = [i for i in items if i["match_status"] == "live"]
    assert len(live) == 1 and live[0]["url"].startswith("https://vscvn.com/#") and live[0]["live_flag"] is True


def test_status_sanity_against_start_time():
    now = NOW
    st = lambda sid, mt, **kw: vsc_tv.map_status({"statusId": sid, "matchTime": mt, **kw}, vsc_tv.parse_time(mt), now)  # noqa: E731
    assert st(4, "2026-12-18T04:30:00+07:00") == "live"
    assert st(4, "2026-12-18T08:00:00+07:00") == "scheduled"      # cờ đang đá nhưng còn xa giờ đá
    assert st(4, "2026-12-17T20:00:00+07:00") == "finished"       # kẹt >6 giờ
    assert st(8, "2026-12-18T03:00:00+07:00") == "finished"
    assert st(12, "2026-12-18T04:30:00+07:00") == "skip"
    assert st(1, "2026-12-18T19:00:00+07:00") == "scheduled"
    assert st("abc", "2026-12-18T19:00:00+07:00") == "scheduled"


def test_tolerates_garbage_payloads():
    for bad in (None, [], {}, {"data": None}, {"data": {"matches": [None, 5, {"id": "x"}]}}, {"success": False}):
        items, st = run(bad)
        assert items == [] and st["kept"] == 0
    # match thiếu đội bị loại, không làm hỏng cả nguồn
    p = copy.deepcopy(SAMPLE)
    p["data"]["relation"]["teams"] = []
    items, st = run(p)
    assert items == [] and st["dropped"]["no_teams"] == 6


def test_merge_pages_dedupes_by_match_id():
    a = vsc_tv.extract(SAMPLE)
    ms, teams, comps = vsc_tv.merge_relations([a, a])
    items, st = vsc_tv.build_items(ms, teams, comps, NOW)
    assert st["rows"] == 12 and st["kept"] == 6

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
    assert "returnList=info" in q and "returnList=livestreams" in q  # thiếu returnList API chỉ trả {"id"}
    assert "companyIds" not in q and "odds" not in q  # không xin tỷ lệ cược
    assert "fromDate=2026-12-17T23%3A00%3A00%2B07%3A00" in q  # NOW - 6h = 23:00 VN hôm qua


def test_sample_finished_and_scheduled_without_hls():
    items, st = run(SAMPLE)
    assert st["live"] == 0 and st["with_hls"] == 0
    assert st["finished"] == 3 and st["scheduled"] == 3
    fin = [i for i in items if i["match_status"] == "finished"]
    assert all(i["url"].startswith("https://vscvn.com/truc-tiep/") and i["url"].endswith(i["match_id"] + "/") for i in items)  # trận xong: không phát lại HLS cũ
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
    assert all("token" not in i["url"] for i in live)  # ưu tiên url công khai, không token
    assert len({i["url"] for i in live}) == 2 and {i["match_id"] for i in live} == {"4wyrn4h63162q86"}


def test_live_without_streaming_links_falls_back_to_event_item():
    p = copy.deepcopy(SAMPLE)
    m = next(x for x in p["data"]["matches"] if x["id"] == "318q66hxedx7qo9")  # isStreaming=false, available=false
    m["info"].pop("ended")
    m["info"]["statusId"] = 3
    m["info"]["matchTime"] = "2026-12-18T04:15:00+07:00"
    items, st = run(p)
    live = [i for i in items if i["match_status"] == "live"]
    assert len(live) == 1 and live[0]["url"].startswith("https://vscvn.com/truc-tiep/") and live[0]["live_flag"] is True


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


def test_diagnose_describes_shape_without_values():
    d = vsc_tv.diagnose(SAMPLE)
    assert "info0=" in d and "homeTeamId" in d and "relation=" in d
    assert "Al Riyadh" not in d and "token" not in d
    assert vsc_tv.diagnose(None) == "payload NoneType"
    assert "data=NoneType" in vsc_tv.diagnose({"success": False, "error": {"code": "x"}})


LIVE = json.loads((ROOT / "tests" / "data_samples" / "vsc_live.sample.json").read_text(encoding="utf-8"))
NOW_LIVE = datetime(2026, 12, 18, 9, 21, tzinfo=timezone.utc)  # 16:21 giờ VN


def test_real_live_response_two_commentators_and_no_link_match():
    items, st = run(LIVE, NOW_LIVE)
    assert st["live"] == 6 and st["scheduled"] == 0 and st["finished"] == 0
    by = {}
    for i in items:
        by.setdefault(i["match_id"], []).append(i)
    # Lâm Đồng – Thái Nguyên: 2 BLV; Nguyễn Ánh (losartang → linkHls đã ký) và Nhà Đài (url công khai)
    ld = by["l7oqdehg7wywr51"]
    assert {i["blv"] for i in ld} == {"Nguyễn Ánh", "Nhà Đài"}
    urls = {i["blv"]: i["url"] for i in ld}
    assert urls["Nhà Đài"] == "https://station1-global.ebaclofen.org/hls/maya-316a1cb189dfa8f596f7a570.m3u8"
    assert "/SIGN/1797589200/live/vsc-channel-11.m3u8" in urls["Nguyễn Ánh"]
    assert all(i["live_flag"] is True and i["league"] == "Hạng Nhất Quốc gia" for i in ld)
    assert (ld[0]["home"], ld[0]["away"]) == ("Lâm Đồng", "Thái Nguyên")
    # livestreams = null → thẻ trỏ trang trận thật, không có HLS
    nl = by["y39mp1hd5o2wmoj"]
    assert len(nl) == 1 and nl[0]["url"].endswith("-y39mp1hd5o2wmoj/") and nl[0]["home_score"] == 1
    assert nl[0]["url"].startswith("https://vscvn.com/truc-tiep/guangdong-innovative-technical-college-vs-guangzhou-city-polytechnic-")


def test_slug_matches_site_and_has_teams():
    assert vsc_tv.page_url("Lâm Đồng", "Thái Nguyên", "l7oqdehg7wywr51") == \
        "https://vscvn.com/truc-tiep/lam-ong-vs-thai-nguyen-l7oqdehg7wywr51/"  # trang thật: .../lam-ong-vs-thai-nguyen-l7oqdehg7wywr51/
    assert vsc_tv.has_teams(vsc_tv.extract(LIVE)) is True
    empty_rel = copy.deepcopy(LIVE)
    empty_rel["data"]["relation"] = {"teams": [], "competitions": []}
    assert vsc_tv.has_teams(vsc_tv.extract(empty_rel)) is False


def test_live_only_query_has_no_dates_or_upcoming():
    q = vsc_tv.build_query(NOW_LIVE, 1, live_only=True)
    assert "statuses=LIVE" in q and "UPCOMING" not in q and "fromDate" not in q and "isIncludedRelation=true" in q


def test_merge_live_adds_links_and_keeps_existing_ones():
    link = {"available": True, "links": [{"url": "https://station1-global.ebaclofen.org/hls/a.m3u8"}]}
    old = [{"id": "1", "info": {"statusId": 1}, "livestreams": None},
           {"id": "2", "info": {"statusId": 1}, "livestreams": link}]
    live = ([{"id": "1", "info": {"statusId": 2}, "livestreams": link},
             {"id": "2", "info": {"statusId": 2}, "livestreams": None},
             {"id": "3", "info": {"statusId": 2}}], {"t": {}}, {}, 3)
    ms, teams, _ = vsc_tv.merge_live(live, old, {}, {})
    assert [m["id"] for m in ms] == ["1", "2", "3"]
    assert ms[0]["info"]["statusId"] == 2 and ms[0]["livestreams"] == link
    assert ms[1]["livestreams"] == link and "t" in teams

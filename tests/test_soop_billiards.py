"""SOOP Billiards: trận đang đấu phải luôn được ghi nhận — offline."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import soop_billiards as sb  # noqa: E402
from sportsh_lib import assign_sports  # noqa: E402

NOW = datetime(2026, 12, 10, 11, 45, tzinfo=timezone.utc)  # 18:45 giờ VN


def m(no, local_dt, status, a="A", b="B", sa=0, sb_=0):
    return {"match_no": no, "match_datetime": local_dt, "match_status": status,
            "player_list": [{"name_en": a, "total_score": sa}, {"name_en": b, "total_score": sb_}]}


def test_status_mapping():
    assert sb.map_match_status("PLAYING") == "live"
    assert sb.map_match_status("Now Playing") == "live"
    assert sb.map_match_status("LIVE") == "live"
    assert sb.map_match_status("IN_PROGRESS") == "live"
    assert sb.map_match_status("FINISHED") == "finished"
    assert sb.map_match_status("ENDED") == "finished"
    assert sb.map_match_status("PLAYED") == "finished"      # không bị nhầm là live vì chứa "PLAY"
    assert sb.map_match_status("READY") == "scheduled"
    assert sb.map_match_status(None) == "scheduled"


def test_live_matches_survive_even_after_many_older_finished():
    """Bug cũ: cắt cứng 40 trận theo thời gian tăng dần → trận live (muộn hơn) bị rớt."""
    old = [m(i, "2026-12-10 02:00:00", "FINISHED") for i in range(120)]      # 11:00 KST... đã xong
    live = [m(1000 + i, "2026-12-10 20:00:00", "PLAYING") for i in range(4)]  # 20:00 KST = 11:00Z
    items, st = sb.build_items({"game_no": 221, "title_en": "HURGHADA"}, old + live, NOW, 9)
    assert st["live"] == 4
    assert sum(1 for i in items if i["match_status"] == "live") == 4
    assert sum(1 for i in items if i["match_status"] == "finished") <= sb.MAX_FINISHED


def test_tz_inferred_from_playing_matches():
    # đang đấu, lịch 20:00 "địa phương"; bây giờ 11:45Z → KST (UTC+9) cho 11:00Z là hợp lý, UTC (+0) thì 20:00Z ở tương lai
    live = [m(1, "2026-12-10 20:00:00", "PLAYING")]
    h, how = sb.infer_tz_hours(live, NOW)
    assert how == "inferred" and h in (7, 8, 9)
    # 9 (KST) khả thi → giữ 9 thay vì "nhỏ nhất khả thi" (7)
    h2, _ = sb.infer_tz_hours([m(1, "2026-12-10 18:30:00", "PLAYING")], NOW)
    assert h2 == 9
    # 9 vô lý (trận live sẽ "bắt đầu" cách đây 10h45 > 10h) → rơi về ứng viên khả thi gần 9 nhất (8)
    assert sb.infer_tz_hours([m(1, "2026-12-10 10:00:00", "PLAYING")], NOW) == (8, "inferred")


def test_tz_env_override_and_default():
    assert sb.infer_tz_hours([], NOW, "7") == (7, "env")
    assert sb.infer_tz_hours([], NOW) == (sb.DEFAULT_TZ_HOURS, "default")
    assert sb.infer_tz_hours([], NOW, "abc") == (sb.DEFAULT_TZ_HOURS, "default")


def test_start_time_converted_to_utc_and_label_in_vn_time():
    items, _ = sb.build_items({"game_no": 1, "title_en": "T"}, [m(1, "2026-12-10 20:00:00", "PLAYING", "X", "Y", 3, 2)], NOW, 9)
    it = items[0]
    assert it["start_time"] == "2026-12-10T11:00:00Z"
    assert it["time_label"].startswith("18:00")          # 11:00Z = 18:00 VN
    assert (it["home"], it["away"], it["home_score"], it["away_score"]) == ("X", "Y", 3, 2)
    assert it["sport_slug"] == "snooker" and it["sport_basis"] == "source"
    assert it["url"].endswith("/schedule/1") and it["type"] == "event_link"


def test_window_for_scheduled_and_finished():
    far = (NOW + timedelta(days=5) + timedelta(hours=9)).strftime("%Y-%m-%d %H:%M:%S")
    soon = (NOW + timedelta(hours=3) + timedelta(hours=9)).strftime("%Y-%m-%d %H:%M:%S")
    long_ago = (NOW - timedelta(days=2) + timedelta(hours=9)).strftime("%Y-%m-%d %H:%M:%S")
    ms = [m(1, far, "READY"), m(2, soon, "READY"), m(3, long_ago, "FINISHED")]
    items, _ = sb.build_items({"game_no": 1}, ms, NOW, 9)
    assert [i["match_status"] for i in items] == ["scheduled"]


def test_skips_matches_without_two_players():
    bad = {"match_no": 9, "match_datetime": "2026-12-10 20:00:00", "match_status": "PLAYING", "player_list": [{"name_en": "Solo"}]}
    assert sb.build_items({"game_no": 1}, [bad], NOW, 9)[0] == []


def test_choose_games_prefers_live_then_open_then_newest():
    games = [{"game_no": 10, "game_status": "FINISHED"}, {"game_no": 221, "game_status": "PLAYING"},
             {"game_no": 300, "game_status": "READY"}, {"game_no": 5, "game_status": "PLAYING"}]
    assert [g["game_no"] for g in sb.choose_games(games)] == [221, 5]
    assert [g["game_no"] for g in sb.choose_games(games[:1] + games[2:3])] == [300]
    assert [g["game_no"] for g in sb.choose_games([{"game_no": 1, "game_status": "ENDED"}, {"game_no": 9, "game_status": "ENDED"}])] == [9, 1]
    assert sb.choose_games([]) == []


def test_assign_sports_trusts_source_sport():
    # tên giải có "World Cup" (bóng đá) không được ghi đè môn bida do nguồn đặt
    it = {"home": "A", "away": "B", "league": "World Cup Qualifiers", "name": "", "sport_slug": "snooker",
          "sport_basis": "source", "start_time": "2026-12-10T11:00:00Z"}
    assign_sports([it])
    assert it["sport_slug"] == "snooker"


def test_tz_inferred_from_schedule_when_nothing_is_live():
    # bây giờ 03:20Z. Trận xong muộn nhất "10:00", trận READY sớm nhất "17:00" (cùng múi giờ nguồn).
    ms = [m(1, "2026-12-10 10:00:00", "FINISHED"), m(2, "2026-12-10 17:00:00", "READY")]
    now = datetime(2026, 12, 10, 3, 20, tzinfo=timezone.utc)
    h, how = sb.infer_tz_hours(ms, now)
    assert how == "inferred_schedule"
    # h=0 sai vì trận xong 10:00Z ở tương lai; h=9 → xong 01:00Z, READY 08:00Z: hợp lý
    assert h in (8, 9, 7) and h != 0
    for bad in (0, 1, 2, 3):
        assert not (bad == h)


def test_tz_schedule_conflict_falls_back_to_default():
    ms = [m(1, "2026-12-10 23:00:00", "FINISHED")]  # xong ở "tương lai" với mọi ứng viên ≤ 9
    now = datetime(2026, 12, 10, 3, 20, tzinfo=timezone.utc)
    assert sb.infer_tz_hours(ms, now) == (sb.DEFAULT_TZ_HOURS, "default")


def test_schedule_bounds_for_diagnostics():
    ms = [m(1, "2026-12-10 10:00:00", "FINISHED"), m(2, "2026-12-09 09:00:00", "FINISHED"),
          m(3, "2026-12-10 17:00:00", "READY"), m(4, "2026-12-10 19:30:00", "READY")]
    assert sb.schedule_bounds(ms) == {"latest_finished_raw": "2026-12-10 10:00", "earliest_scheduled_raw": "2026-12-10 17:00"}
    assert sb.schedule_bounds([]) == {"latest_finished_raw": None, "earliest_scheduled_raw": None}


def test_tz_does_not_flip_to_8_when_live_match_just_passed_its_start():
    """Log thật: now 09:00Z, trận live raw 17:00 → trước đây suy ra 8 (start_time lệch +1 giờ); đúng là 9 (KST)."""
    now = datetime(2026, 12, 10, 9, 0, tzinfo=timezone.utc)
    ms = [m(1, "2026-12-10 17:00:00", "PLAYING"), m(2, "2026-12-10 19:00:00", "READY")]
    assert sb.infer_tz_hours(ms, now) == (9, "inferred")
    items, _ = sb.build_items({"game_no": 1, "title_en": "T"}, ms, now, 9)
    sched = [i for i in items if i["match_status"] == "scheduled"][0]
    assert sched["time_label"].startswith("17:00")   # raw 19:00 KST = 10:00Z = 17:00 VN


def test_both_players_photos_exported_and_default_photo_blanked():
    base = m(1, "2026-12-10 20:00:00", "PLAYING", "Peter CEULEMANS", "Gokhan SALMAN")
    base["player_list"][0]["photo"] = "https://cdn.example/players/1/a.png"
    base["player_list"][1]["photo"] = "https://cdn.example/players/fs.png"
    two = m(2, "2026-12-10 20:00:00", "PLAYING", "X", "Y")
    two["player_list"][0]["photo"] = "https://cdn.example/players/2/x.png"
    two["player_list"][1]["photo"] = "https://cdn.example/players/3/y.jpg"
    items, _ = sb.build_items({"game_no": 221, "title_en": "H"}, [base, two], NOW, 9)
    by = {i["home"]: i for i in items}
    assert by["Peter CEULEMANS"]["home_logo"].endswith("/players/1/a.png")
    assert by["Peter CEULEMANS"]["away_logo"] == ""            # fs.png = chưa có ảnh
    assert by["X"]["home_logo"].endswith("x.png") and by["X"]["away_logo"].endswith("y.jpg")

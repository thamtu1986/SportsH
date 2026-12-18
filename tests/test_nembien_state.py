import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from sportsh_lib import nembien_row_state  # noqa: E402

NOW = 1797585000


def test_live_provider_row_is_live_with_score_and_flag():
    # dòng thật từ cms-schedule.json (provider livenb): không có hasLiveSource nhưng live=true
    r = {"matchId": "livenb_2583744", "live": True, "finished": False, "score": "40-35", "status": "Q3",
         "minute": "2", "provider": "livenb", "timestamp": 1797580800}
    s = nembien_row_state(r, r["timestamp"], NOW)
    assert s == {"status": "live", "live_flag": True, "home_score": 40, "away_score": 35}


def test_football_live_row_zero_zero():
    s = nembien_row_state({"live": True, "finished": False, "score": "0-0", "status": "1H", "minute": "27"}, 1797583200, NOW)
    assert s["status"] == "live" and (s["home_score"], s["away_score"]) == (0, 0)


def test_finished_wins_over_live_and_keeps_score():
    s = nembien_row_state({"live": True, "finished": True, "score": "2:1"}, NOW - 9000, NOW)
    assert s["status"] == "finished" and s["live_flag"] is None and (s["home_score"], s["away_score"]) == (2, 1)


def test_scheduled_row_with_no_source_flags():
    r = {"hasLiveSource": False, "early_stream": 0, "timestamp": NOW + 3600}
    assert nembien_row_state(r, NOW + 3600, NOW) == {"status": "scheduled", "live_flag": None, "home_score": None, "away_score": None}


def test_early_source_flag_keeps_old_rule():
    # nguồn mở sớm: còn > 20 phút mới đá → sắp diễn ra; trong 20 phút → live (không cờ live_flag)
    assert nembien_row_state({"hasLiveSource": True}, NOW + 3600, NOW)["status"] == "scheduled"
    s = nembien_row_state({"early_stream": 1}, NOW + 600, NOW)
    assert s["status"] == "live" and s["live_flag"] is None


def test_garbage_is_safe():
    for bad in (None, [], {}, {"live": "yes", "score": "abc"}, {"live": True, "score": "x-y"}):
        s = nembien_row_state(bad, None, None)
        assert s["status"] in ("scheduled", "live") and s["home_score"] is None


def test_all_scripts_compile():
    """fetch_channels.py chạy ở mức module (gọi mạng khi import) nên không import được trong test; ít nhất phải biên dịch được."""
    import py_compile
    for f in sorted((Path(__file__).resolve().parents[1] / "scripts").glob("*.py")):
        py_compile.compile(str(f), doraise=True)


def test_started_row_without_provider_flags_is_live_until_cap():
    # loại A thật từ log: hasLiveSource=False, early_stream=0, không có live/status/hasSource (BD19, SV.League, Volleyball League Nữ)
    r = {"hasLiveSource": False, "early_stream": 0, "finished": None}
    s = nembien_row_state(r, NOW - 164 * 60, NOW)
    assert s["status"] == "live" and s["live_flag"] is True
    assert nembien_row_state(r, NOW - 300 * 60, NOW)["status"] == "scheduled"      # quá trần → dòng bị bỏ quên
    assert nembien_row_state(r, NOW + 3600, NOW)["status"] == "scheduled"          # chưa tới giờ
    assert nembien_row_state({"finished": True}, NOW - 600, NOW)["status"] == "finished"


def test_provider_row_not_started_is_not_guessed_from_clock():
    # loại B (livenb): live=False + status "NS" → provider nói chưa đá, dù đã quá giờ
    r = {"live": False, "status": "NS", "hasSource": True, "provider": "livenb"}
    assert nembien_row_state(r, NOW - 600, NOW) == {"status": "scheduled", "live_flag": None, "home_score": None, "away_score": None}

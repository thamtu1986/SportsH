"""Luồng theo phiên/sân (WTT, BWF): tách tên giải khỏi nhãn phiên/sân — mẫu thật từ Giờ Vàng (09/12/2026)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from sportsh_lib import assign_sports, normalize_sessions  # noqa: E402


def row(home, away, league=""):
    return {"home": home, "away": away, "league": league, "name": f"x | {home} VS {away} ({league})", "source": "giovang",
            "start_time": "2026-12-09T01:30:00Z"}


def one(home, away, league=""):
    it = row(home, away, league)
    n = normalize_sessions([it])
    return n, it


def test_court_in_away_slot():
    n, it = one("HSBC BWF World Tour Finals 2026", "Court 1", "HSBC BWF World Tour Finals 2026")
    assert n == 1
    assert (it["home"], it["away"], it["league"]) == ("HSBC BWF World Tour Finals 2026", "Court 1", "HSBC BWF World Tour Finals 2026")
    assert it["is_session"] and it["session_label"] == "Court 1"


def test_court_only_in_league_with_fragment_away():
    # "HSBC BWF World Tour Finals 2026 VS HSBC BWF (Court 1 Cầu Lông)"
    n, it = one("HSBC BWF World Tour Finals 2026", "HSBC BWF", "Court 1 Cầu Lông")
    assert n == 1
    assert it["league"] == "HSBC BWF World Tour Finals 2026" and it["session_label"] == "Court 1"
    assert it["away"] == "Court 1"


def test_day_and_session_in_home_slot():
    n, it = one("Day 1 Session 01", "WTT Finals 2026", "WTT Finals 2026")
    assert n == 1 and it["league"] == "WTT Finals 2026"
    assert it["session_label"] == "Day 1 · Session 01"
    assert it["home"] == "WTT Finals 2026" and it["away"] == "Day 1 · Session 01"


def test_day_and_session_split_across_both_slots():
    n, it = one("Day 1", "Session 02", "WTT Finals 2026")
    assert n == 1 and it["session_label"] == "Day 1 · Session 02" and it["league"] == "WTT Finals 2026"


def test_real_matches_untouched():
    for h, a, lg in [("Real Madrid", "Barcelona", "La Liga"),
                     ("Arsenal", "Chelsea", "Cup Day 1"),         # token chỉ ở giải, hai đội là đội thật
                     ("Manly Sea Eagles", "Penrith", "Round 12")]:
        n, it = one(h, a, lg)
        assert n == 0 and it["home"] == h and "is_session" not in it


def test_needs_a_tournament_name():
    n, it = one("Court 1", "Court 2", "")
    assert n == 0 and "is_session" not in it


def test_idempotent():
    it = row("Day 1", "Session 02", "WTT Finals 2026")
    assert normalize_sessions([it]) == 1
    assert normalize_sessions([it]) == 0
    assert it["away"] == "Day 1 · Session 02"


def test_sport_still_detected_after_normalizing():
    items = [row("Day 1 Session 01", "WTT Finals 2026", "WTT Finals 2026"),
             row("HSBC BWF World Tour Finals 2026", "Court 1", "HSBC BWF World Tour Finals 2026")]
    normalize_sessions(items)
    assign_sports(items)
    assert [i["sport_slug"] for i in items] == ["tabletennis", "badminton"]

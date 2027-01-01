import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import saoke_tv  # noqa: E402

HTML = (Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")
SLUG = "a-vs-b-luc-0800-ngay-01-01-2027-ndkzysnpjrrux73"
NOW = datetime(2027, 1, 1, 2, 0, tzinfo=timezone.utc)


def _m(**kw):
    m = {"homeTeamName": "A", "awayTeamName": "B", "matchTime": 1798765200, "matchStatus": 2, "sportId": 2,
         "homeScore": [23], "awayScore": [24], "anchorAppointmentVoList": [{"uid": "90865415", "nickName": "BLV 247"}]}
    m.update(kw)
    return m


def test_live_match_links_to_saoke_page():
    row = saoke_tv.parse_matches({"data": {SLUG: _m()}}, NOW)[0]
    assert row["url"] == f"https://saoketv.cc/truc-tiep/{SLUG}/?houseId=90865415"
    assert (row["status"], row["home_score"], row["away_score"], row["blv"], row["sport_slug"]) == ("live", 23, 24, "BLV 247", "basketball")


def test_scheduled_has_no_score_and_far_matches_dropped():
    rows = saoke_tv.parse_matches({"data": {SLUG: _m(matchStatus=1), SLUG + "x": _m(matchStatus=1, matchTime=1798765200 + 5 * 86400)}}, NOW)
    assert len(rows) == 1 and "home_score" not in rows[0]


def test_bad_payload():
    assert saoke_tv.parse_matches({"data": []}, NOW) == []
    assert saoke_tv.parse_matches(None, NOW) == []


def test_client_keeps_saoke_events():
    assert 'ch.source === "saoke"' in HTML

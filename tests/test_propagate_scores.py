import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from sportsh_lib import propagate_scores  # noqa: E402

T = "2026-12-18T08:30:00Z"


def row(src, h, a, hs=None, as_=None, t=T, **kw):
    d = {"source": src, "home": h, "away": a, "start_time": t, "sport_slug": "football", **kw}
    if hs is not None:
        d["home_score"], d["away_score"] = hs, as_
    return d


def test_m3u_card_borrows_score_from_other_source():
    items = [row("vuasan", "Lam Dong", "Thai Nguyen"), row("cola", "Lâm Đồng", "Thái Nguyên", 1, 0)]
    st = propagate_scores(items)
    assert st["filled"] == 1
    assert (items[0]["home_score"], items[0]["away_score"], items[0]["score_basis"]) == (1, 0, "fixture")
    assert "home_score" not in items[1] or items[1].get("score_basis") is None


def test_swapped_orientation_and_max_total():
    items = [row("a", "Sydney FC", "Perth Glory"), row("b", "Perth Glory FC", "Sydney", 1, 0), row("c", "Sydney FC", "Perth Glory", 2, 1)]
    propagate_scores(items)
    assert (items[0]["home_score"], items[0]["away_score"]) == (2, 1)


def test_different_match_or_far_kickoff_not_borrowed():
    items = [row("a", "Sydney FC", "Perth Glory"), row("b", "Sydney FC", "Melbourne City", 3, 0),
             row("c", "Sydney FC", "Perth Glory", 1, 1, t="2026-12-19T08:30:00Z")]
    assert propagate_scores(items)["filled"] == 0


def test_existing_score_untouched_and_session_skipped():
    items = [row("a", "X United", "Y Town", 0, 2), row("b", "X United", "Y Town", 5, 5),
             row("c", "Court 1", "Day 2", is_session=True), row("d", "Court 1", "Day 2", 3, 3, is_session=True)]
    propagate_scores(items)
    assert (items[0]["home_score"], items[0]["away_score"]) == (0, 2)
    assert "home_score" not in items[2]


def test_zero_zero_not_borrowed_for_volleyball_but_is_for_football():
    vb = [row("a", "IBK Nữ", "Hillstate Nữ", sport_slug="volleyball"), row("b", "IBK Nữ", "Hillstate Nữ", 0, 0, sport_slug="volleyball")]
    assert propagate_scores(vb) == {"filled": 0, "skipped_placeholder": 1}
    fb = [row("a", "Aston Villa", "Brighton"), row("b", "Aston Villa", "Brighton", 0, 0)]
    assert propagate_scores(fb)["filled"] == 1

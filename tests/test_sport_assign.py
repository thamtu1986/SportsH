"""Gán môn (sport_slug) — ca thật từ channels.json (07/12/2026)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from sportsh_lib import (  # noqa: E402
    assign_sports,
    detect_sport,
    sport_from_emoji,
    strip_sport_emoji,
)


def mk(src, home, away, league="", start="2026-12-07T02:07:00Z", name=""):
    return {"source": src, "home": home, "away": away, "league": league, "start_time": start, "name": name}


def test_emoji_strip_and_detect():
    assert sport_from_emoji("🏀 Denver Nuggets") == "basketball"
    assert sport_from_emoji("🏐 Công an Nhân dân") == "volleyball"
    assert strip_sport_emoji("🏐 Công an Nhân dân") == "Công an Nhân dân"


def test_football_emoji_is_not_evidence():
    # Nguồn gắn ⚽ cho cả bóng chuyền → không được coi là bằng chứng
    assert sport_from_emoji("⚽ Công An Nhân Dân") is None
    assert detect_sport(name="18:00 07/12 ⚽ Công An Nhân Dân vs Sanest Khánh Hòa (Teppy)") is None


def test_league_rules():
    assert detect_sport(league="National Basketball Association") == "basketball"
    assert detect_sport(league="Korea Basketball League") == "basketball"
    assert detect_sport(league="Chinese Basketball Association") == "basketball"
    assert detect_sport(league="Turkey Sultanlar Ligi Nữ") == "volleyball"
    assert detect_sport(league="DreamLeague Season 30") == "esports"
    assert detect_sport(league="NFL") == "other"
    assert detect_sport(league="UEFA Youth League") == "football"
    assert detect_sport(league="V-League") == "football"


def test_nba_teams_by_name():
    assert detect_sport(home="Denver Nuggets", away="Sacramento Kings") == "basketball"
    assert detect_sport(home="Miami Heat", away="Indiana Pacers") == "basketball"
    assert detect_sport(home="Chicago Bulls", away="Brooklyn Nets") == "basketball"
    # tên mơ hồ đứng một mình không được nhận là NBA
    assert detect_sport(home="Heat FC", away="Kings FC") is None
    assert detect_sport(home="Tottenham Spurs", away="Chelsea") is None


def test_league_nickname_does_not_trigger_sport():
    # biệt danh BLV bị parse thành league ở một số nguồn
    assert detect_sport(league="LÝ LONG", home="Fiorentina", away="Cagliari") is None
    assert detect_sport(league="NGƯỜI SÓI", home="Hibernian", away="Rangers") is None


def test_propagation_cola_from_giovang():
    items = [
        mk("giovang", "Denver Nuggets", "Sacramento Kings", "National Basketball Association"),
        mk("cola", "Denver Nuggets", "Sacramento Kings"),
        mk("giovang", "Changwon LG Sakers", "Seoul SK Knights", "Korea Basketball League", "2026-12-07T10:00:00Z"),
        mk("cola", "LG Sakers", "Seoul Knights", start="2026-12-07T10:00:00Z"),
        mk("giovang", "Tianjin Pioneers", "Shanghai Jiushi Sharks", "Chinese Basketball Association", "2026-12-07T11:35:00Z"),
        mk("cola", "Tianjin Pioneers", "Shanghai", start="2026-12-07T11:35:00Z"),
    ]
    st = assign_sports(items)
    assert [i["sport_slug"] for i in items] == ["basketball"] * 6
    assert items[1]["sport_basis"] == "team"  # Nuggets nhận ra trực tiếp qua tên đội NBA
    assert items[3]["sport_basis"] == "fixture"  # LG Sakers mượn từ giovang (KBL)
    assert items[5]["sport_basis"] == "fixture"  # Tianjin Pioneers mượn từ giovang (CBA)
    assert st["fixture"] == 2


def test_volleyball_emoji_propagates_over_football_emoji():
    items = [
        mk("chuoichien", "🏐 Công An Nhân Dân", "Sanest Khánh Hòa", "Chuối Tây", "2026-12-07T07:00:00Z"),
        mk("saoke", "Công An Nhân Dân", "Sanest Khánh Hòa", "Teppy", "2026-12-07T07:00:00Z",
           name="18:00 07/12 ⚽ Công An Nhân Dân vs Sanest Khánh Hòa (Teppy)"),
        mk("phalang", "Công an Nhân dân", "Khánh Hòa", "Nam Đại hội TDTT", "2026-12-07T07:00:00Z"),
    ]
    assign_sports(items)
    assert [i["sport_slug"] for i in items] == ["volleyball"] * 3
    assert items[0]["home"] == "Công An Nhân Dân"  # emoji đã bị bỏ khỏi tên đội


def test_default_football_only_for_fixtures():
    items = [
        mk("cola", "Cilegon United", "Barito Putera"),
        {"source": "thtt", "name": "VTV1 HD", "group": "VTV"},  # kênh TV, không có đội
    ]
    st = assign_sports(items)
    assert items[0]["sport_slug"] == "football" and items[0]["sport_basis"] == "default"
    assert "sport_slug" not in items[1]
    assert st["default"] == 1 and st["none"] == 1


def test_no_cross_sport_leak_when_time_far_apart():
    items = [
        mk("giovang", "Denver Nuggets", "Sacramento Kings", "National Basketball Association",
           "2026-12-07T01:00:00Z"),
        mk("cola", "Denver Nuggets", "Sacramento Kings", start="2026-12-20T01:00:00Z"),
    ]
    assign_sports(items)
    # cùng cặp đội nhưng cách 13 ngày: vẫn là bóng rổ nhờ tên đội NBA (trực tiếp), không phải mượn
    assert items[1]["sport_basis"] == "team"


def test_conflicting_candidates_fall_back_to_default():
    items = [
        mk("a", "Alpha FC", "Beta FC", "NBA"),   # giả định xung đột
        mk("b", "Alpha FC", "Beta FC", "ATP"),
        mk("c", "Alpha FC", "Beta FC"),
    ]
    assign_sports(items)
    assert items[2]["sport_basis"] == "default"


def test_acb_baloncesto_is_basketball():
    from sportsh_lib import assign_sports
    it = {"home": "Saski Baskonia", "away": "Obradoiro CAB", "league": "Asociación de Clubes de Baloncesto", "name": ""}
    assign_sports([it])
    assert it["sport_slug"] == "basketball"


def test_volleyball_club_names():
    from sportsh_lib import assign_sports
    it = {"home": "Vakifbank Women", "away": "Zhetysu Women", "league": "Vô địch Thế giới các CLB Women", "name": ""}
    assign_sports([it])
    assert it["sport_slug"] == "volleyball" and it["sport_basis"] == "team"


def test_expanded_league_rules_and_name_fallback():
    items = [
        mk("b1", "Ginebra", "San Miguel", "PBA"),
        mk("b2", "Japan", "Australia", "FIBA World Cup"),
        mk("b3", "Chiba Jets", "Ryukyu Golden Kings", "B.League"),
        mk("v1", "Vietnam", "Thailand", "FIVB VNL"),
        mk("v2", "Suntory Sunbirds", "Osaka Bluteon", "SV.League"),
        mk("s1", "Tran Quyet Chien", "Dick Jaspers", "3 băng World Cup"),
        mk("s2", "Fedor Gorst", "Shane Van Boening", "9-Ball Pool"),
        mk("s3", "Nguyen Anh Tuan", "Le Van Thang", "Giải Bida Carom 3 băng"),
        mk("n1", "T1", "Gen.G", "", name="LCK Finals - LCK"),
        mk("n2", "Team A", "Team B", "", name="BWF Badminton Open"),
    ]
    assign_sports(items)

    assert items[0]["sport_slug"] == "basketball" and items[0]["sport_basis"] == "league"
    assert items[1]["sport_slug"] == "basketball" and items[1]["sport_basis"] == "league"
    assert items[2]["sport_slug"] == "basketball" and items[2]["sport_basis"] == "league"
    assert items[3]["sport_slug"] == "volleyball" and items[3]["sport_basis"] == "league"
    assert items[4]["sport_slug"] == "volleyball" and items[4]["sport_basis"] == "league"
    assert items[5]["sport_slug"] == "snooker" and items[5]["sport_basis"] == "league"
    assert items[6]["sport_slug"] == "snooker" and items[6]["sport_basis"] == "league"
    assert items[7]["sport_slug"] == "snooker" and items[7]["sport_basis"] == "league"
    assert items[8]["sport_slug"] == "esports" and items[8]["sport_basis"] == "name"
    assert items[9]["sport_slug"] == "badminton" and items[9]["sport_basis"] == "name"


def test_name_fallback_ignores_team_names():
    """Tên đội chứa từ khoá môn khác (CLB thật) không được kéo cả trận sang môn đó."""
    cases = [
        ("Tennis Borussia Berlin", "Hertha Zehlendorf", "", "20:00 | Tennis Borussia Berlin VS Hertha Zehlendorf"),
        ("Bidasoa Irun", "Barcelona", "", "20:00 | Bidasoa Irun VS Barcelona"),
        ("Blackburn", "Brisbane Blast", "", "20:00 | Blackburn VS Brisbane Blast"),
        ("Real Pool FC", "Man City", "", "20:00 | Real Pool FC VS Man City"),
        ("Hockey Club Davos", "Lugano", "", "20:00 | Hockey Club Davos VS Lugano"),
    ]
    for home, away, league, name in cases:
        assert detect_sport(league, home, away, name) is None, name


def test_name_fallback_ignores_blv_segment():
    # biệt danh BLV (đoạn `|` cuối) không phải tên giải
    assert detect_sport("", "A", "B", "20:00 | A VS B | BLV Bida Pool") is None


def test_name_fallback_still_reads_league_in_name():
    assert detect_sport("", "Cairns Taipans", "Adelaide 36ers",
                        "15:30 - 09/12 | Cairns Taipans VS Adelaide 36ers (National Basketball League(Australia)) |") == "basketball"
    # đội trùng từ khoá nhưng GIẢI nằm trong name vẫn nhận đúng
    assert detect_sport("", "Tennis Borussia Berlin", "X", "20:00 | Tennis Borussia Berlin VS X (Bundesliga Volleyball)") == "volleyball"


def test_league_word_boundaries():
    # "Club League" / "Pub League" không phải B.League; "Bidasoa" không phải bida
    assert detect_sport("Club League", "Hull", "Fleetwood") is None
    assert detect_sport("Sub-League", "A", "B") is None
    assert detect_sport("B.League", "Chiba Jets", "Ryukyu") == "basketball"
    assert detect_sport("B League", "A", "B") == "basketball"
    assert detect_sport("Giải Bida Carom 3 băng", "A", "B") == "snooker"
    assert detect_sport("SV.League", "A", "B") == "volleyball"
    assert detect_sport("Bidasoa Cup", "A", "B") is None


def test_bia_om_brand_is_not_billiards():
    """Bug: league "Bia Ôm" (tên nguồn) khớp `bi-?a` → trận bóng đá bị gán bida, rồi lan sang nguồn khác qua 'fixture'."""
    assert detect_sport("Bia Ôm", "Kashima Antlers", "Cerezo Osaka") is None
    assert detect_sport("BIA ÔM", "A", "B") is None
    assert detect_sport("Giải Bi-a 3 băng", "A", "B") == "snooker"
    assert detect_sport("Bia", "A", "B") == "snooker"


def test_football_not_pulled_into_snooker_via_fixture():
    items = [
        mk("biaom", "Machida Zelvia", "Tokyo Verdy", league="Bia Ôm"),
        mk("cola", "Machida", "Tokyo Verdy"),
        mk("gavang", "Kashima Antlers", "Cerezo Osaka", league="Japanese Emperor's Cup"),
    ]
    assign_sports(items)
    assert [i["sport_slug"] for i in items] == ["football"] * 3


def test_nbl_team_without_league_is_basketball_not_football():
    # Ca thực: Cola ghi "New Zealand Breakers vs Sydney", không có tên giải → trước đây rơi về football (default)
    assert detect_sport(home="New Zealand Breakers", away="Sydney") == "basketball"
    assert detect_sport(home="Sydney", away="Sydney Kings") == "basketball"
    assert detect_sport(league="NBL") == "basketball"
    items = [{"home": "New Zealand Breakers", "away": "Sydney", "name": "13:30 | New Zealand Breakers VS Sydney | BLV TARZAAN"}]
    assign_sports(items)
    assert items[0]["sport_slug"] == "basketball" and items[0]["sport_basis"] == "team"


def test_nbl_rule_does_not_hijack_football_clubs():
    assert detect_sport(home="Sydney FC", away="Melbourne City") is None
    assert detect_sport(home="Perth Glory", away="Brisbane Roar") is None
    assert detect_sport(home="Breakers FC", away="Sydney") is None


def test_bkfc_doubled_title_split_and_boxing():
    from sportsh_lib import parse_m3u_entry_name
    p = parse_m3u_entry_name("08:00 - 12/12 | BKFC 97: Henry vs Collard VS BKFC 97: Henry vs Collard | Cú")
    assert (p["home"], p["away"], p["league"], p["blv"]) == ("Henry", "Collard", "BKFC 97", "Cú")
    item = {"home": p["home"], "away": p["away"], "league": p["league"],
            "name": "08:00 - 12/12 | BKFC 97: Henry vs Collard VS BKFC 97: Henry vs Collard | Cú"}
    assign_sports([item])
    assert item["sport_slug"] == "boxing"


def test_normal_vs_names_untouched_by_doubled_title_rule():
    from sportsh_lib import parse_m3u_entry_name
    p = parse_m3u_entry_name("19:00 - 12/12 | Hà Nội VS Quân Đội (V-League) | Mason")
    assert (p["home"], p["away"], p["league"]) == ("Hà Nội", "Quân Đội", "V-League")
    p2 = parse_m3u_entry_name("19:00 - 12/12 | ONE Fight Night 50 VS ONE Fight Night 50 (ONE Fight Night 50) | Điếc")
    assert p2["home"] == p2["away"] == "ONE Fight Night 50"


def test_combat_leagues_and_fight_card_titles_not_football():
    for lg in ("PFL Lyon: Lapilus vs. McKee", "ONE Friday Fights 182", "BKFC 97", "Bellator 300", "WBC Heavyweight"):
        slug = detect_sport(league=lg)
        assert slug in ("mma", "boxing", "other"), (lg, slug)
    assert detect_sport(league="Tyson Fury vs. Anthony Joshua") == "other"   # tiêu đề trận 1-1, không phải bóng đá
    assert detect_sport(league="Premier League") == "football"
    assert detect_sport(league="V-League") in ("football", None)


def test_doubled_title_split_for_every_name_format():
    from sportsh_lib import parse_m3u_entry_name
    for n in (
        "08:00 - 12/12 | BKFC 97: Henry vs Collard VS BKFC 97: Henry vs Collard | Cú",
        "🟢 08:00 - 12/12 BKFC 97: Henry vs Collard VS BKFC 97: Henry vs Collard (Cú)",
        "BKFC 97: Henry vs Collard VS BKFC 97: Henry vs Collard (Cú)",
        "BKFC 97: Henry vs Collard VS BKFC 97: Henry vs Collard | Cú",
    ):
        p = parse_m3u_entry_name(n)
        assert (p["home"], p["away"], p["league"]) == ("Henry", "Collard", "BKFC 97"), (n, p)
        item = {"name": n, "home": p["home"], "away": p["away"], "league": p["league"]}
        assign_sports([item])
        assert item["sport_slug"] in ("boxing", "mma"), (n, item)


def test_title_blv_without_time_label():
    from sportsh_lib import parse_m3u_entry_name
    p = parse_m3u_entry_name("BKFC 97: Henry vs Collard VS BKFC 97: Henry vs Collard | Cú")
    assert p["blv"] == "Cú"

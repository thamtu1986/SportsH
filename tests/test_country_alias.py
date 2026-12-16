import json
import re
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from sportsh_lib import COUNTRY_ALIAS, norm_team_key, team_names_compatible  # noqa: E402

HTML = (Path(__file__).resolve().parent.parent / "index.html").read_text(encoding="utf-8")


def test_vietnamese_and_english_country_names_merge():
    assert norm_team_key("Pháp U17") == norm_team_key("France U17") == "france u17"
    assert norm_team_key("Hàn Quốc W") == norm_team_key("South Korea W")
    assert team_names_compatible("Pháp U17", "France U17")
    assert norm_team_key("United States") == norm_team_key("Hoa Kỳ") == "usa"


def test_club_names_are_not_touched_and_youth_teams_stay_distinct():
    for club in ("Hà Nội FC", "Anh Dũng FC", "Man United", "Y Thanh", "Senegal U17"):
        assert norm_team_key(club) == norm_team_key(club)  # ổn định
    assert norm_team_key("Hà Nội FC") == "ha noi fc"
    assert norm_team_key("Anh Dũng FC") == "anh dung fc"
    assert norm_team_key("Pháp U17") != norm_team_key("Pháp U19")
    assert norm_team_key("Pháp") != norm_team_key("Pháp W")


def test_js_and_python_alias_tables_are_identical():
    m = re.search(r"const COUNTRY_ALIAS = (\{.*?\});", HTML, re.S)
    assert m
    assert json.loads(m.group(1)) == COUNTRY_ALIAS


def test_utd_abbreviation_and_vietnamized_club():
    assert norm_team_key("Yangon Utd") == norm_team_key("Yangon United") == "yangon united"
    assert norm_team_key("Sơn Vương") == norm_team_key("Shan United") == "shan united"
    assert norm_team_key("Utd Hanoi") == "united hanoi"

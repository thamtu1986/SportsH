import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from sportsh_lib import fix_mistranslated_names, fix_team_name  # noqa: E402


def test_jackjumpers_restored():
    assert fix_team_name("Tasmania JackNgười Nhảy") == "Tasmania JackJumpers"
    assert fix_team_name("Tasmania Jack Người Nhảy") == "Tasmania JackJumpers"


def test_clean_names_untouched():
    assert fix_team_name("Tasmania JackJumpers") == "Tasmania JackJumpers"
    assert fix_team_name("Illawarra Hawks") == "Illawarra Hawks"
    assert fix_team_name(None) is None


def test_items_fixed_in_all_name_fields():
    it = {
        "name": "15:30 - 10/12 | Illawarra Hawks VS Tasmania JackNgười Nhảy | BLV Cozy",
        "home": "Illawarra Hawks",
        "away": "Tasmania JackNgười Nhảy",
    }
    assert fix_mistranslated_names([it]) == 2
    assert "Người" not in it["name"] and it["away"] == "Tasmania JackJumpers"


def test_pipeline_and_client_wired():
    root = Path(__file__).resolve().parent.parent
    assert "fix_mistranslated_names(streams + event_links)" in (root / "scripts/fetch_channels.py").read_text(encoding="utf-8")
    assert "fixTeamName(m.away_team?.name" in (root / "index.html").read_text(encoding="utf-8")

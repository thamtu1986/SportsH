"""Chữ trong ngoặc: biệt danh BLV vs tên giải (ca thật 07/12/2026)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from sportsh_lib import looks_like_league, parse_m3u_entry_name  # noqa: E402


def test_nickname_is_blv_not_league():
    r = parse_m3u_entry_name("🟢 09:07 07/12 ⚽ Guadalajara Chivas vs Monterrey (Nếp Cẩm) [hls]")
    assert r["home"] == "Guadalajara Chivas" and r["away"] == "Monterrey"
    assert r["blv"] == "Nếp Cẩm" and r["league"] == ""


def test_other_nicknames():
    for nick in ("Chuối Chao", "LÝ LONG", "NGƯỜI SÓI", "HÀU NƯỚNG", "Gà Siêu Kiêu", "Ngô Quyền", "KSA"):
        r = parse_m3u_entry_name(f"18:00 07/12 ⚽ A FC vs B FC ({nick}) [hls]")
        assert r["blv"] == nick and r["league"] == "", nick


def test_real_league_stays_league():
    r = parse_m3u_entry_name("20:00 07/12 ⚽ Japan U17 vs France U17 (FIFA U17 World Cup)")
    assert r["league"] == "FIFA U17 World Cup" and r["blv"] == ""
    r = parse_m3u_entry_name("20:00 07/12 ⚽ Alpha vs Beta (Serie A)")
    assert r["league"] == "Serie A"


def test_explicit_blv_still_blv():
    r = parse_m3u_entry_name("🟢 12:00 09/11 ⚽ Erchim vs Khovd Western (BLV 247) [hls]")
    assert r["blv"] == "BLV 247" and r["league"] == ""


def test_pipe_format_unchanged():
    r = parse_m3u_entry_name("15:30 - 02/11 | Alpha VS Beta (Liga) | BLV Hay")
    assert r["league"] == "Liga" and r["blv"] == "BLV Hay"


def test_looks_like_league():
    assert looks_like_league("UEFA Youth League") and looks_like_league("Vô địch quốc gia")
    assert not looks_like_league("Nếp Cẩm") and not looks_like_league("Chuối Chao")


def test_two_parens_unknown_region_then_blv():
    from sportsh_lib import parse_m3u_entry_name
    r = parse_m3u_entry_name("23:00 07/12 ⚽ Al-Wasl vs Al Ittihad(KSA) (LÃM LÀNG) [geo]")
    assert r["away"] == "Al Ittihad" and r["league"] == "" and r["blv"] == "LÃM LÀNG"


def test_fill_league_from_other_source():
    from sportsh_lib import fill_leagues
    a = {"home": "Mali U17", "away": "Senegal U17", "start_time": "2026-12-07T06:00:00Z", "league": "World Cup U17"}
    b = {"home": "Mali U17", "away": "Senegal U17", "start_time": "2026-12-07T06:00:00Z", "league": "", "blv": "X"}
    c = {"home": "Foo", "away": "Bar", "start_time": "2026-12-07T06:00:00Z", "league": ""}
    st = fill_leagues([a, b, c])
    assert b["league"] == "World Cup U17" and b["league_basis"] == "fixture"
    assert c["league"] == "" and st["filled"] == 1


def test_fill_league_ignores_nickname_donor():
    from sportsh_lib import fill_leagues
    a = {"home": "A FC", "away": "B FC", "start_time": "2026-12-07T06:00:00Z", "league": "Gà Siêu Gáy"}
    b = {"home": "A FC", "away": "B FC", "start_time": "2026-12-07T06:00:00Z", "league": ""}
    fill_leagues([a, b])
    assert b["league"] == ""

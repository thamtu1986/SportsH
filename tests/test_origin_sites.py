import re
from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "index.html").read_text(encoding="utf-8")


def _table():
    seg = HTML[HTML.index("const ORIGIN_SITES = {"):HTML.index("function originSiteFor")]
    out = {}
    for key, label, urls in re.findall(r'(\w+):\s*\["([^"]+)",\s*\[(.*?)\]\]', seg, re.S):
        out[key] = (label, re.findall(r'"(https://[^"]+)"', urls))
    return out


def test_every_listed_source_has_an_origin_site():
    t = _table()
    for key in ("phalang", "vuasan", "xoilac", "sutbong", "s8tv", "gavang", "giovang", "cola", "chuoichien", "saoke", "nembien", "biaom"):
        assert key in t and t[key][1], key
    assert t["vuasan"][1][0] == "https://vscvn.com/"
    assert t["xoilac"][1][0] == "https://xoilactv-bongdatructiep.cc/" and len(t["xoilac"][1]) >= 5   # mirror xoay: giữ danh sách
    assert t["sutbong"][1][:2] == ["https://sutbong.live/", "https://sutbong-tv.ink/"]
    assert t["gavang"][1][0] == "https://gavangtv338.cc/" and "gavangtv333" not in " ".join(t["gavang"][1])
    assert t["biaom"][1][0] == "https://biaomtv.one/"


def test_origin_urls_are_https_and_exclude_betting_domains():
    for key, (_, urls) in _table().items():
        for u in urls:
            assert u.startswith("https://"), (key, u)
            assert not re.search(r"fb88|casino|bahis|vevo", u), (key, u)


def test_origin_site_for_returns_primary_and_mirrors():
    assert "mirrors: site[1].slice(1)" in HTML


def test_biaom_event_links_reach_client_and_have_a_source_tab():
    # client từng lọc bỏ event_link của Bia Ôm → lịch không hiện dù pipeline đã lưu
    assert 'ch.source === "biaom"' in HTML
    assert 'data-source="biaom"' in HTML
    assert 'src === "biaom"' in HTML


def test_nembien_event_links_reach_client_and_have_a_source_tab():
    assert 'ch.source === "nembien"' in HTML
    assert 'data-source="nembien"' in HTML


def test_nembien_pages_have_unique_urls_per_match():
    src = (Path(__file__).resolve().parent.parent / "scripts" / "fetch_channels.py").read_text(encoding="utf-8")
    assert '"https://nembientv.com/truc-tiep/"' in src   # URL riêng từng trận, tránh bị add_items gộp
    assert 'nembientv.com/truc-tiep/' in HTML           # nút «Xem trên Ném Biên» mở đúng trang trận


def test_app_version_matches_version_txt():
    # chân trang hiện APP_VERSION trong index.html; từng kẹt ở 2.3.75 vì chỉ VERSION.txt được tăng
    root = Path(__file__).resolve().parent.parent
    first = (root / "VERSION.txt").read_text(encoding="utf-8").splitlines()[0]
    m = re.match(r"SportsH v(\d+\.\d+\.\d+)", first)
    assert m, first
    app = re.search(r'const APP_VERSION = "([^"]+)"', HTML)
    assert app and app.group(1) == m.group(1), (app and app.group(1), m.group(1))


def test_add_items_keeps_nembien_card_when_stream_url_already_seen():
    import re as _re
    src = (Path(__file__).resolve().parent.parent / "scripts" / "fetch_channels.py").read_text(encoding="utf-8")
    start = src.index("SHARED_STREAM_SOURCES")
    end = src.index("# 1) M3U từ bongda-1")
    ns = {"seen": set(), "all_ch": []}
    exec(src[start:end], ns)
    u = "https://play.saigon8386.live/live_399ef0b84db49e86/live_399ef0b84db49e86@saigon8386.m3u8"
    ns["add_items"]([{"url": u, "source": "cola"}], "t")
    ns["add_items"]([{"url": u, "source": "nembien"}], "t")      # trước đây bị coi là trùng và biến mất
    ns["add_items"]([{"url": u, "source": "nembien"}], "t")      # chính nguồn đó lặp lại thì vẫn bị loại
    ns["add_items"]([{"url": u, "source": "gavang"}], "t")       # nguồn thường vẫn loại trùng toàn cục
    assert [c["source"] for c in ns["all_ch"]] == ["cola", "nembien"]
    assert _re


def test_gavang_deep_link_and_slug_kept():
    assert "https://gavangtv338.cc/truc-tiep/" in HTML and "|| gv ||" in HTML
    src = (Path(__file__).resolve().parent.parent / "scripts" / "fetch_channels.py").read_text(encoding="utf-8")
    assert 'row["match_id"] = slug' in src


def test_gavang_match_code_extraction():
    """Slug đầy đủ giữ cho deep link; match_code / đuôi 15 ký tự cho match-streams."""
    src = (Path(__file__).resolve().parent.parent / "scripts" / "fetch_channels.py").read_text(encoding="utf-8")
    assert 'row["match_code"] = mid15' in src
    assert 'item.get("matchId")' in src
    html = HTML
    assert "function gavangMatchCode" in html
    assert "gavangMatchCode(c)" in html
    assert r"(?:^|-)([a-z0-9]{15})$" in html

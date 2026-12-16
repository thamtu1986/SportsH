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
    assert t["xoilac"][1][0] == "https://xoilac11.top/" and len(t["xoilac"][1]) >= 5   # mirror xoay: giữ danh sách
    assert t["sutbong"][1][0] == "https://sutbong-tv.ink/"


def test_origin_urls_are_https_and_exclude_betting_domains():
    for key, (_, urls) in _table().items():
        for u in urls:
            assert u.startswith("https://"), (key, u)
            assert not re.search(r"fb88|casino|bahis|vevo", u), (key, u)


def test_origin_site_for_returns_primary_and_mirrors():
    assert "mirrors: site[1].slice(1)" in HTML

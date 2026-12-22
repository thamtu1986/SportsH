from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "index.html").read_text(encoding="utf-8")


def test_phalang_deep_link_wiring():
    assert "function fillPhalangMatchIds(list)" in HTML
    assert "extra = fillPhalangMatchIds(extra);" in HTML
    assert 'https://phalang.com/truc-tiep/' in HTML and "|| pl ||" in HTML

from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "index.html").read_text(encoding="utf-8")


def test_chunked_render():
    assert "const buildCard = (m) =>" in HTML
    assert "_renderToken" in HTML and "load-more" in HTML
    assert "list.forEach(m => {\n        const cat = classify(m);" not in HTML


def test_lite_mode():
    assert "body.lite .header" in HTML and "backdrop-filter: none" in HTML
    assert 'classList.add("lite")' in HTML
    assert "sportsh.lite" in HTML
    assert "#grid > .card { content-visibility: auto" in HTML


def test_only_has_link_default_on():
    assert "let onlyHasLink = true;" in HTML
    assert 'id="onlyHasLink" checked' in HTML

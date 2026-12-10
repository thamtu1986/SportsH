from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "index.html").read_text(encoding="utf-8")


def test_multi_stream_cards_use_stacked_bottom():
    assert 'class="card-bottom${streams.length > 1 ? " stacked" : ""}"' in HTML
    assert ".card-bottom.stacked" in HTML


def test_card_is_flex_column_with_bottom_pinned():
    i = HTML.index("    .card {")
    block = HTML[i:HTML.index("}", i)]
    assert "flex-direction: column" in block
    j = HTML.index("    .card-bottom {")
    assert "margin-top: auto" in HTML[j:HTML.index("}", j)]


def test_grid_cards_not_stretched_and_mobile_header_wraps():
    i = HTML.index("    .grid {")
    assert "align-items: start" in HTML[i:HTML.index("}", i)]
    assert ".header-inner { flex-wrap: wrap" in HTML

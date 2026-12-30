from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "index.html").read_text(encoding="utf-8")


def test_dedupe_adopts_explicit_status_and_scores():
    start = HTML.index("function dedupeExternalMatches(list) {")
    body = HTML[start:HTML.index("function teamPairKey", start)]
    assert "_statusExplicit" in HTML
    assert "adopt(m, prev)" in body and "adopt(prev, m)" in body
    assert "w.status = l.status" in body and "w.home_score = l.home_score" in body
    assert "_statusExplicit: !!ch.match_status || ch.live_flag === true || ch.live_flag === false" in HTML

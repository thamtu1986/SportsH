from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "index.html").read_text(encoding="utf-8")


def test_history_is_local_only_and_stores_no_links():
    assert 'const HIST_KEY = "sportsh.history", HIST_MAX = 20;' in HTML
    assert "list.unshift({ k, t: (h || \"?\") + \" vs \" + (a || \"?\"), ts: Date.now() });" in HTML
    assert "recordHistory(m);" in HTML
    # panel dựng bằng textContent/createElement, không innerHTML từ dữ liệu
    seg = HTML[HTML.index("function renderHistoryPanel"):HTML.index("function closeHistoryPanel")]
    assert "innerHTML" not in seg


def test_snapshot_age_badge():
    assert "function refreshUpdatedAge()" in HTML
    assert "setInterval(refreshUpdatedAge, 30000);" in HTML
    assert "age > 45 * 60000" in HTML and "age > 15 * 60000" in HTML
    assert "setUpdatedLine(line, source === \"api\" ? lastApiAt : snapIso);" in HTML

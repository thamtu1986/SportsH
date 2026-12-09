"""Phân trang fetch_matches: không tụt âm thầm khi chạm trần — offline."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import fetch_matches as fm  # noqa: E402

BASE = "https://xoiche.live"


def fake_get(total_pages, per_page=2):
    calls = []

    def get(url):
        calls.append(url)
        n = len(calls)
        nxt = f"/api/matches/?page={n + 1}" if n < total_pages else None
        return {"results": [{"id": (n - 1) * per_page + i} for i in range(per_page)], "next": nxt}

    return get, calls


def test_reads_all_pages_when_under_cap():
    get, calls = fake_get(3)
    res, truncated, pages = fm.fetch_all_pages(get, BASE, BASE + "/api/matches/", max_pages=8, sleep=lambda s: None)
    assert (len(res), truncated, pages) == (6, False, 3)
    assert calls[1].startswith(BASE)  # `next` tương đối được ghép với BASE


def test_exact_cap_is_not_truncated():
    get, _ = fake_get(4)
    res, truncated, pages = fm.fetch_all_pages(get, BASE, BASE + "/x", max_pages=4, sleep=lambda s: None)
    assert (len(res), truncated, pages) == (8, False, 4)


def test_flags_truncation_when_more_pages_remain():
    get, _ = fake_get(10)
    res, truncated, pages = fm.fetch_all_pages(get, BASE, BASE + "/x", max_pages=3, sleep=lambda s: None)
    assert (len(res), truncated, pages) == (6, True, 3)


def test_blocks_next_on_foreign_host():
    def get(url):
        return {"results": [{"id": 1}], "next": "https://evil.example.com/p2"}

    res, truncated, pages = fm.fetch_all_pages(get, BASE, BASE + "/x", sleep=lambda s: None)
    assert (len(res), truncated, pages) == (1, False, 1)


def test_default_cap_above_old_limit():
    assert fm.MAX_PAGES * fm.PAGE_SIZE > 800

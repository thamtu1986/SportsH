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


def test_duplicate_ids_are_dropped_and_repeat_page_stops():
    page = {"results": [{"id": 1}, {"id": 2}], "next": "/api/matches/?page=2"}
    res, truncated, pages = fm.fetch_all_pages(lambda u: dict(page), BASE, BASE + "/x", max_pages=20, sleep=lambda s: None)
    # trang 2 lặp y hệt trang 1 → dừng ngay, không bị tính là "chạm trần"
    assert ([m["id"] for m in res], truncated, pages) == ([1, 2], False, 2)


def test_in_window_filters_only_scheduled():
    from datetime import datetime, timedelta, timezone
    now = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
    iso = lambda d: (now + d).isoformat()  # noqa: E731
    sched = lambda d: {"status": "scheduled", "start_time": iso(d)}  # noqa: E731
    assert fm.in_window(sched(timedelta(days=3)), now)
    assert not fm.in_window(sched(timedelta(days=30)), now)            # lịch quá xa
    assert not fm.in_window(sched(-timedelta(days=45)), now)           # lịch cũ không bao giờ cập nhật
    assert fm.in_window(sched(-timedelta(hours=2)), now)               # vừa tới giờ, chưa chuyển live
    assert fm.in_window({"status": "live", "start_time": iso(-timedelta(days=45))}, now)
    assert fm.in_window({"status": "finished", "start_time": iso(-timedelta(days=45))}, now)
    assert fm.in_window({"status": "scheduled", "start_time": None}, now)  # không parse được → giữ
    assert fm.in_window({"status": "scheduled", "start_time": "2026-12-10T19:00:00+07:00"}, now)


def test_get_retries_other_header_profile_only_on_403():
    import io
    import urllib.error

    calls = []

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class Opener:
        def __init__(self, codes):
            self.codes = codes

        def open(self, req, timeout=0):
            calls.append(req.get_header("User-agent"))
            code = self.codes[len(calls) - 1]
            if code == 200:
                return Resp(b'{"results": []}')
            raise urllib.error.HTTPError(req.full_url, code, "x", {}, None)

    old = fm.opener
    try:
        fm.opener = Opener([403, 200])
        assert fm.get("https://xoiche.live/api/matches/") == {"results": []}
        assert len(calls) == 2 and calls[0] != calls[1] and "Chrome" in calls[0]
        calls.clear()
        fm.opener = Opener([403, 403])
        try:
            fm.get("https://xoiche.live/api/matches/")
            raise AssertionError("phải ném 403")
        except urllib.error.HTTPError as e:
            assert e.code == 403
        calls.clear()
        fm.opener = Opener([500, 200])
        try:
            fm.get("https://xoiche.live/api/matches/")
            raise AssertionError("phải ném 500, không thử bộ khác")
        except urllib.error.HTTPError as e:
            assert e.code == 500 and len(calls) == 1
    finally:
        fm.opener = old

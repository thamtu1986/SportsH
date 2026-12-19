"""v2.3.92: đường đi vòng xoiche qua Worker, báo lỗi lấy trận, đọc dữ liệu nhúng của vscvn.com — offline."""
from __future__ import annotations

import io
import sys
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import fetch_matches as fm  # noqa: E402
import vsc_tv  # noqa: E402


def test_proxy_base_validation(monkeypatch):
    monkeypatch.delenv("XOICHE_PROXY", raising=False)
    assert fm.proxy_base() == ""
    for ok in ("https://x.y.workers.dev", "https://x.y.workers.dev/"):
        monkeypatch.setenv("XOICHE_PROXY", ok)
        assert fm.proxy_base() == "https://x.y.workers.dev"
    for bad in ("http://x.workers.dev", "https://evil.example.com", "https://x.workers.dev.evil.com", "https://x.workers.dev/p"):
        monkeypatch.setenv("XOICHE_PROXY", bad)
        assert fm.proxy_base() == "", bad


def test_proxy_url_keeps_path_and_query():
    u = fm.proxy_url("https://xoiche.live/api/matches/?page=2&page_size=100", "https://x.workers.dev")
    assert u == "https://x.workers.dev/api/matches/?page=2&page_size=100"


def test_get_falls_back_to_proxy_on_403_and_sticks(monkeypatch):
    seen = []

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class Opener:
        def open(self, req, timeout=0):
            seen.append(req.full_url)
            if "workers.dev" in req.full_url:
                return Resp(b'{"results": [1]}')
            raise urllib.error.HTTPError(req.full_url, 403, "x", {}, None)

    monkeypatch.setattr(fm, "opener", Opener())
    monkeypatch.setattr(fm, "_DIRECT_BLOCKED", False)
    monkeypatch.setenv("XOICHE_PROXY", "https://x.workers.dev")
    assert fm.get("https://xoiche.live/api/matches/?page=1") == {"results": [1]}
    n = len(seen)
    assert fm.get("https://xoiche.live/api/matches/?page=2") == {"results": [1]}
    assert len(seen) == n + 1 and "workers.dev" in seen[-1]  # trang sau đi thẳng qua proxy, không thử lại trực tiếp
    monkeypatch.setattr(fm, "_DIRECT_BLOCKED", False)
    monkeypatch.delenv("XOICHE_PROXY")
    try:
        fm.get("https://xoiche.live/api/matches/")
        raise AssertionError("không có proxy thì phải ném 403")
    except urllib.error.HTTPError as e:
        assert e.code == 403


def test_report_failure_writes_summary(tmp_path, monkeypatch, capsys):
    f = tmp_path / "sum.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(f))
    fm.report_failure("HTTPError: 403")
    assert "::warning" in capsys.readouterr().out
    assert "403" in f.read_text(encoding="utf-8")


def test_vsc_embedded_state_is_parsed():
    html = (ROOT / "tests" / "data_samples" / "vsc_home_embed.sample.html").read_text(encoding="utf-8")
    emb = vsc_tv.extract_embedded(html)
    assert emb is not None
    pg = vsc_tv.extract(emb)
    assert len(pg[0]) == 6 and vsc_tv.has_teams(pg)
    now = datetime(2026, 12, 17, 6, 40, tzinfo=timezone.utc)  # 13:40 17/12 giờ VN
    items, st = vsc_tv.build_items(pg[0], pg[1], pg[2], now)
    assert st["live"] == 6 and len(items) == 6
    assert items[0]["home"] == "Guangdong Technical Normal University" and items[0]["league"] == "Giải ĐH Quảng Đông"
    assert vsc_tv.extract_embedded("<html>không có gì</html>") is None
    assert vsc_tv.extract_embedded('data-gwd-state="{không phải json"') is None


def test_describe_http_error_reports_origin_headers():
    import email.message

    h = email.message.Message()
    h["X-SportsH-Proxy"] = "xoiche"
    h["X-Upstream-Status"] = "403"
    e = urllib.error.HTTPError("https://x", 403, "Forbidden", h, io.BytesIO(b"<title>Just a moment</title>"))
    d = fm.describe_http_error(e)
    assert "403" in d and "x-sportsh-proxy" in d and "Just a moment" in d


def test_query_variants_skip_blocked_combo():
    calls = []

    def fake(url):
        calls.append(url)
        if "site=xoiche" in url:
            raise urllib.error.HTTPError(url, 403, "x", {}, None)
        return {"results": [{"id": 1}], "next": None}

    res, trunc, pages = fm.fetch_with_variants(fake, "https://xoiche.live")
    assert res == [{"id": 1}] and not trunc
    assert calls == ["https://xoiche.live/api/matches/?ordering=smart&page_size=100"]
    calls.clear()

    def only_last(url):
        calls.append(url)
        if url.endswith("page_size=100&site=xoiche"):
            return {"results": [{"id": 2}], "next": None}
        raise urllib.error.HTTPError(url, 403, "x", {}, None)

    assert fm.fetch_with_variants(only_last, "https://xoiche.live")[0] == [{"id": 2}]
    assert len(calls) == 3


def test_query_variants_do_not_mask_other_errors():
    def boom(url):
        raise urllib.error.HTTPError(url, 500, "x", {}, None)

    try:
        fm.fetch_with_variants(boom, "https://xoiche.live")
        raise AssertionError("500 phải được ném")
    except urllib.error.HTTPError as e:
        assert e.code == 500


def test_vsc_query_always_requests_info_and_livestreams():
    now = datetime(2026, 12, 19, 3, 0, tzinfo=timezone.utc)
    for live_only in (False, True):
        q = vsc_tv.build_query(now, 1, live_only)
        assert "returnList=info" in q and "returnList=livestreams" in q and "isIncludedRelation=true" in q
        assert "companyIds" not in q
    assert "returnList=info%2Clivestreams" in vsc_tv.build_query(now, 1, False, "comma")
    assert "returnList%5B%5D=info" in vsc_tv.build_query(now, 1, False, "bracket")


def test_live_card_without_stream_links_to_match_page():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert 'const pageBtn = !embedUrl && !hasLink && cat === "live" && m._external && origin && !rootUrls.includes(origin.url);' in html
    assert 'class="watch-btn page-link"' in html and "vscvn\\.com\\/truc-tiep\\/" in html


def test_safe_embed_url_only_matchora_embed():
    import sportsh_lib as L

    assert L.safe_embed_url("https://matchora.pro/embed/match/2540149") == "https://matchora.pro/embed/match/2540149"
    assert L.safe_embed_url("https://matchora.pro/embed/channel/646973")
    for bad in ("http://matchora.pro/embed/match/1", "https://matchora.pro.evil.com/embed/match/1", "https://matchora.pro/embed/match/1?x=1",
                "https://matchora.pro/embed/match/abc", "javascript:alert(1)", "", None):
        assert L.safe_embed_url(bad) == "", bad


def test_client_embed_player_has_no_sandbox_and_resets():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    tag = html.split('id="embedFrame"')[1].split(">")[0]
    assert "sandbox" not in tag  # trình phát matchora từ chối chạy trong iframe sandbox
    assert html.count('classList.remove("embed")') >= 3  # openPlayer, playUrl, closePlayer
    assert "function openEmbed(m, startIdx)" in html and "_embedUrl: safeEmbedUrl(ch.embed_url)" in html
    assert '"Khung chính"' in html and "_embedUrls:" in html


def test_embed_only_live_match_counts_as_linked():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "function hasWatchLink(m)" in html
    assert "if (onlyHasLink && !hasWatchLink(m)) return false;" in html
    assert "const withLink = allMatches.filter(hasWatchLink).length;" in html


def test_drop_shadowed_vsc_keeps_signed_api_link():
    import sportsh_lib as L

    items = [
        {"source": "vuasan", "url": "https://wncdnhls-global.losartang.org/live/vsc-channel-17.m3u8", "blv": "Tôn Quyền"},   # playlist tổng hợp
        {"source": "vuasan", "match_id": "1l4rjnh9vg5vm7v", "url": "https://wncdnhls-global.losartang.org/SIG:1/1797679860/live/vsc-channel-17.m3u8"},
        {"source": "vuasan", "url": "https://wncdnhls-global.losartang.org/live/vsc-channel-18.m3u8"},                           # kênh khác: giữ
        {"source": "cola", "url": "https://x.example.com/live/vsc-channel-17.m3u8"},                                              # nguồn khác: giữ
    ]
    dropped = L.drop_shadowed_vsc(items)
    assert len(dropped) == 1 and dropped[0]["url"].endswith("/live/vsc-channel-17.m3u8") and "match_id" not in dropped[0]
    assert len(items) == 3 and any(i.get("match_id") for i in items)


def test_nembien_embed_urls_match_first_then_channels():
    import sportsh_lib as L

    row = {"embed_url": "https://matchora.pro/embed/match/2583744",
           "channels": [{"embed_url": "https://matchora.pro/embed/channel/2030981"}, {"embed_url": "https://matchora.pro/embed/channel/646973"},
                        {"embed_url": "https://evil.example.com/x"}, {"embed_url": "https://matchora.pro/embed/channel/2030981"}, "rác"]}
    assert L.nembien_embed_urls(row) == ["https://matchora.pro/embed/match/2583744", "https://matchora.pro/embed/channel/2030981",
                                          "https://matchora.pro/embed/channel/646973"]
    assert L.nembien_embed_urls({}) == [] and len(L.nembien_embed_urls({"channels": [{"embed_url": f"https://matchora.pro/embed/channel/{i}"} for i in range(20)]})) == 6

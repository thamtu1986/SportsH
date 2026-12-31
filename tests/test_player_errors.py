from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "index.html").read_text(encoding="utf-8")


def test_hls_fail_message_covers_each_cause():
    assert "function hlsFailMessage(code, origin, hostsTried, log)" in HTML
    assert "c === 404 || c === 410" in HTML and "Link stream không còn" in HTML
    assert "c === 401 || c === 403" in HTML
    assert "c >= 500" in HTML
    assert "showFail(hlsFailMessage(code, origin, tried.size, tried.log) + srcHint, true);" in HTML
    assert "Stream lỗi hoặc bị CDN chặn (403/CORS)" not in HTML


def test_giovang_has_no_blocked_origin_site():
    # giovang.cash chuyển sang giovang.click, bị Cloudflare chặn (31/12/2026)
    assert "https://giovang.cash" not in HTML and "https://giovang.click" not in HTML


def test_cdn_sibling_host_failover_wired():
    assert "function nextCdnHost(url, tried)" in HTML
    assert "tried.size >= 5" in HTML
    assert "playUrl(alt, title, matchCtx, sess, tried);" in HTML
    assert "function playUrl(rawUrl, title, matchCtx, session, triedHosts)" in HTML


def test_chuoichien_origin_uses_current_domain():
    assert 'chuoichien: ["Chuối Chiên",  ["https://live14.chuoichientv.me/"' in HTML


def test_client_billiards_fallback_has_word_boundaries():
    assert r"\bbi[\s-]?a\b(?!\s*[oô]m)|\bbida\b" in HTML
    assert "bi-a|bi a" not in HTML


def test_footer_shows_running_version():
    assert 'f.textContent.replace("SportsH v2", "SportsH v" + APP_VERSION)' in HTML


def test_stale_hls_events_are_ignored_after_host_failover():
    assert "const inst = new Hls({" in HTML
    assert "inst.on(Hls.Events.ERROR, (_, data) => {" in HTML
    assert HTML.count("if (hls !== inst || !isCurrentSession()) return;") == 2


def test_media_errors_recover_and_report_real_cause():
    assert 'data.type === "mediaError"' in HTML and "inst.recoverMediaError()" in HTML
    assert "bufferAppendError" in HTML and "lỗi tạm thời" in HTML
    assert HTML.index("recoverMediaError") < HTML.index('logRuntime("hls_fatal"')


def test_media_error_escalation_ladder_and_safe_mode():
    assert "const mediaState = { recoveries: 0, safe: false };" in HTML
    assert "inst.swapAudioCodec(); inst.recoverMediaError(); return;" in HTML
    assert "startHls(true);" in HTML and "startHls(false);" in HTML
    assert "enableWorker: !safe" in HTML and "lowLatencyMode: !safe" in HTML
    assert 'x.media ? "lỗi media" : "lỗi mạng/CORS"' in HTML


def test_token_bound_403_explained():
    assert "wsSession=|wsBindIP=|wsIPSercert=|wsSecret=" in HTML
    assert "token gắn với phiên và IP người xem" in HTML

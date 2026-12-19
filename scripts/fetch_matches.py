import json, os, urllib.error, urllib.request, time, ssl, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

CTX = ssl.create_default_context()
ALLOWED = ("xoiche.live", "www.xoiche.live")

def host_ok(url):
    try:
        p = urlparse(url)
        return p.scheme == "https" and (p.hostname or "").lower() in ALLOWED
    except Exception:
        return False

class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not host_ok(newurl):
            raise urllib.error.HTTPError(newurl, code, "redirect host blocked", headers, fp)
        return urllib.request.HTTPRedirectHandler.redirect_request(
            self, req, fp, code, msg, headers, newurl
        )

opener = urllib.request.build_opener(SafeRedirect(), urllib.request.HTTPSHandler(context=CTX))

# Xoiche (Cloudflare) có lúc trả 403 cho yêu cầu từ máy chủ GitHub Actions khi User-Agent là "bot".
# Thử lần lượt các bộ header (giống trình duyệt đang mở xoiche.live trước, bản cũ sau); chỉ đổi bộ khi gặp 403.
HEADER_PROFILES = (
    {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
        "Referer": "https://xoiche.live/",
        "Origin": "https://xoiche.live",
    },
    {"User-Agent": "Mozilla/5.0 SportsH-Bot", "Accept": "application/json"},
)


def _get_direct(url):
    last = None
    for i, hdrs in enumerate(HEADER_PROFILES):
        req = urllib.request.Request(url, headers=hdrs)
        try:
            with opener.open(req, timeout=30) as r:
                if i:
                    print(f"NOTE: xoiche trả 200 với bộ header #{i + 1}")
                return json.load(r)
        except urllib.error.HTTPError as e:
            last = e
            if e.code != 403:
                raise
    raise last


# Cloudflare chặn IP máy chủ GitHub (403 với mọi bộ header) → đi qua Worker proxy của chính bạn (worker/xoiche-proxy.js).
# Bật bằng biến repository XOICHE_PROXY = https://<tên>.workers.dev ; không đặt thì hành vi như cũ.
_DIRECT_BLOCKED = False


def proxy_base():
    v = (os.environ.get("XOICHE_PROXY") or "").strip().rstrip("/")
    try:
        p = urlparse(v)
    except Exception:
        return ""
    if p.scheme == "https" and (p.hostname or "").lower().endswith(".workers.dev") and not p.path.strip("/"):
        return v
    return ""


def proxy_url(url, base):
    p = urlparse(url)
    return base + p.path + ("?" + p.query if p.query else "")


def describe_http_error(e):
    """Một dòng chẩn đoán cho HTTPError: ai trả 403 (Worker hay Cloudflare phía trước) + đầu nội dung trả về."""
    h = getattr(e, "headers", None) or {}
    try:
        body = (e.read() or b"")[:160].decode("utf-8", "replace").replace("\n", " ")
    except Exception:
        body = ""
    keys = ("x-sportsh-proxy", "x-upstream-status", "server", "cf-ray", "cf-mitigated", "content-type")
    got = {k: h.get(k) for k in keys if h.get(k)}
    return f"HTTP {getattr(e, 'code', '?')} headers={got} body={body!r}"


def _get_proxy(url, base):
    req = urllib.request.Request(
        proxy_url(url, base),
        headers={
            "User-Agent": HEADER_PROFILES[0]["User-Agent"],
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
        },
    )
    try:
        with opener.open(req, timeout=40) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        print("WARN: proxy", proxy_url(url, base).replace(base, "<proxy>"), "->", describe_http_error(e))
        raise


def get(url):
    global _DIRECT_BLOCKED
    if not host_ok(url):
        raise ValueError("host not allowed: " + url[:80])
    base = proxy_base()
    if base and _DIRECT_BLOCKED:
        return _get_proxy(url, base)
    try:
        return _get_direct(url)
    except urllib.error.HTTPError as e:
        if e.code == 403 and base:
            _DIRECT_BLOCKED = True
            print("NOTE: xoiche 403 từ IP GitHub — chuyển sang Worker proxy")
            return _get_proxy(url, base)
        raise


def report_failure(msg):
    """Lỗi lấy trận không được nuốt im lặng: annotation vàng + tóm tắt job (job vẫn xanh vì giữ snapshot cũ)."""
    print("::warning title=xoiche fetch failed::" + msg)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        try:
            with open(path, "a", encoding="utf-8") as f:
                f.write("### ⚠ matches.json KHÔNG được cập nhật\n" + msg + "\n")
        except OSError:
            pass


# Trần phân trang: 8 × 100 = 800 từng gần chạm (snapshot 785 trận). Nâng lên 20 và cảnh báo khi vẫn chạm trần.
PAGE_SIZE = 100
MAX_PAGES = int(os.environ.get("MAX_MATCH_PAGES", "20"))

# Trận `scheduled` ngoài cửa sổ này bị bỏ: API có >2000 trận (đa số lịch xa / lịch cũ không bao giờ cập nhật),
# còn client chỉ hiện ~100 trận sắp tới gần nhất. Chỉnh bằng MAX_AHEAD_DAYS / MAX_PAST_HOURS.
MAX_AHEAD_DAYS = float(os.environ.get("MAX_AHEAD_DAYS", "3"))
MAX_PAST_HOURS = float(os.environ.get("MAX_PAST_HOURS", "36"))

STREAM_OK_STATUS = ("live", "inplay", "1h", "2h", "ht", "half_time", "halftime")
FINISHED_STATUS = ("finished", "ft", "after_pen", "after_et", "postponed", "cancelled")


def _is_hls(u):
    return bool(u) and ".m3u8" in str(u)


def has_stream(m):
    if _is_hls(m.get("primary_stream_url")) or _is_hls(m.get("backup_stream_url")):
        return True
    for c in m.get("commentators") or []:
        if _is_hls(c.get("stream_url")) or _is_hls(c.get("flv_stream_url")):
            return True
    for c in m.get("commentator_streams") or []:
        if _is_hls(c.get("stream_url")):
            return True
        if _is_hls((c.get("commentator") or {}).get("stream_url")):
            return True
    return False


def is_relevant(m):
    st = str(m.get("status") or "").lower()
    if st in STREAM_OK_STATUS:
        return True
    if st in FINISHED_STATUS:
        return has_stream(m)
    return True


def _parse_start(m):
    try:
        dt = datetime.fromisoformat(str(m.get("start_time")).replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def in_window(m, now=None, ahead_days=None, past_hours=None):
    """Chỉ lọc trận `scheduled`; live/finished do is_relevant quyết định. Không parse được giờ → giữ."""
    if str(m.get("status") or "").lower() != "scheduled":
        return True
    t = _parse_start(m)
    if t is None:
        return True
    now = now or datetime.now(timezone.utc)
    ahead = timedelta(days=MAX_AHEAD_DAYS if ahead_days is None else ahead_days)
    past = timedelta(hours=MAX_PAST_HOURS if past_hours is None else past_hours)
    return now - past <= t <= now + ahead


def fetch_all_pages(get_fn, base, first_url, max_pages=MAX_PAGES, sleep=time.sleep):
    """Đi theo `next` tới hết hoặc max_pages. Trả (results, truncated, pages)."""
    url = first_url
    results = []
    seen = set()
    pages = 0
    while url and pages < max_pages:
        data = get_fn(url)
        pages += 1
        fresh = []
        for m in data.get("results") or []:
            mid = m.get("id") if isinstance(m, dict) else None
            if mid is not None:
                if mid in seen:
                    continue
                seen.add(mid)
            fresh.append(m)
        results.extend(fresh)
        if not fresh:
            # trang không có trận mới (API lặp trang / `next` không tiến) → dừng, không coi là bị cắt
            print(f"WARN: trang {pages} không có trận mới — dừng phân trang")
            return results, False, pages
        nxt = data.get("next")
        if not nxt:
            return results, False, pages
        cand = nxt if str(nxt).startswith("http") else base + str(nxt)
        if not host_ok(cand):
            print("skip next host", cand[:80])
            return results, False, pages
        url = cand
        sleep(0.2)
    # thoát vì chạm trần trong khi vẫn còn trang kế tiếp
    return results, bool(url), pages


# WAF của xoiche chặn (trang "Sorry, you have been blocked") đúng tổ hợp ordering=smart&page_size=100&site=xoiche —
# URL giao diện web của chính họ — còn từng tham số riêng lẻ thì qua (thử 19/12/2026). Thử lần lượt các biến thể gần
# nhất; giữ ordering=smart vì API có >58000 trận và chỉ lấy 2000 trận đầu.
QUERY_VARIANTS = (
    f"ordering=smart&page_size={PAGE_SIZE}",
    f"ordering=smart&page_size={PAGE_SIZE // 2}&site=xoiche",
    f"ordering=smart&page_size={PAGE_SIZE}&site=xoiche",
)


def fetch_with_variants(get_fn, base, max_pages=MAX_PAGES):
    """Thử từng biến thể query; chỉ chuyển biến thể khi gặp 403. → (results, truncated, pages)."""
    last = None
    for q in QUERY_VARIANTS:
        try:
            out = fetch_all_pages(get_fn, base, base + "/api/matches/?" + q, max_pages=max_pages)
        except urllib.error.HTTPError as e:
            if e.code != 403:
                raise
            print("WARN: xoiche 403 với query", q, "— thử biến thể khác")
            last = e
            continue
        print("NOTE: query dùng được:", q)
        return out
    raise last


def main() -> int:
    try:
        base = "https://xoiche.live"
        results, truncated, pages = fetch_with_variants(get, base)
        if truncated:
            msg = f"đạt trần {MAX_PAGES} trang ({len(results)} trận) nhưng API vẫn còn trang tiếp — dữ liệu bị cắt, hãy nâng MAX_MATCH_PAGES"
            print("::warning title=fetch_matches truncated::" + msg)
            print("WARN:", msg)

        now = datetime.now(timezone.utc)
        watch = [m for m in results if is_relevant(m) and in_window(m, now)]
        print(f"raw={len(results)} pages={pages} kept={len(watch)} (scheduled trong -{MAX_PAST_HOURS:g}h..+{MAX_AHEAD_DAYS:g}d)")
        if not results:
            if Path("matches.json").is_file():
                print("WARN: xoiche returned 0 results — keep previous matches.json")
                report_failure("xoiche trả 0 trận — giữ matches.json cũ")
                return 0
            print("ERR: xoiche returned 0 results and no previous matches.json")
            return 1
        out = {
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "count": len(watch),
            "results": watch,
        }
        with open("matches.json", "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
        print("saved", len(watch), "matches")
        return 0
    except Exception as e:
        if Path("matches.json").is_file():
            print("WARN: xoiche fetch failed — keep previous matches.json:", type(e).__name__, e)
            hint = " (đặt biến repo XOICHE_PROXY + triển khai worker/xoiche-proxy.js)" if "403" in str(e) and not proxy_base() else ""
            report_failure(f"{type(e).__name__}: {e} — giữ matches.json cũ, Snapshot trên web sẽ đứng{hint}")
            return 0
        print("ERR: xoiche fetch failed and no previous matches.json:", type(e).__name__, e)
        return 1


if __name__ == "__main__":
    sys.exit(main())

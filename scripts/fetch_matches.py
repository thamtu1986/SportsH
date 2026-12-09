import json, os, urllib.request, time, ssl, sys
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

def get(url):
    if not host_ok(url):
        raise ValueError("host not allowed: " + url[:80])
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 SportsH-Bot",
        "Accept": "application/json",
    })
    with opener.open(req, timeout=30) as r:
        return json.load(r)

# Trần phân trang: 8 × 100 = 800 từng gần chạm (snapshot 785 trận). Nâng lên 20 và cảnh báo khi vẫn chạm trần.
PAGE_SIZE = 100
MAX_PAGES = int(os.environ.get("MAX_MATCH_PAGES", "20"))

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


def fetch_all_pages(get_fn, base, first_url, max_pages=MAX_PAGES, sleep=time.sleep):
    """Đi theo `next` tới hết hoặc max_pages. Trả (results, truncated, pages)."""
    url = first_url
    results = []
    pages = 0
    while url and pages < max_pages:
        data = get_fn(url)
        pages += 1
        results.extend(data.get("results") or [])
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


def main() -> int:
    try:
        base = "https://xoiche.live"
        url = base + f"/api/matches/?ordering=smart&page_size={PAGE_SIZE}&site=xoiche"
        results, truncated, pages = fetch_all_pages(get, base, url)
        if truncated:
            msg = f"đạt trần {MAX_PAGES} trang ({len(results)} trận) nhưng API vẫn còn trang tiếp — dữ liệu bị cắt, hãy nâng MAX_MATCH_PAGES"
            print("::warning title=fetch_matches truncated::" + msg)
            print("WARN:", msg)

        watch = [m for m in results if is_relevant(m)]
        if not results:
            if Path("matches.json").is_file():
                print("WARN: xoiche returned 0 results — keep previous matches.json")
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
            return 0
        print("ERR: xoiche fetch failed and no previous matches.json:", type(e).__name__, e)
        return 1


if __name__ == "__main__":
    sys.exit(main())

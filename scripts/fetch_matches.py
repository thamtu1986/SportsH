import json, urllib.request, time, ssl, sys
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

try:
    base = "https://xoiche.live"
    url = base + "/api/matches/?ordering=smart&page_size=100&site=xoiche"
    results = []
    for _ in range(8):
        data = get(url)
        results.extend(data.get("results") or [])
        nxt = data.get("next")
        if not nxt:
            break
        cand = nxt if str(nxt).startswith("http") else base + str(nxt)
        if not host_ok(cand):
            print("skip next host", cand[:80])
            break
        url = cand
        time.sleep(0.2)

    def has_stream(m):
        def ok(u):
            return u and ".m3u8" in str(u)
        if ok(m.get("primary_stream_url")) or ok(m.get("backup_stream_url")):
            return True
        for c in m.get("commentators") or []:
            if ok(c.get("stream_url")) or ok(c.get("flv_stream_url")):
                return True
        for c in m.get("commentator_streams") or []:
            if ok(c.get("stream_url")):
                return True
            if ok((c.get("commentator") or {}).get("stream_url")):
                return True
        return False

    def is_relevant(m):
        st = str(m.get("status") or "").lower()
        if st in ("live", "inplay", "1h", "2h", "ht", "half_time", "halftime"):
            return True
        if st in ("finished", "ft", "after_pen", "after_et", "postponed", "cancelled"):
            return has_stream(m)
        return True

    watch = [m for m in results if is_relevant(m)]
    if not results:
        if Path("matches.json").is_file():
            print("WARN: xoiche returned 0 results — keep previous matches.json")
            sys.exit(0)
        print("ERR: xoiche returned 0 results and no previous matches.json")
        sys.exit(1)
    out = {
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "count": len(watch),
        "results": watch,
    }
    with open("matches.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print("saved", len(watch), "matches")
except Exception as e:
    if Path("matches.json").is_file():
        print("WARN: xoiche fetch failed — keep previous matches.json:", type(e).__name__, e)
        sys.exit(0)
    print("ERR: xoiche fetch failed and no previous matches.json:", type(e).__name__, e)
    sys.exit(1)

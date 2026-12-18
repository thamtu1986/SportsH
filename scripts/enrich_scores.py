from pathlib import Path
import json, os, ssl, time, urllib.request, urllib.parse
from datetime import datetime, timedelta, timezone

KEY = (os.environ.get("API_FOOTBALL_KEY") or "").strip()
CTX = ssl.create_default_context()
OUT = "scores.json"

def load_prev():
    try:
        with open(OUT, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {"items": []}
    except Exception:
        return {"items": [], "updated_at": None}

def api_get(path, params=None):
    q = ("?" + urllib.parse.urlencode(params)) if params else ""
    url = "https://v3.football.api-sports.io" + path + q
    req = urllib.request.Request(
        url,
        headers={
            "x-apisports-key": KEY,
            "Accept": "application/json",
            "User-Agent": "SportsH-Workflow/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=45, context=CTX) as r:
        return json.load(r)

def norm(s):
    import unicodedata, re
    s = unicodedata.normalize("NFD", str(s or "").lower().replace("đ", "d"))   # đ/Đ không tách được bằng NFD
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()

def age_minutes(ts):
    if not ts:
        return 1e9
    try:
        pt = datetime.strptime(str(ts).replace("Z", "").split(".")[0], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - pt).total_seconds() / 60.0
    except Exception:
        return 1e9


def main() -> None:

    prev = load_prev()
    if not KEY:
        print("SKIP API-Football: secret API_FOOTBALL_KEY chưa cấu hình")
        # giữ file cũ nếu có
        if not os.path.exists(OUT):
            with open(OUT, "w", encoding="utf-8") as f:
                json.dump({"updated_at": None, "items": [], "note": "no_api_key"}, f)
        return

    # SH-29/30: tách timestamp + giảm quota
    items = []
    seen = set()
    today = datetime.now(timezone.utc).date()
    request_count = 0
    live_fetched_at = prev.get("live_fetched_at")
    fixtures_fetched_at = prev.get("fixtures_fetched_at")

    # Fixtures theo ngày: chỉ gọi nếu chưa có hoặc > 6 giờ (không 288 req/ngày)
    fetch_fixtures = age_minutes(fixtures_fetched_at) >= 360 or not (prev.get("items") or [])
    day_ok = {}  # day -> bool success
    if fetch_fixtures:
        for delta in (0, -1):
            day = (today + timedelta(days=delta)).isoformat()
            day_ok[day] = False
            try:
                data = api_get("/fixtures", {"date": day})
                request_count += 1
            except Exception as e:
                print("API err", day, e)
                # SH-38: giữ items cũ của đúng ngày
                for it in prev.get("items") or []:
                    if str(it.get("date") or "") == day and it.get("status") != "live":
                        key = norm(it.get("home")) + "|" + norm(it.get("away")) + "|" + day
                        if key not in seen:
                            seen.add(key)
                            items.append(it)
                continue
            # SH-37: response hợp lệ (có key response, không errors nghiêm trọng)
            if not isinstance(data, dict) or "response" not in data:
                print("API invalid payload", day)
                for it in prev.get("items") or []:
                    if str(it.get("date") or "") == day and it.get("status") != "live":
                        key = norm(it.get("home")) + "|" + norm(it.get("away")) + "|" + day
                        if key not in seen:
                            seen.add(key)
                            items.append(it)
                continue
            errs = data.get("errors")
            if errs and (isinstance(errs, dict) and len(errs) or isinstance(errs, list) and len(errs)):
                print("API errors payload", day, errs)
                for it in prev.get("items") or []:
                    if str(it.get("date") or "") == day and it.get("status") != "live":
                        key = norm(it.get("home")) + "|" + norm(it.get("away")) + "|" + day
                        if key not in seen:
                            seen.add(key)
                            items.append(it)
                continue
            resp = data.get("response") or []
            day_ok[day] = True
            print("fixtures", day, len(resp))
            for row in resp:
                fx = row.get("fixture") or {}
                teams = row.get("teams") or {}
                goals = row.get("goals") or {}
                st = ((fx.get("status") or {}).get("short") or "").upper()
                home = ((teams.get("home") or {}).get("name")) or ""
                away = ((teams.get("away") or {}).get("name")) or ""
                if not home or not away:
                    continue
                key = norm(home) + "|" + norm(away) + "|" + day
                if key in seen:
                    continue
                seen.add(key)
                hs, aws = goals.get("home"), goals.get("away")
                status_out = "finished" if st in ("FT", "AET", "PEN") else (
                    "live" if st in ("1H", "2H", "HT", "ET", "BT", "P", "LIVE") else "scheduled"
                )
                items.append({
                    "home": home,
                    "away": away,
                    "home_score": hs,
                    "away_score": aws,
                    "status": status_out,
                    "date": day,
                    "league": ((row.get("league") or {}).get("name")) or "",
                    "api_status": st,
                    "fixture_id": fx.get("id"),
                })
            time.sleep(0.35)
        # SH-37: chỉ cập nhật timestamp nếu ít nhất 1 ngày thành công
        if any(day_ok.values()):
            fixtures_fetched_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            print("fixtures_fetched_at updated", day_ok)
        else:
            print("fixtures_fetched_at NOT updated — all days failed")
    else:
        print("SKIP fixtures by date — age_min", round(age_minutes(fixtures_fetched_at), 1))
        for it in prev.get("items") or []:
            if it.get("status") != "live":
                key = norm(it.get("home")) + "|" + norm(it.get("away")) + "|" + str(it.get("date") or "")
                if key not in seen:
                    seen.add(key)
                    items.append(it)

    # Live: throttle theo live_fetched_at (KHÔNG dùng updated_at)
    fetch_live = age_minutes(live_fetched_at) >= 25
    if not fetch_live:
        print("SKIP live endpoint — live_fetched_at age", round(age_minutes(live_fetched_at), 1), "min < 25")
        for it in prev.get("items") or []:
            if it.get("status") == "live":
                key = norm(it.get("home")) + "|" + norm(it.get("away")) + "|" + str(it.get("date") or "")
                if key not in seen:
                    seen.add(key)
                    items.append(it)
                else:
                    # cập nhật score từ bản live cũ vào items
                    for j, cur in enumerate(items):
                        if norm(cur.get("home")) == norm(it.get("home")) and norm(cur.get("away")) == norm(it.get("away")):
                            if it.get("home_score") is not None:
                                items[j] = dict(cur)
                                items[j]["home_score"] = it.get("home_score")
                                items[j]["away_score"] = it.get("away_score")
                                items[j]["status"] = "live"
                                items[j]["api_status"] = it.get("api_status") or items[j].get("api_status")
                            break
    else:
        try:
            data = api_get("/fixtures", {"live": "all"})
            request_count += 1
            for row in data.get("response") or []:
                fx = row.get("fixture") or {}
                teams = row.get("teams") or {}
                goals = row.get("goals") or {}
                home = ((teams.get("home") or {}).get("name")) or ""
                away = ((teams.get("away") or {}).get("name")) or ""
                if not home or not away:
                    continue
                day = (fx.get("date") or "")[:10]
                key = norm(home) + "|" + norm(away) + "|" + day
                fid = fx.get("id")
                if key in seen:
                    for it in items:
                        if norm(it["home"]) == norm(home) and norm(it["away"]) == norm(away):
                            it["home_score"] = goals.get("home")
                            it["away_score"] = goals.get("away")
                            it["status"] = "live"
                            it["api_status"] = ((fx.get("status") or {}).get("short")) or it.get("api_status")
                            if fid:
                                it["fixture_id"] = fid
                            break
                    continue
                seen.add(key)
                items.append({
                    "home": home,
                    "away": away,
                    "home_score": goals.get("home"),
                    "away_score": goals.get("away"),
                    "status": "live",
                    "date": day,
                    "league": ((row.get("league") or {}).get("name")) or "",
                    "api_status": ((fx.get("status") or {}).get("short")) or "",
                    "fixture_id": fid,
                })
            live_fetched_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            print("live fixtures merged", len(data.get("response") or []))
        except Exception as e:
            print("live fetch skip", e)
            # không cập nhật live_fetched_at khi lỗi

    print("API-Football request_count", request_count)

    # Quality: không ghi rỗng nếu trước đó có data
    if not items and prev.get("items"):
        if Path("scores.json").is_file():
            print("WARN: API-Football empty — keep previous scores.json")
            return
        print("WARN: API-Football empty — scores.json stays empty")
        return

    out = {
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "fixtures_fetched_at": fixtures_fetched_at,
        "live_fetched_at": live_fetched_at,
        "request_count": request_count,
        "count": len(items),
        "source": "api-football",
        "items": items,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print("saved scores.json", len(items))


if __name__ == "__main__":
    main()

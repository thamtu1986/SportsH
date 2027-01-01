import json, urllib.request, time, re, ssl, os
from collections import Counter
from datetime import datetime, timedelta, timezone

try:
    from sportsh_lib import (
        validate_stream_url,
        quality_gate,
        team_names_compatible,
        norm_team_key,
        should_hard_fail_stale,
        MAX_SNAPSHOT_AGE_HOURS,
        parse_m3u_entry_name,
        assign_sports,
        propagate_scores,
        fill_leagues,
        host_allowed,
        clean_logos,
        fix_mistranslated_names,
        normalize_sessions,
        apply_live_flags,
        BIAOM_DOMAINS,
        is_biaom_url,
        nembien_row_state,
        find_hls_urls,
        safe_embed_url,
        nembien_embed_urls,
        drop_shadowed_vsc,
        fill_cola_twins,
        find_stream_ids,
        saigon_hls_url,
    )
except ImportError:
    import sys
    from pathlib import Path as _P
    sys.path.insert(0, str(_P(__file__).resolve().parent))
    from sportsh_lib import (
        validate_stream_url,
        quality_gate,
        team_names_compatible,
        norm_team_key,
        should_hard_fail_stale,
        MAX_SNAPSHOT_AGE_HOURS,
        parse_m3u_entry_name,
        assign_sports,
        propagate_scores,
        fill_leagues,
        host_allowed,
        clean_logos,
        fix_mistranslated_names,
        normalize_sessions,
        apply_live_flags,
        BIAOM_DOMAINS,
        is_biaom_url,
        nembien_row_state,
        find_hls_urls,
        safe_embed_url,
        nembien_embed_urls,
        drop_shadowed_vsc,
        fill_cola_twins,
        find_stream_ids,
        saigon_hls_url,
    )

from soop_billiards import build_items, choose_games, infer_tz_hours, map_match_status, schedule_bounds  # noqa: E402
import choang_tv  # noqa: E402
import vsc_tv  # noqa: E402
import saoke_tv  # noqa: E402
import sutbong_tv  # noqa: E402
import hoiquan_tv  # noqa: E402
import khoga_tv  # noqa: E402
import thovang_tv  # noqa: E402

# Xác minh TLS đầy đủ (không tắt CERT)
CTX = ssl.create_default_context()

# Allowlist host nằm ở sportsh_lib.ALLOWED_HOSTS (hostname cụ thể, không tin mọi subdomain onrender.com)

class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not host_allowed(newurl):
            raise urllib.error.HTTPError(newurl, code, "redirect host blocked", headers, fp)
        return urllib.request.HTTPRedirectHandler.redirect_request(
            self, req, fp, code, msg, headers, newurl
        )

opener = urllib.request.build_opener(
    SafeRedirect(), urllib.request.HTTPSHandler(context=CTX)
)

def get_bytes(url, timeout=45, headers=None):
    if not host_allowed(url):
        raise ValueError("host not allowed: " + url[:80])
    hdrs = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) SportsH-Bot",
        "Accept": "application/json, text/plain, */*",
    }
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    with opener.open(req, timeout=timeout) as r:
        return r.read()

def get_text(url):
    return get_bytes(url).decode("utf-8", "replace")

def get_json(url, headers=None):
    return json.loads(get_bytes(url, headers=headers).decode("utf-8", "replace"))

def post_json(url, body, headers=None, timeout=25):
    """POST JSON qua cùng opener an toàn (allowlist host + chặn redirect sang host lạ + xác minh TLS)."""
    if not host_allowed(url):
        raise ValueError("host not allowed: " + url[:80])
    hdrs = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) SportsH-Bot",
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json",
    }
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=hdrs, method="POST")
    with opener.open(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))

def parse_m3u(text, source):
    out = []
    cur = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#EXTINF:"):
            comma = line.find(",")
            meta = line[:comma] if comma >= 0 else line
            name = line[comma+1:].strip() if comma >= 0 else "Kênh"
            g = re.search(r'group-title="([^"]*)"', meta, re.I)
            logo_m = re.search(r'tvg-logo="([^"]*)"', meta, re.I)
            cur = {
                "name": name,
                "group": g.group(1) if g else "",
                "logo": logo_m.group(1) if logo_m else "",
                "source": source,
                "url": "",
            }
        elif not line.startswith("#") and cur is not None:
            if line.startswith("http"):
                cur["url"] = line
                out.append(cur)
            cur = None
    return out

def pick_stream_url(obj):
    """Tìm URL m3u8 trong object / list lồng nhau."""
    if not obj:
        return None
    candidates = []
    def walk(x, depth=0):
        if depth > 6 or x is None:
            return
        if isinstance(x, str):
            if x.startswith("http") and (".m3u8" in x or "m3u8" in x):
                candidates.append(x)
            return
        if isinstance(x, dict):
            for k in ("sourceUrl", "stream_url", "streamUrl", "playStreamAddress2",
                      "playStreamAddress", "url", "link", "streamSourceFhd",
                      "streamSource", "flv_stream_url", "primary_stream_url"):
                v = x.get(k)
                if isinstance(v, str) and v.startswith("http"):
                    candidates.append(v)
            for v in x.values():
                walk(v, depth + 1)
        elif isinstance(x, list):
            for i in x:
                walk(i, depth + 1)
    walk(obj)
    # Ưu tiên m3u8
    for c in candidates:
        if ".m3u8" in c:
            return c
    return candidates[0] if candidates else None

def parse_fixture_api(data, source, label):
    out = []
    items = []
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        for k in ("data", "results", "fixtures", "matches", "items"):
            if k in data and data[k] is not None:
                v = data[k]
                if isinstance(v, list):
                    items = v
                elif isinstance(v, dict):
                    items = list(v.values())
                break
    for item in items:
        if not isinstance(item, dict):
            continue
        home = (item.get("homeTeam") or item.get("home_team") or {})
        away = (item.get("awayTeam") or item.get("away_team") or {})
        if isinstance(home, str):
            home_name = home
        else:
            home_name = home.get("name") or home.get("teamName") or item.get("home_name") or "?"
        if isinstance(away, str):
            away_name = away
        else:
            away_name = away.get("name") or away.get("teamName") or item.get("away_name") or "?"
        title = item.get("title") or item.get("name") or f"{home_name} VS {away_name}"
        league = ""
        for lk in ("league", "tournament", "competition"):
            lv = item.get(lk)
            if isinstance(lv, dict):
                league = lv.get("name") or ""
            elif isinstance(lv, str):
                league = lv
            if league:
                break
        # thời gian
        ts = item.get("matchTime") or item.get("start_time") or item.get("kickoff") or item.get("startTime")
        time_label = ""
        if isinstance(ts, (int, float)) and ts > 1e9:
            try:
                time_label = datetime.fromtimestamp(ts if ts < 1e12 else ts/1000).strftime("%H:%M - %d/%m")
            except Exception:
                pass
        elif isinstance(ts, str) and ts:
            time_label = ts[:16]
        blv = ""
        streams_block = (
            item.get("streams")
            or item.get("commentators")
            or item.get("anchorAppointmentVoList")
            or item.get("commentator")
            or item
        )
        if isinstance(streams_block, list) and streams_block:
            first = streams_block[0]
            if isinstance(first, dict):
                blv = first.get("name") or first.get("commentatorName") or first.get("nickName") or ""
        url = pick_stream_url(streams_block) or pick_stream_url(item)
        if not url:
            continue
        name = title
        if time_label:
            name = f"{time_label} | {title}"
        if blv:
            name = f"{name} | {blv}"
        logo = ""
        if isinstance(home, dict):
            logo = home.get("logoUrl") or home.get("logo") or ""
        out.append({
            "name": name,
            "group": league or label,
            "logo": logo,
            "source": source,
            "url": url,
        })
    return out

all_ch = []
SOURCE_OK = 0
SOURCE_ERR = 0
seen = set()

# Nguồn tổng hợp dùng chung luồng với nguồn khác (vd. Ném Biên phát qua play.saigon8386.live như Cola/Gà Vàng):
# khoá loại trùng là (nguồn, URL) để thẻ của họ không bị nuốt khi URL đã có ở nguồn khác (client sẽ gom thẻ cùng trận).
SHARED_STREAM_SOURCES = ("nembien", "hoiquan", "khoga", "thovang")   # hoiquan: link m3u8 cùng CDN có thể đã có trong playlist tổng hợp


def _dedupe_key(ch, u):
    src = ch.get("source")
    return (src, u) if src in SHARED_STREAM_SOURCES else u


def add_items(items, tag, quiet=False):
    n = 0
    for ch in items:
        u = ch.get("url") or ""
        if not u:
            continue
        key = _dedupe_key(ch, u)
        if key in seen:
            # Cập nhật nếu bản mới có tỷ số mà bản cũ không
            for i, old in enumerate(all_ch):
                if (old.get("url") or "") == u and _dedupe_key(old, u) == key:
                    if old.get("home_score") is None and ch.get("home_score") is not None:
                        all_ch[i] = dict(old)
                        for k in ("home_score", "away_score", "match_status", "start_time", "name"):
                            if ch.get(k) is not None:
                                all_ch[i][k] = ch.get(k)
                        n += 1
                    break
            continue
        seen.add(key)
        all_ch.append(ch)
        n += 1
    if not quiet:
        print(tag, n)

# 1) M3U từ bongda-1
m3u_sources = {
    "giovang": "https://bongda-1.onrender.com/giovang.m3u",
    "cola": "https://bongda-1.onrender.com/cola.m3u",
    "phalang": "https://bongda-1.onrender.com/phalang.m3u",
}
for k, url in m3u_sources.items():
    try:
        add_items(parse_m3u(get_text(url), k), k)
    except Exception as e:
        print("ERR", k, e)


# 1a) Aggregator thtt.pages.dev — nhiều nguồn kiểu Kienplayer (Giờ Vàng, Cola, Xôi Lạc…)
def source_from_group(group, name=""):
    g = (group + " " + name).lower()
    if "cola" in g:
        return "cola"
    if "giờ vàng" in g or "giovang" in g or "gio vang" in g:
        return "giovang"
    if "phá làng" in g or "phalang" in g or "pha lang" in g:
        return "phalang"
    if "khô gà" in g or "kho ga" in g or "khoga" in g:
        return "khoga"   # v2.3.130: có nguồn Khô Gà riêng (khoga.live) → không gộp vào Gà Vàng nữa
    if "gà vàng" in g or "ga vang" in g:
        return "gavang"
    if "xôi lạc" in g or "xoi lac" in g or "xôi gấc" in g:
        return "xoilac"
    if "chuối" in g or "chuoi" in g:
        return "chuoichien"
    if "sao kê" in g or "sao ke" in g:
        return "saoke"
    if "sút bóng" in g or "sut bong" in g:
        return "sutbong"
    if "bia ôm" in g or "bia om" in g:
        return "biaom"
    if "vua sân" in g or "vua san" in g:
        return "vuasan"
    if "s8" in g:
        return "s8tv"
    if "ném biên" in g or "nem bien" in g or "nembien" in g:
        return "nembien"
    return "thtt"

try:
    thtt = get_text("https://thtt.pages.dev/tttt.m3u")
    import re as _re
    cur_name, cur_logo, cur_group = None, "", ""
    items = []
    for line in thtt.splitlines():
        line = line.strip()
        if not line or line.startswith("#EXTM3U"):
            continue
        if line.startswith("#EXTINF"):
            cur_logo, cur_group = "", ""
            lm = _re.search(r'tvg-logo="([^"]*)"', line)
            if lm:
                cur_logo = lm.group(1)
            gm = _re.search(r'group-title="([^"]*)"', line)
            if gm:
                cur_group = gm.group(1)
            parts = line.split(",", 1)
            cur_name = parts[1].strip() if len(parts) > 1 else "Live"
            # bỏ dòng meta Updated
            if cur_group.lower().startswith("updated") or (cur_name and cur_name.lower().startswith("updated")):
                cur_name = None
            continue
        if line.startswith("http") and cur_name:
            url = line.split()[0]
            if "no-signal" in url or ".m3u8" not in url.lower():
                cur_name = None
                continue
            src = source_from_group(cur_group, cur_name)
            items.append({
                "name": cur_name,
                "group": cur_group or src,
                "logo": cur_logo,
                "source": src,
                "url": url,
            })
            cur_name = None
    add_items(items, "thtt-m3u")
    print("OK thtt-m3u", len(items))
    SOURCE_OK += 1
except Exception as e:
    print("ERR thtt-m3u", e)
    SOURCE_ERR += 1


# 1b) live.m3u gộp — bổ sung kênh có .m3u8 chưa có (gán nguồn theo group-title)
try:
    live_txt = get_text("https://bongda-1.onrender.com/live.m3u")
    # tái dùng parse nhưng gán source theo group
    import re as _re
    cur_name, cur_logo, cur_group = None, "", ""
    extra_n = 0
    for line in live_txt.splitlines():
        line = line.strip()
        if line.startswith("#EXTINF"):
            cur_logo = ""
            cur_group = ""
            lm = _re.search(r'tvg-logo="([^"]*)"', line)
            if lm:
                cur_logo = lm.group(1)
            gm = _re.search(r'group-title="([^"]*)"', line)
            if gm:
                cur_group = gm.group(1)
            parts = line.split(",", 1)
            cur_name = parts[1].strip() if len(parts) > 1 else "Live"
        elif line.startswith("http") and cur_name:
            url = line.split()[0]
            if ".m3u8" not in url.lower():
                cur_name = None
                continue
            g = (cur_group + " " + cur_name).lower()
            if any(x in g for x in ("cola", "cltv")):
                src = "cola"
            elif any(x in g for x in ("pha", "phalang", "phải lang")):
                src = "phalang"
            elif any(x in g for x in ("giờ vàng", "giovang", "gio vang", "vàng tv")):
                src = "giovang"
            else:
                # Không đoán thương hiệu — gắn thtt
                src = "thtt"
            before = len(seen)
            add_items([{
                "name": cur_name,
                "group": cur_group or src,
                "logo": cur_logo,
                "source": src,
                "url": url,
            }], "live-hub", quiet=True)
            if len(seen) > before:
                extra_n += 1
            cur_name = None
    print("live-hub added", extra_n)
except Exception as e:
    print("ERR live-hub", e)
    SOURCE_ERR += 1

# 1c) Cola API trực tiếp (api.cltvlv.com) — bổ sung khi M3U thiếu BLV m3u8
try:
    data = get_json("https://api.cltvlv.com/api/matches")
    blob = data.get("data") if isinstance(data, dict) else data
    items = []
    if isinstance(blob, dict):
        rows = []
        for k, v in blob.items():   # khoá dict chính là slug trận (…-luc-1500-ngay-21-12-2026-<matchId>) = đường dẫn /truc-tiep/<slug> trên Bugio
            if isinstance(v, dict):
                v = dict(v)
                v.setdefault("_slug", str(k))
                rows.append(v)
    elif isinstance(blob, list):
        rows = blob
    else:
        rows = []
    def cola_score(arr):
        if isinstance(arr, list) and arr:
            try:
                return int(arr[0])
            except Exception:
                return None
        if isinstance(arr, (int, float)):
            return int(arr)
        return None

    for row in rows:
        if not isinstance(row, dict):
            continue
        home = row.get("homeTeamName") or "?"
        away = row.get("awayTeamName") or "?"
        league = row.get("competitionName") or "Cola"
        slug = str(row.get("_slug") or row.get("slug") or "").strip().lower()
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{3,200}", slug):
            slug = ""
        logo = row.get("homeTeamLogo") or row.get("competitionLogo") or ""
        hs = cola_score(row.get("homeScore"))
        aws = cola_score(row.get("awayScore"))
        # matchStatus: 1 scheduled, 2 live, 3 finished (quan sát thực tế API)
        ms_code = row.get("matchStatus")
        if ms_code == 2:
            mstatus = "live"
        elif ms_code == 3:
            mstatus = "finished"
        else:
            mstatus = "scheduled"
        start_iso = None
        mt = row.get("matchTime")
        if isinstance(mt, (int, float)) and mt > 1e9:
            start_iso = datetime.fromtimestamp(int(mt), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        # nhãn giờ VN trong name để channelToMatch parse
        time_label = ""
        if start_iso:
            try:
                from datetime import timedelta
                vn = datetime.fromtimestamp(int(mt), tz=timezone.utc) + timedelta(hours=7)
                time_label = vn.strftime("%H:%M - %d/%m")
            except Exception:
                time_label = ""
        urls = []
        vu = row.get("videoUrl") or ""
        if isinstance(vu, str) and ".m3u8" in vu:
            urls.append(vu)
        for a in row.get("anchorAppointmentVoList") or []:
            if not isinstance(a, dict):
                continue
            for k in ("playStreamAddress2", "playStreamAddress", "streamUrl"):
                u = a.get(k) or ""
                if isinstance(u, str) and ".m3u8" in u:
                    urls.append(u)
                    break
        for u in urls:
            blv = ""
            for a in row.get("anchorAppointmentVoList") or []:
                if isinstance(a, dict) and (a.get("playStreamAddress2") == u or a.get("playStreamAddress") == u):
                    blv = a.get("nickName") or ""
                    break
            if time_label:
                name = f"{time_label} | {home} VS {away}"
            else:
                name = f"{home} VS {away}"
            if blv:
                name += f" | {blv}"
            items.append({
                "name": name,
                "group": league,
                "logo": logo if isinstance(logo, str) else "",
                "source": "cola",
                "url": u,
                "home_score": hs,
                "away_score": aws,
                "match_status": mstatus,
                "start_time": start_iso,
                **({"match_id": slug} if slug else {}),
            })
    add_items(items, "cola-api-cltvlv")
    print("OK cola-api-cltvlv", len(items))
    SOURCE_OK += 1
except Exception as e:
    print("ERR cola-api-cltvlv", e)
    SOURCE_ERR += 1

# 1d) Gắn tỷ số Cola API vào MỌI channel cùng cặp đội (kể cả URL khác / THTT)
try:
    data = get_json("https://api.cltvlv.com/api/matches")
    blob = data.get("data") if isinstance(data, dict) else data
    rows = list(blob.values()) if isinstance(blob, dict) else (blob if isinstance(blob, list) else [])

    def _sc(arr):
        if isinstance(arr, list) and arr:
            try:
                return int(arr[0])
            except Exception:
                return None
        return None

    score_map = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        home = row.get("homeTeamName") or ""
        away = row.get("awayTeamName") or ""
        hs, aws = _sc(row.get("homeScore")), _sc(row.get("awayScore"))
        if hs is None or aws is None:
            continue
        hn, an = norm_team_key(home), norm_team_key(away)
        if not hn or not an:
            continue
        pair = hn + "||" + an if hn < an else an + "||" + hn
        ms = row.get("matchStatus")
        mstatus = "live" if ms == 2 else ("finished" if ms == 3 else "scheduled")
        start_iso = None
        mt = row.get("matchTime")
        if isinstance(mt, (int, float)) and mt > 1e9:
            start_iso = datetime.fromtimestamp(int(mt), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        score_map[pair] = {
            "hs": hs, "as": aws, "status": mstatus,
            "start": start_iso, "homeN": hn, "awayN": an,
        }
    patched = 0
    for ch in all_ch:
        if ch.get("home_score") is not None and ch.get("away_score") is not None:
            continue
        name = ch.get("name") or ""
        # bỏ prefix giờ/emoji
        mid = re.sub(r"[⚽🟢🟡🔴]", " ", name)
        mid = re.sub(r"\d{1,2}:\d{2}", " ", mid)
        mid = re.sub(r"\d{1,2}/\d{1,2}", " ", mid)
        mid = re.sub(r"\[.*?\]", " ", mid)
        parts = [p.strip() for p in mid.split("|") if p.strip()]
        body = parts[1] if len(parts) >= 2 else (parts[0] if parts else mid)
        vs = re.split(r"\s+VS\s+|\s+vs\s+|\s+v\s+", body, maxsplit=1)
        if len(vs) < 2:
            continue
        home = re.sub(r"\([^)]*\)", " ", vs[0]).strip()
        away = re.sub(r"\([^)]*\)", " ", vs[1]).strip()
        home = re.sub(r"\s+", " ", home).strip()
        away = re.sub(r"\s+", " ", away).strip()
        if not home or not away:
            continue
        hit = None
        orient = 1
        # exact pair
        hn, an = norm_team_key(home), norm_team_key(away)
        pair = hn + "||" + an if hn < an else an + "||" + hn
        hit = score_map.get(pair)
        if hit:
            orient = 1 if hn == hit["homeN"] else -1
        else:
            # fuzzy: một ứng viên duy nhất tương thích tên
            cands = []
            for pkey, sc in score_map.items():
                ok1 = team_names_compatible(home, sc["homeN"]) and team_names_compatible(away, sc["awayN"])
                ok2 = team_names_compatible(home, sc["awayN"]) and team_names_compatible(away, sc["homeN"])
                if ok1:
                    cands.append((sc, 1))
                elif ok2:
                    cands.append((sc, -1))
            if len(cands) == 1:
                hit, orient = cands[0]
        if not hit:
            continue
        if orient == 1:
            ch["home_score"], ch["away_score"] = hit["hs"], hit["as"]
        else:
            ch["home_score"], ch["away_score"] = hit["as"], hit["hs"]
        if not ch.get("match_status"):
            ch["match_status"] = hit["status"]
        if not ch.get("start_time") and hit.get("start"):
            ch["start_time"] = hit["start"]
        patched += 1
    print("OK cola-score-patch", patched, "map", len(score_map))
    SOURCE_OK += 1
except Exception as e:
    print("ERR cola-score-patch", e)
    SOURCE_ERR += 1

# 2) API Hội Quán / Thiên Đình / Vòng Cấm
# v2.3.114: hoiquan / thiendinh / vongcam báo lỗi DNS ở mọi lần chạy (domain chết) → tạm bỏ; muốn thử lại thì thêm tuple vào đây
json_sources = []
for key, url, label in json_sources:
    try:
        data = get_json(url)
        items = parse_fixture_api(data, key, label)
        add_items(items, key)
    except Exception as e:
        print("ERR", key, e)

# 3) Gà Vàng + Cola API (dict theo slug trận)
def parse_gavang_style(data, source, label):
    out = []
    root = data.get("data") if isinstance(data, dict) else data
    # API trả dict {slug: match} — giữ key để không mất slug nếu field slug trống
    if isinstance(root, dict):
        pairs = list(root.items())
    elif isinstance(root, list):
        pairs = [(None, x) for x in root]
    else:
        pairs = []
    for key, item in pairs:
        if not isinstance(item, dict):
            continue
        # API Gà Vàng: homeTeam/awayTeam là object {name, logo}
        ht = item.get("homeTeam") if isinstance(item.get("homeTeam"), dict) else {}
        at = item.get("awayTeam") if isinstance(item.get("awayTeam"), dict) else {}
        home = (
            item.get("homeTeamName")
            or item.get("home_name")
            or ht.get("name")
            or ""
        )
        away = (
            item.get("awayTeamName")
            or item.get("away_name")
            or at.get("name")
            or ""
        )
        if not home or not away or home == "?" or away == "?":
            continue
        logo = (
            item.get("homeTeamLogo")
            or item.get("home_logo")
            or ht.get("logo")
            or ""
        )
        comp = item.get("competition")
        if isinstance(comp, dict):
            league = comp.get("name") or comp.get("title") or label
        else:
            league = item.get("leagueName") or item.get("tournamentName") or (comp if isinstance(comp, str) else label)
        # thời gian: ưu tiên matchNormalizedDate ("14:45 04/11")
        time_label = (
            item.get("matchNormalizedDate")
            or item.get("matchNormalizedTime")
            or ""
        )
        if not time_label:
            ts = item.get("matchTime") or item.get("startTime")
            if isinstance(ts, (int, float)) and ts > 1e9:
                try:
                    tsv = ts if ts < 1e12 else ts / 1000
                    time_label = (datetime.fromtimestamp(tsv, timezone.utc) + timedelta(hours=7)).strftime("%H:%M - %d/%m")
                except Exception:
                    pass
        # streams từ BLV
        blv = ""
        stream_url = None
        for a in item.get("anchorAppointmentVoList") or []:
            if not isinstance(a, dict):
                continue
            blv = blv or a.get("nickName") or a.get("name") or ""
            for u in a.get("streamUrls") or []:
                if isinstance(u, str) and u.startswith("http") and ".m3u8" in u:
                    stream_url = u
                    break
            if stream_url:
                break
            for s in a.get("servers") or []:
                if isinstance(s, dict):
                    u = s.get("url") or s.get("sourceUrl") or ""
                else:
                    u = str(s or "")
                if u.startswith("http") and ".m3u8" in u:
                    stream_url = u
                    break
            if stream_url:
                break
        if not stream_url:
            for k in ("streamUrl", "playUrl", "url", "m3u8", "defaultLink"):
                u = item.get(k)
                if isinstance(u, str) and u.startswith("http") and ".m3u8" in u:
                    stream_url = u
                    break
        if not stream_url:
            continue
        title = f"{home} VS {away}"
        name = title
        if time_label:
            # chuẩn hoá "14:45 04/11" → "14:45 - 04/11"
            tl = str(time_label).strip()
            if " - " not in tl and " " in tl:
                tl = tl.replace(" ", " - ", 1)
            name = f"{tl} | {title}"
        if blv:
            name = f"{name} | {blv}"
        if league and league != label:
            name = name.replace(title, f"{title} ({league})", 1)
        row = {
            "name": name,
            "group": league or label,
            "logo": logo if isinstance(logo, str) else "",
            "source": source,
            "url": stream_url,
        }
        # Trạng thái + giờ bắt đầu (client gavangLiveStreams cần để biết trận đang đá)
        ms_raw = str(item.get("matchStatus") or item.get("match_status") or "").strip().lower()
        if ms_raw in ("live", "playing", "inplay", "in_play"):
            row["match_status"] = "live"
            row["status"] = "live"
            row["live_flag"] = True
        elif ms_raw in ("finished", "ft", "ended", "done"):
            row["match_status"] = "finished"
            row["status"] = "finished"
        else:
            row["match_status"] = "scheduled"
            row["status"] = "scheduled"
        ts = item.get("matchTime") or item.get("startTime")
        if isinstance(ts, (int, float)) and ts > 1e9:
            try:
                tsv = ts if ts < 1e12 else ts / 1000
                row["start_time"] = datetime.fromtimestamp(tsv, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            except Exception:
                pass
        # slug trận → client dựng link trang trận (gavangtv338.cc/truc-tiep/<slug>).
        # Mã 15 ký tự (matchId / đuôi slug) dùng cho gavanglive match-streams + PhaLang.
        slug = str(item.get("slug") or key or "").strip().lower()
        mid15 = str(item.get("matchId") or item.get("match_id") or "").strip().lower()
        if not re.fullmatch(r"[a-z0-9]{15}", mid15):
            mm = re.search(r"(?:^|-)([a-z0-9]{15})$", slug)
            mid15 = mm.group(1) if mm else ""
        if source in ("gavang", "cola") and re.fullmatch(r"[a-z0-9][a-z0-9-]{3,200}", slug):
            row["match_id"] = slug          # deep link trang trận
            if mid15:
                row["match_code"] = mid15   # mã ngắn cho match-streams (client ưu tiên)
        elif source in ("gavang", "cola") and mid15:
            row["match_id"] = mid15
            row["match_code"] = mid15
        out.append(row)
    return out

# Ưu tiên adviceme (đúng cặp đội). gvapi.cc đôi khi sai tên (vd Bình Phước thay Đồng Nai).
gavang_primary = [
    ("gavang", "https://gavangtv-api.adviceme.io/api/v1/matches?webType=gavang", "Gà Vàng"),
    ("cola", "https://gavangtv-api.adviceme.io/api/v1/matches?webType=cola", "Cola"),
]
gavang_counts = {}
for key, url, label in gavang_primary:
    try:
        data = get_json(url)
        items = parse_gavang_style(data, key, label)
        add_items(items, key + "-api")
        gavang_counts[key] = len(items)
        print("OK", key, len(items))
    except Exception as e:
        print("ERR", key, url[:40], e)
        gavang_counts[key] = 0
# Fallback gvapi chỉ khi primary Gà Vàng về 0 trận
if gavang_counts.get("gavang", 0) == 0:
    try:
        data = get_json("https://api.gvapi.cc/api/matches")
        items = parse_gavang_style(data, "gavang", "Gà Vàng")
        add_items(items, "gavang-api-fallback")
        print("OK gavang-fallback", len(items))
        SOURCE_OK += 1
    except Exception as e:
        print("ERR gavang-fallback", e)
        SOURCE_ERR += 1


# --- SOOP Billiards (lịch + điểm, không m3u8) — logic thuần nằm ở soop_billiards.py ---
def fetch_soop_billiards():
    global SOURCE_ERR
    out = []
    try:
        data = get_json("https://billiards.sooplive.com/api/games")
    except Exception as e:
        print("ERR soop-bida games", e)
        SOURCE_ERR += 1
        return out
    games = data.get("list") or []
    print("soop-bida game statuses", dict(Counter(str(g.get("game_status")) for g in games)))
    now_utc = datetime.now(timezone.utc)
    for g in choose_games(games):
        gno = g.get("game_no")
        try:
            md = get_json(f"https://billiards.sooplive.com/api/game/{gno}/matches")
        except Exception as e:
            print("ERR soop-bida matches", gno, e)
            SOURCE_ERR += 1
            continue
        matches = md.get("match_list") or []
        tz_hours, how = infer_tz_hours(matches, now_utc, os.environ.get("SOOP_TZ_HOURS"))
        items, st = build_items(g, matches, now_utc, tz_hours)
        sample = next((m for m in matches if map_match_status(m.get("match_status")) == "live"), None)
        print("soop-bida game", gno, "tz", tz_hours, how, "raw", len(matches), st,
              "sample_live", (sample or {}).get("match_datetime"),
              "now_utc", now_utc.strftime("%Y-%m-%d %H:%M"), schedule_bounds(matches))
        out.extend(items)
    return out

try:
    bida_items = fetch_soop_billiards()
    # không qua add_items (cần url không phải m3u8)
    for ch in bida_items:
        all_ch.append(ch)
    print("OK soop-bida", len(bida_items))
    SOURCE_OK += 1
except Exception as e:
    print("ERR soop-bida", e)
    SOURCE_ERR += 1



# --- Choáng TV (bida VN): lịch + tỷ số + BLV; HLS từ getDetail cho trận đang diễn ra (xem choang_tv.py) ---
def fetch_choang():
    global SOURCE_OK, SOURCE_ERR
    try:
        now = datetime.now(timezone.utc)
        rows, ok_days = [], 0
        for day in choang_tv.day_keys(now):
            try:
                rows.extend(choang_tv.extract_rows(get_json(f"{choang_tv.API}/getList?date={day}")))
                ok_days += 1
            except Exception as e:
                print("WARN choang getList", day, e)
        if not ok_days:
            raise RuntimeError("getList lỗi cả hai ngày")
        details = {}
        for rid in choang_tv.live_ids(rows, now):
            try:
                url = choang_tv.extract_live_url(get_json(f"{choang_tv.API}/getDetail?matchId={rid}"))
                if url:
                    details[rid] = url
            except Exception as e:
                print("WARN choang getDetail", rid, e)
        items, st = choang_tv.build_items(rows, details, now)
        if not rows:
            print("WARN choang: getList không có trận nào (đổi cấu trúc API?)")
        elif rows:
            r0 = rows[0]
            print("choang mẫu trường:", sorted(r0.keys())[:30], "| time=", r0.get("time"), "| live=", r0.get("live"), "| end=", r0.get("end"))
        add_items(items, "choang")
        print("OK choang", st)
        SOURCE_OK += 1
    except Exception as e:
        print("ERR choang", e)
        SOURCE_ERR += 1


fetch_choang()


# --- Vua Sân Cỏ (vscvn.com): lịch + tỷ số + BLV + HLS bóng đá (xem vsc_tv.py) ---
def fetch_vsc():
    global SOURCE_OK, SOURCE_ERR
    try:
        now = datetime.now(timezone.utc)
        # vscvn.com đứng sau Cloudflare: UA chứa "Bot" dễ bị 403 từ IP GitHub Actions (Xoiche từng như vậy, xem fetch_matches.py)
        # → dùng UA trình duyệt + Referer/Origin. Nếu vẫn lỗi, dòng "ERR vsc"/"WARN vsc page" trong log nêu mã HTTP.
        hdrs = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
            "Referer": vsc_tv.SITE + "/",
            "Origin": vsc_tv.SITE,
        }
        pages, total = [], 0
        # Thử query đầy đủ (LIVE + UPCOMING theo khung giờ); nếu trang đầu trả trận mà không dựng được đội nào
        # (relation rỗng) thì thử query chỉ trận đang đá — query này đã được xác nhận có đủ relation.teams.
        tried = [(False, st) for st in vsc_tv.RETURN_STYLES] + [(True, "repeat"), (True, "comma")]
        for live_only, style in tried:
            pages, total = [], 0
            for page in range(1, vsc_tv.MAX_PAGES + 1):
                try:
                    raw_vsc = get_json(vsc_tv.build_query(now, page, live_only, style), headers=hdrs)
                    if page == 1:
                        print("vsc diag" + (" (live_only)" if live_only else "") + f" [{style}]:", vsc_tv.diagnose(raw_vsc))
                    pg = vsc_tv.extract(raw_vsc)
                except Exception as e:
                    print("WARN vsc page", page, e)
                    if page == 1 and live_only:
                        raise
                    break
                pages.append(pg)
                total = pg[3] or total
                if not pg[0] or sum(len(p[0]) for p in pages) >= total:
                    break
            if pages and vsc_tv.has_teams(pages[0]):
                print("NOTE vsc: query dùng được:", "live_only" if live_only else "đầy đủ", style)
                break
            print("WARN vsc: query", "live_only" if live_only else "đầy đủ", style, "không có tên đội trong relation")
        matches, teams, comps = vsc_tv.merge_relations(pages)
        if not vsc_tv.has_teams((matches, teams, comps, total)):
            # Log 18/12/2026: từ IP GitHub API chỉ trả {"id"} + relation rỗng. Trang chủ lại nhúng sẵn đúng phản hồi đầy đủ
            # (thuộc tính data-gwd-state: trận đang đá + relation.teams/competitions) → đọc từ đó.
            try:
                page_html = get_bytes(vsc_tv.SITE + "/", headers={**hdrs, "Accept": "text/html,application/xhtml+xml,*/*"}).decode("utf-8", "replace")
                emb = vsc_tv.extract_embedded(page_html)
                print("vsc embed:", vsc_tv.diagnose(emb) if emb else "không thấy data-gwd-state trong trang chủ")
                if emb:
                    pg = vsc_tv.extract(emb)
                    if vsc_tv.has_teams(pg):
                        matches, teams, comps = vsc_tv.merge_relations([pg])
                        total = pg[3] or total
            except Exception as e:
                print("WARN vsc embed", e)
        try:
            live_pg = vsc_tv.extract(get_json(vsc_tv.LIVE_API, headers=hdrs))
            matches, teams, comps = vsc_tv.merge_live(live_pg, matches, teams, comps)
            print("vsc livestream:", len(live_pg[0]), "trận đang đá")
        except Exception as e:
            print("WARN vsc livestream", e)
        if not matches:
            print("WARN vsc: không có trận nào (đổi cấu trúc API / bị chặn?)")
        items, st = vsc_tv.build_items(matches, teams, comps, now)
        add_items(items, "vuasan")
        print("OK vsc", st, "total", total)
        SOURCE_OK += 1
    except Exception as e:
        print("ERR vsc", e)
        SOURCE_ERR += 1


fetch_vsc()


# --- Ném Biên: lịch công khai cms-schedule.json (event_link; stream khi API live có URL) ---
def fetch_nembien():
    global SOURCE_OK, SOURCE_ERR
    sport_map = {
        "football": "football", "soccer": "football", "bongda": "football",
        "volleyball": "volleyball", "bongchuyen": "volleyball",
        "basketball": "basketball", "bongro": "basketball",
        "bia": "snooker", "billiard": "snooker", "billiards": "snooker", "pool": "snooker",
        "esport": "esports", "esports": "esports", "game": "esports",
        "tennis": "tennis",
    }
    try:
        data = get_json("https://nembientv.com/cms-schedule.json")
        rows = data.get("response") if isinstance(data, dict) else None
        if not isinstance(rows, list):
            rows = []
        # Chẩn đoán (chỉ tên trường / đếm, không in nội dung): vì sao trận LIVE không có cờ hay link
        try:
            _keys = sorted({k for r in rows if isinstance(r, dict) for k in r})
            _flags = {}
            for k in _keys:
                if re.search(r"live|status|state|stream|source", k, re.I):
                    vals = {}
                    for r in rows:
                        if isinstance(r, dict):
                            v = r.get(k)
                            tag = v if isinstance(v, (bool, int, str)) and len(str(v)) <= 24 else type(v).__name__
                            vals[str(tag)] = vals.get(str(tag), 0) + 1
                    _flags[k] = dict(sorted(vals.items(), key=lambda kv: -kv[1])[:6])
            _sp = {}
            for r in rows:
                if isinstance(r, dict):
                    _sp[str(r.get("sport"))] = _sp.get(str(r.get("sport")), 0) + 1
            print("nembien diag: rows", len(rows), "sport", _sp, "keys", _keys[:30], "flags", _flags)
        except Exception as de:
            print("WARN nembien diag", de)
        items = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            home = str(row.get("home") or "").strip() or "?"
            away = str(row.get("away") or "").strip() or "?"
            league = str(row.get("league") or "").strip() or "Ném Biên"
            raw_sport = str(row.get("sport") or "").strip().lower()
            sport_slug = sport_map.get(raw_sport) or (
                "football" if not raw_sport else "other"
            )
            if raw_sport and raw_sport not in sport_map and sport_slug == "other":
                # giữ token gốc nếu đã là slug hợp lệ
                if re.fullmatch(r"[a-z0-9_-]{2,24}", raw_sport):
                    sport_slug = raw_sport
            ts = row.get("timestamp")
            start_iso = None
            time_label = ""
            if isinstance(ts, (int, float)) and ts > 1e9:
                try:
                    dt = datetime.fromtimestamp(int(ts), tz=timezone.utc)
                    start_iso = dt.strftime("%Y-%m-%dT%H:%M:%SZ")
                    vn = dt + timedelta(hours=7)
                    time_label = vn.strftime("%H:%M - %d/%m")
                except Exception:
                    pass
            blv_parts = []
            for c in row.get("commentators") or []:
                if isinstance(c, dict) and c.get("name"):
                    blv_parts.append(str(c["name"]).strip())
                elif isinstance(c, str) and c.strip():
                    blv_parts.append(c.strip())
            blv = ", ".join(blv_parts[:3])
            st_info = nembien_row_state(
                row,
                int(ts) if isinstance(ts, (int, float)) and ts > 1e9 else None,
                int(datetime.now(timezone.utc).timestamp()),
            )
            mstatus = st_info["status"]
            if time_label:
                name = f"{time_label} | {home} VS {away}"
            else:
                name = f"{home} VS {away}"
            mid = str(row.get("matchId") or "").strip()
            # Trang trận thật: nembientv.com/truc-tiep/<matchId> (URL riêng từng trận, add_items loại trùng theo URL)
            if mid:
                page = "https://nembientv.com/truc-tiep/" + re.sub(r"[^A-Za-z0-9_-]", "", mid)
            else:
                page = "https://nembientv.com/#" + re.sub(r"[^a-z0-9]+", "-", f"{start_iso or ''}-{home}-{away}".lower()).strip("-")
            items.append({
                "name": name,
                "url": page,
                "logo": row.get("homeLogo") or row.get("awayLogo") or "",
                "source": "nembien",
                "group": league,
                "league": league,
                "home": home,
                "away": away,
                "home_logo": row.get("homeLogo") or "",
                "away_logo": row.get("awayLogo") or "",
                "start_time": start_iso,
                "time_label": time_label,
                "status": mstatus,
                "match_status": mstatus,
                "blv": blv,
                "sport_slug": sport_slug,
                "match_id": mid,
                **({"live_flag": True} if st_info["live_flag"] else {}),
                **({"embed_url": safe_embed_url(row.get("embed_url")),
                    "embed_urls": nembien_embed_urls(row)}
                   if st_info["status"] == "live" and safe_embed_url(row.get("embed_url")) else {}),
                **({"home_score": st_info["home_score"], "away_score": st_info["away_score"]}
                   if st_info["home_score"] is not None else {}),
            })
        # Luồng live: (1) API cms-match-live (mọi chuỗi .m3u8 trong bản ghi của trận), (2) đọc trang trận nếu vẫn thiếu
        def _set_live(it, u):
            it["url"] = u
            it["match_status"] = "live"
            it["status"] = "live"

        def _resolve(blob):
            """URL .m3u8 có sẵn; nếu không, dựng từ mã live_<16hex> duy nhất và chỉ nhận khi playlist hợp lệ (#EXTM3U)."""
            urls = find_hls_urls(blob)
            if urls:
                return urls[0]
            ids = find_stream_ids(blob)
            if len(ids) != 1:           # 0 → không có; >1 → không biết mã nào của trận này
                return ""
            u = saigon_hls_url(ids[0])
            try:
                if u and get_text(u).lstrip().startswith("#EXTM3U"):
                    return u
            except Exception as e:
                print("WARN nembien-hls", ids[0], e)
            return ""

        try:
            live = get_json("https://nembientv.com/api/cms-match-live")
            live_map = live.get("response") if isinstance(live, dict) else {}
            print("nembien live-api:", type(live_map).__name__, len(live_map) if hasattr(live_map, "__len__") else "-",
                  "ids khớp lịch:", len({str(i.get("match_id")) for i in items} & {str(k) for k in (live_map if isinstance(live_map, dict) else [x.get("matchId") for x in live_map if isinstance(x, dict)])}),
                  "keys0:", sorted(next(iter(live_map.values()), {}))[:14] if isinstance(live_map, dict) and live_map and isinstance(next(iter(live_map.values())), dict) else "-")
            if isinstance(live_map, list):
                live_map = {str(x.get("matchId")): x for x in live_map if isinstance(x, dict) and x.get("matchId")}
            if isinstance(live_map, dict) and live_map:
                for it in items:
                    mid = it.get("match_id")
                    info = live_map.get(mid) if mid else None
                    u = _resolve(info) if info is not None else ""
                    if u:
                        _set_live(it, u)
        except Exception as le:
            print("WARN nembien-live", le)
        page_calls = 0
        for it in items:
            if it.get("status") != "live" or (it.get("url") or "").endswith(".m3u8") or ".m3u8" in (it.get("url") or ""):
                continue
            if not it.get("match_id") or page_calls >= 15:
                continue
            page_calls += 1
            try:
                u = _resolve(get_text(it["url"]))
                if u:
                    _set_live(it, u)
            except Exception as pe:
                print("WARN nembien-page", it.get("match_id"), pe)
        print("nembien live:", sum(1 for it in items if it.get("status") == "live"),
              "có HLS:", sum(1 for it in items if ".m3u8" in (it.get("url") or "")), "đọc trang:", page_calls)
        add_items(items, "nembien")
        print("OK nembien", len(items))
        SOURCE_OK += 1
    except Exception as e:
        print("ERR nembien", e)
        SOURCE_ERR += 1


fetch_nembien()


# --- Bia Ôm: event_link từ trang lịch (không hứa HLS — CDN hay 404) ---
def fetch_biaom_events():
    global SOURCE_OK, SOURCE_ERR
    try:
        # Thử lần lượt từng tên miền; lấy tên miền đầu tiên có trận. Log từng tên miền để biết cái nào sống.
        base, links = "", []
        for dom in BIAOM_DOMAINS:
            found, alive = [], False
            for path in ("/", "/live"):          # trang chủ và trang /live (lịch "Trực tiếp độc quyền")
                try:
                    html = get_text(f"https://{dom}{path}")
                except Exception as e:
                    print("WARN biaom", dom + path, e)
                    continue
                alive = True
                for m in re.findall(
                    r"(?:https?://(?:www\.)?biaomtv\.[a-z]+)?/live/([a-z0-9\-]+)", html, flags=re.I
                ):
                    m = m.lower()
                    if "-vs-" in m and m not in found:   # bỏ đường dẫn tài nguyên không phải trận
                        found.append(m)
            print("biaom", dom, "->", len(found), "trận" if alive else "(không truy cập được)")
            if found:
                base, links = f"https://{dom}", found
                break
        if not base:
            raise RuntimeError("không tên miền Bia Ôm nào trả về trận")
        items = []
        for slug in links[:80]:
            url = base + "/live/" + slug
            # slug: team-vs-team-HH-MM-ngay-DD-MM-YYYY-id
            home, away, time_label, start_iso = "?", "?", "", None
            if "-vs-" in slug:
                left, _, right = slug.partition("-vs-")
                home = left.replace("-", " ").strip().title() or "?"
                # cắt right tới mốc giờ nếu có
                m = re.search(
                    r"^(.*?)(?:-(\d{1,2})-(\d{2})-ngay-(\d{1,2})-(\d{1,2})-(\d{4}))?(?:-[a-z0-9]+)?$",
                    right,
                    re.I,
                )
                if m:
                    away = (m.group(1) or "").replace("-", " ").strip().title() or "?"
                    if m.group(2) and m.group(4):
                        hh, mm = int(m.group(2)), int(m.group(3))
                        day, month, year = int(m.group(4)), int(m.group(5)), int(m.group(6))
                        time_label = f"{hh:02d}:{mm:02d} - {day:02d}/{month:02d}"
                        try:
                            local = datetime(year, month, day, hh, mm, tzinfo=timezone.utc) - timedelta(hours=7)
                            start_iso = local.strftime("%Y-%m-%dT%H:%M:%SZ")
                        except Exception:
                            pass
                else:
                    away = right.replace("-", " ").strip().title() or "?"
            name = f"{time_label} | {home} VS {away}" if time_label else f"{home} VS {away}"
            items.append({
                "name": name,
                "url": url,
                "logo": "",
                "source": "biaom",
                "group": "Bia Ôm",
                "league": "",  # "Bia Ôm" là tên nguồn, không phải giải (từng bị nhận nhầm thành bida)
                "home": home,
                "away": away,
                "start_time": start_iso,
                "time_label": time_label,
                "status": "scheduled",
                "match_status": "scheduled",
                "sport_slug": "football",
            })
        add_items(items, "biaom-events")
        print("OK biaom-events", len(items))
        SOURCE_OK += 1
    except Exception as e:
        print("ERR biaom-events", e)
        SOURCE_ERR += 1


fetch_biaom_events()


# --- Sút Bóng (sutbong.live): lịch + trạng thái + tỷ số từ HTML trang chủ; không có m3u8 → chỉ event_link ---
def fetch_sutbong_events():
    global SOURCE_OK, SOURCE_ERR
    try:
        now = datetime.now(timezone.utc)
        items = []
        for dom in sutbong_tv.SUTBONG_DOMAINS:       # tên miền sống đầu tiên có trận
            try:
                html = get_text(f"https://{dom}/")
            except Exception as e:
                print("WARN sutbong", dom, e)
                continue
            found = sutbong_tv.parse_home(html, now, base=f"https://{dom}")
            print("sutbong", dom, "->", len(found), "trận")
            if found:
                items = found
                break
        if not items:
            raise RuntimeError("không tên miền Sút Bóng nào trả về trận")
        # Luồng: danh sách phòng đang phát của nhà cung cấp (CORS *, link ký auth_key ~1 giờ); lỗi → vẫn giữ lịch
        try:
            rooms = sutbong_tv.parse_living_room(get_json(
                "https://biz.vnres.co/api/live/livingRoom",
                headers={"Referer": "https://sutbong.live/", "Origin": "https://sutbong.live"}))
            live_streams, ambiguous = sutbong_tv.build_streams(items, rooms)
            add_items(live_streams, "sutbong-streams")
            print("OK sutbong-streams", len(live_streams), "| phòng:", len(rooms), "| BLV trùng nhiều trận live (bỏ):", ambiguous)
        except Exception as e:
            if "403" in str(e):
                print("NOTE sutbong-streams: API chặn IP máy chủ (403) → trình duyệt tự lấy luồng (client)")
            else:
                print("WARN sutbong-streams", e)
        for it in items:            # trận LIVE giữ danh sách BLV để client ghép luồng; trận khác bỏ cho nhẹ
            if it.get("status") != "live":
                it.pop("blvs", None)
        add_items(items, "sutbong-events")
        print("OK sutbong-events", len(items), "(live:", sum(1 for i in items if i["status"] == "live"), ")")
        SOURCE_OK += 1
    except Exception as e:
        print("ERR sutbong-events", e)
        SOURCE_ERR += 1


fetch_sutbong_events()


# --- Sao Kê (saoketv.cc): lịch + trạng thái + tỷ số + BLV từ API trang đó gọi; chỉ event_link ---
def fetch_saoke_events():
    global SOURCE_OK, SOURCE_ERR
    for url in saoke_tv.API_URLS:
        try:
            items = saoke_tv.parse_matches(get_json(url))
        except Exception as e:
            print("WARN saoke", url[:40], e)
            continue
        if items:
            add_items(items, "saoke-events")
            print("OK saoke-events", len(items), "(live:", sum(1 for i in items if i["status"] == "live"), ")")
            SOURCE_OK += 1
            return
    print("ERR saoke-events: không API nào trả trận")
    SOURCE_ERR += 1


fetch_saoke_events()


# --- Hội Quán (hoiquantv.tv): JSON cùng origin (lịch + trạng thái + tỷ số + luồng BLV, link m3u8 giải mã từ /api/proxy) ---
def fetch_hoiquan():
    try:
        hdrs = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:162.0) Gecko/20100101 Firefox/162.0",
            "Referer": "https://hoiquantv.tv/",
        }
        data = get_json("https://hoiquantv.tv" + hoiquan_tv.API_QUERY + str(int(time.time() * 1000)), headers=hdrs)
        events, streams_ = hoiquan_tv.parse_matches(data)
        add_items(events, "hoiquan-events")
        add_items(streams_, "hoiquan-streams")
        print("OK hoiquan", len(events), "trận |", len(streams_), "luồng | live:", sum(1 for e in events if e["status"] == "live"))
    except Exception as e:     # Cloudflare có thể chặn IP máy chủ (403/503/trang kiểm tra) → nguồn tuỳ chọn, không tính lỗi
        print("NOTE hoiquan:", e)


fetch_hoiquan()


# --- Khô Gà (khoga.live): cùng nền tảng với Xoiche; trình duyệt github.io bị CORS chặn nên đọc ở pipeline ---
def fetch_khoga():
    hdrs = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:162.0) Gecko/20100101 Firefox/162.0",
        "Referer": "https://khoga.live/",
        "Origin": "https://khoga.live",
    }
    base = "https://khoga.live"
    results, pages = [], 0
    try:
        url = base + khoga_tv.API_QUERY
        seen = set()
        while url and pages < khoga_tv.MAX_PAGES:
            data = get_json(url, headers=hdrs)
            pages += 1
            fresh = [m for m in (data.get("results") or []) if isinstance(m, dict) and m.get("id") not in seen]
            seen.update(m.get("id") for m in fresh)
            results.extend(fresh)
            nxt = str(data.get("next") or "")
            url = (nxt if nxt.startswith("http") else base + nxt) if nxt and fresh else ""
            if url and not host_allowed(url):
                url = ""
            if url:
                time.sleep(0.2)
        events, streams_ = khoga_tv.parse_results(results, base=base)
        add_items(events, "khoga-events")
        add_items(streams_, "khoga-streams")
        print("OK khoga", len(results), "trận API /", pages, "trang ->", len(events), "trận |", len(streams_), "luồng | live:",
              sum(1 for e in events if e["status"] == "live"))
    except Exception as e:     # WAF/Cloudflare có thể chặn IP máy chủ → nguồn tuỳ chọn, không tính lỗi
        print("NOTE khoga:", e)


fetch_khoga()


# --- Thỏ Vàng TV (sv1.thexxyz.uk): lịch + BLV; luồng qua watching-live khi đang đá ---
THOVANG_MAX_WATCH = 30        # tối đa số lần gọi watching-live mỗi lần chạy
THOVANG_WATCH_BUDGET_S = 60   # và tổng thời gian cho các lần gọi đó


def fetch_thovang():
    try:
        hdrs = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": thovang_tv.BASE + "/",
            "Origin": thovang_tv.BASE,
            "Product": "Admin",
        }
        data = post_json(thovang_tv.BASE + thovang_tv.API_LIST, thovang_tv.list_body(page=1, page_size=50), headers=hdrs)
        t0 = time.monotonic()
        calls = [0]

        def _fetch_stream(idol_id):
            if calls[0] >= THOVANG_MAX_WATCH or time.monotonic() - t0 > THOVANG_WATCH_BUDGET_S:
                return ""
            calls[0] += 1
            try:
                resp = post_json(thovang_tv.BASE + thovang_tv.API_WATCH, thovang_tv.watch_body(idol_id), headers=hdrs, timeout=12)
                return thovang_tv.extract_stream_from_watch(resp)
            except Exception:
                return ""

        events, streams_ = thovang_tv.parse_list(data, fetch_stream=_fetch_stream)
        add_items(events, "thovang-events")
        add_items(streams_, "thovang-streams")
        print(
            "OK thovang",
            len(data.get("dataList") or []),
            "API ->",
            len(events),
            "trận |",
            len(streams_),
            "luồng (watching-live:",
            calls[0],
            "lần) | live:",
            sum(1 for e in events if e.get("status") == "live"),
        )
    except Exception as e:     # nguồn tuỳ chọn: lỗi/WAF chỉ ghi NOTE
        print("NOTE thovang:", e)


fetch_thovang()




# SH-16/SH-17/SH-26: validate_stream_url from sportsh_lib

# SH-22: tách stream vs event_link (không trộn upcoming page vào channels)
streams = []
event_links = []
for ch in all_ch:
    u = ch.get("url") or ""
    item = dict(ch)
    if validate_stream_url(u):
        item["type"] = "stream"
        streams.append(item)
    elif (item.get("source") == "soop_bida") or (
        u.startswith("https://") and "billiards.sooplive.com" in u
    ):
        item["type"] = "event_link"
        event_links.append(item)
    elif item.get("source") == "choang" and u.startswith("https://choangtv25.com/"):
        item["type"] = "event_link"
        event_links.append(item)
    elif item.get("source") == "vuasan" and u.startswith("https://vscvn.com/"):
        item["type"] = "event_link"
        event_links.append(item)
    elif item.get("source") in ("sutbong", "hoiquan", "khoga", "thovang", "saoke") and host_allowed(u):
        item["type"] = "event_link"
        event_links.append(item)
    elif item.get("source") in ("nembien", "biaom") or (
        u.startswith("https://") and ("nembientv.com" in u or is_biaom_url(u))
    ):
        item["type"] = "event_link"
        event_links.append(item)
    elif u.startswith("https://") and "/upcoming/" in u:
        item["type"] = "event_link"
        event_links.append(item)
    else:
        print("drop url", u[:80])

# SH-15/SH-23: Quality Gate — so sánh cùng loại (streams vs streams)
MIN_STREAMS = 5
MIN_RETENTION_RATIO = 0.50
prev_stream_count = 0
prev_event_count = 0
try:
    with open("channels.json", "r", encoding="utf-8") as f:
        prev = json.load(f)
    if isinstance(prev.get("streams"), list):
        prev_stream_count = len(prev["streams"])
    else:
        # Migration: snapshot cũ — chỉ đếm URL .m3u8
        old = prev.get("channels") or []
        prev_stream_count = sum(
            1 for c in old
            if str((c or {}).get("url") or "").lower().split("?")[0].endswith(".m3u8")
        )
    if isinstance(prev.get("event_links"), list):
        prev_event_count = len(prev["event_links"])
except Exception:
    prev_stream_count = 0
    prev_event_count = 0

gate = quality_gate(len(streams), prev_stream_count, MIN_STREAMS, MIN_RETENTION_RATIO)
status = gate["status"]
reason = gate["reason"]

print(
    "gate", status, reason,
    "streams", len(streams), "prev_streams", prev_stream_count,
    "events", len(event_links), "prev_events", prev_event_count,
)

summary_path = os.environ.get("GITHUB_STEP_SUMMARY") or "/dev/null"
with open(summary_path, "a", encoding="utf-8") as sm:
    sm.write(
        "### Channels quality gate\n"
        f"- status: `{status}`\n"
        f"- reason: `{reason}`\n"
        f"- current_stream_count: {len(streams)}\n"
        f"- previous_stream_count: {prev_stream_count}\n"
        f"- current_event_count: {len(event_links)}\n"
        f"- previous_event_count: {prev_event_count}\n"
        f"- previous_snapshot_preserved: {status != 'updated'}\n"
    )

prev_updated = None
try:
    with open("channels.json", "r", encoding="utf-8") as f:
        prev_updated = (json.load(f) or {}).get("updated_at")
except Exception:
    prev_updated = None

# Đếm nguồn: SOURCE_OK / SOURCE_ERR (cập nhật ở các khối fetch)
src_ok = globals().get("SOURCE_OK", 0)
src_err = globals().get("SOURCE_ERR", 0)
src_total = src_ok + src_err
hf = should_hard_fail_stale(
    publish=(status == "updated"),
    updated_at=prev_updated if status != "updated" else None,
    max_age_hours=MAX_SNAPSHOT_AGE_HOURS,
    source_errors=src_err,
    source_total=src_total,
)
_per_src = Counter((it.get("source"), it.get("type")) for it in streams + event_links
                   if it.get("source") in ("vuasan", "nembien", "biaom", "choang", "sutbong", "saoke", "hoiquan", "khoga"))
_vsc_api = sum(1 for it in streams + event_links if it.get("source") == "vuasan" and it.get("sport_basis") == "source")
print("per-source (source,type)->n:", dict(_per_src), "| vuasan từ API:", _vsc_api)
with open(summary_path, "a", encoding="utf-8") as sm:
    sm.write(
        f"- vuasan_from_api: {_vsc_api}  (0 = nhánh API vscvn.com không đưa được thẻ nào; chỉ còn thẻ từ playlist M3U)\n"
        f"- per_source: `{dict(_per_src)}`\n"
    )
print("sources ok", src_ok, "err", src_err, "stale_check", hf)
with open(summary_path, "a", encoding="utf-8") as sm:
    sm.write(
        f"- source_ok: {src_ok}\n"
        f"- source_err: {src_err}\n"
        f"- stale_check: `{hf.get('reason')}`\n"
    )

if status != "updated":
    if hf.get("hard_fail"):
        print("ERR hard-fail:", hf.get("reason"))
        SOURCE_ERR += 1
        raise SystemExit(1)
    raise SystemExit(0)

def _enrich_structured(items):
    """Ghi home/away/start_time ISO UTC/league/blv — client không cần regex tên."""
    now = datetime.now(timezone.utc)
    for item in items:
        if item.get("home") and item.get("away"):
            continue
        parsed = parse_m3u_entry_name(item.get("name") or "")
        if parsed.get("home"):
            item["home"] = parsed["home"]
        if parsed.get("away"):
            item["away"] = parsed["away"]
        if parsed.get("league") and not item.get("league"):
            item["league"] = parsed["league"]
        if parsed.get("blv") and not item.get("blv"):
            item["blv"] = parsed["blv"]
        if parsed.get("time_label") and not item.get("time_label"):
            item["time_label"] = parsed["time_label"]
        if not item.get("start_time") and parsed.get("time_label"):
            tl = parsed["time_label"]
            tm = re.search(r"(\d{1,2}):(\d{2})", tl)
            dm = re.search(r"(\d{1,2})/(\d{1,2})", tl)
            if tm:
                hh, mm = int(tm.group(1)), int(tm.group(2))
                if dm:
                    day, month = int(dm.group(1)), int(dm.group(2))
                    year = now.year
                else:
                    vn = now + timedelta(hours=7)
                    day, month, year = vn.day, vn.month, vn.year
                try:
                    local = datetime(year, month, day, hh, mm, tzinfo=timezone.utc) - timedelta(hours=7)
                    if abs((local - now).total_seconds()) > 180 * 86400:
                        local = local.replace(year=year - 1) if local > now else local.replace(year=year + 1)
                    item["start_time"] = local.strftime("%Y-%m-%dT%H:%M:%SZ")
                except Exception:
                    pass
        if not item.get("status") and item.get("match_status"):
            item["status"] = item["match_status"]
    return items

_enrich_structured(streams)
_enrich_structured(event_links)
print("vsc trùng playlist tổng hợp (bỏ):", len(drop_shadowed_vsc(streams)))
print("cola bổ sung trường từ bản song sinh:", fill_cola_twins(streams))
# Giờ Vàng live.json: trạng thái + tỷ số thật (playlist m3u không có). Lỗi → bỏ qua, vẫn còn cờ " LIVE" ở tên BLV.
try:
    from giovang_live import GV_LIVE_URL, apply_live as _gv_apply, parse_live as _gv_parse
    _gv_fx = _gv_parse(get_json(GV_LIVE_URL))
    print("giovang_live:", len(_gv_fx), _gv_apply(streams, _gv_fx))
except Exception as e:
    print("WARN giovang_live", e)
print("live_flags:", apply_live_flags(streams + event_links))
print("session_streams:", normalize_sessions(streams + event_links))
print("names fixed:", fix_mistranslated_names(streams + event_links))
# Gán môn (sport_slug/sport_basis) chung cho stream + event_link để mượn môn giữa các nguồn
_league_stats = fill_leagues(streams + event_links)
print("league_fill:", _league_stats)
_sport_stats = assign_sports(streams + event_links)
print("sport_slug:", _sport_stats)
print("score_propagation:", propagate_scores(streams + event_links))
print("placeholder logos cleared:", clean_logos(streams + event_links))

out = {
    "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    "schema": "sportsh.channels.v2",
    "count": len(streams),
    "channels": streams,
    "streams": streams,
    "event_links": event_links,
}
with open("channels.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
print("saved", len(streams), "streams,", len(event_links), "event_links")

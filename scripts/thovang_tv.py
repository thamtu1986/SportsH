"""
Thỏ Vàng TV collector — lịch + BLV từ sv1.thexxyz.uk (Next.js / bapi).

API:
  POST /bapi/v1/player/sport-list   — danh sách trận + idols (BLV)
  GET  /bapi/v1/player/live-availability?id=<idolId>
  POST /bapi/v1/player/watching-live-by-id  — lấy luồng khi đang phát

keyCert = MD5("gUKxyZ43dZ3t9jmJFM" + time) với time = YYYY-MM-DDTHH:mm:ss (local client, không TZ).
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from urllib.parse import quote

# Domain phát chính (landing thovangtvus.net chỉ là blog)
BASE = "https://sv1.thexxyz.uk"
API_LIST = "/bapi/v1/player/sport-list"
API_WATCH = "/bapi/v1/player/watching-live-by-id"
API_AVAIL = "/bapi/v1/player/live-availability"

_KEY_SECRET = "gUKxyZ43dZ3t9jmJFM"

# status trận (quan sát API): 0 = chưa/đã lên lịch; >0 có thể đang đá / đặc biệt
# idol.status: 1 = có lịch BLV
_LIVE_MATCH = {1, 2, 3}  # phòng khi API dùng 1/2/3 cho live
_FINISHED = {4, 5, 8}

MAHEAD = timedelta(hours=36)
MPAST_SCHEDULED = timedelta(hours=3)
MPAST_FINISHED = timedelta(hours=6)

_SPORT = {
    1: "football",
    3: "football",
    11: "volleyball",
    13: "basketball",
    9: "billiards",
    15: "badminton",
    10: "rugby",
    12: "handball",
}

def key_pair(now: Optional[datetime] = None) -> dict:
    """time + keyCert như client (moment format YYYY-MM-DDTHH:mm:ss, không offset)."""
    n = now or datetime.now(timezone.utc)
    # Client dùng giờ máy local; API chấp nhận chuỗi UTC-like. Dùng UTC để ổn định trên CI.
    t = n.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    return {
        "time": t,
        "keyCert": hashlib.md5((_KEY_SECRET + t).encode("utf-8")).hexdigest(),
    }


def list_body(
    page: int = 1,
    page_size: int = 50,
    *,
    now: Optional[datetime] = None,
    status: Optional[list] = None,
) -> dict:
    kp = key_pair(now)
    return {
        "userName": "",
        "keyword": "",
        "pageSize": page_size,
        "page": page,
        "fromDate": None,
        "toDate": None,
        "status": status if status is not None else [],
        "includeIdol": True,
        "isHighlight": None,
        "time": kp["time"],
        "keyCert": kp["keyCert"],
        "device": "web",
    }


def watch_body(idol_id: str | int, *, now: Optional[datetime] = None) -> dict:
    kp = key_pair(now)
    return {
        "userName": "",
        "uuid": str(idol_id),
        "time": kp["time"],
        "keyCert": kp["keyCert"],
        "device": "web",
    }


def _slugify(s: str) -> str:
    """Bỏ dấu, giữ nguyên chữ hoa/thường, ký tự lạ → '-' (đúng dạng trang gốc: Truc-tiep-Bong-chuyen-GS-Caltex-Heungkuk)."""
    s = (s or "").replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-")
    return s[:90].strip("-") or "Truc-tiep"


def _match_path(title: str, idol_id: str | int) -> str:
    """/live/<Tiêu-đề-không-dấu>-<idolId>. Ví dụ quan sát được (29/12/2026):
    https://sv1.thexxyz.uk/live/Truc-tiep-Bong-chuyen-GS-Caltex-Heungkuk-348714 (tiêu đề 'Trực tiếp Bóng chuyền: GS Caltex - Heungkuk')."""
    return f"/live/{_slugify(title)}-{idol_id}"


def _start(begin: Any) -> tuple[Optional[datetime], str, str]:
    """→ (utc datetime|None, ISO Z, time_label VN)."""
    if not begin:
        return None, "", ""
    s = str(begin).strip()
    try:
        # "2026-12-29T17:00:00" (không TZ) — coi là giờ VN (+7) như site
        if re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", s) and not s.endswith(("Z", "+00:00")) and "+" not in s[10:]:
            local = datetime.fromisoformat(s).replace(tzinfo=timezone(timedelta(hours=7)))
        else:
            local = datetime.fromisoformat(s.replace("Z", "+00:00"))
            if local.tzinfo is None:
                local = local.replace(tzinfo=timezone(timedelta(hours=7)))
        utc = local.astimezone(timezone.utc)
        vn = utc.astimezone(timezone(timedelta(hours=7)))
        return utc, utc.strftime("%Y-%m-%dT%H:%M:%SZ"), vn.strftime("%H:%M - %d/%m")
    except Exception:
        return None, "", ""


def _pick_stream(obj: Any) -> str:
    """Tìm URL m3u8 trong payload watching-live."""
    if not obj:
        return ""
    found: list[str] = []

    def walk(x: Any, depth: int = 0) -> None:
        if depth > 8 or x is None:
            return
        if isinstance(x, str):
            if x.startswith("http") and (".m3u8" in x or "m3u8" in x):
                found.append(x)
            return
        if isinstance(x, dict):
            for k in (
                "sourceUrl", "stream_url", "streamUrl", "playStreamAddress2",
                "playStreamAddress", "url", "link", "hls", "m3u8",
                "linkHls", "primary_stream_url", "playUrl",
            ):
                v = x.get(k)
                if isinstance(v, str) and v.startswith("http") and "m3u8" in v:
                    found.append(v)
            for v in x.values():
                walk(v, depth + 1)
        elif isinstance(x, list):
            for v in x:
                walk(v, depth + 1)

    walk(obj)
    for u in found:
        if "/promo/" not in u.lower():
            return u
    return found[0] if found else ""


def parse_list(
    data: dict,
    *,
    base: str = BASE,
    now: Optional[datetime] = None,
    fetch_stream=None,
) -> tuple[list[dict], list[dict]]:
    """
    data: JSON sport-list.
    fetch_stream: optional callable(idol_id) -> stream url str (để test / gọi watching-live).
    → (events, streams)
    """
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    events: list[dict] = []
    streams: list[dict] = []
    rows = data.get("dataList") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return events, streams

    for m in rows:
        if not isinstance(m, dict):
            continue
        home = str(m.get("mhn") or "").strip()
        away = str(m.get("man") or "").strip()
        if not home or not away:
            # title fallback "Trực tiếp …: A - B"
            title0 = str(m.get("title") or "")
            parts = re.split(r"\s+[-–]\s+", title0.split(":")[-1].strip()) if title0 else []
            if len(parts) >= 2:
                home, away = parts[0].strip(), parts[1].strip()
        if not home or not away:
            continue

        st = m.get("status")
        try:
            st_i = int(st) if st is not None else 0
        except (TypeError, ValueError):
            st_i = 0

        utc, start_iso, time_label = _start(m.get("beginTime"))
        if st_i in _FINISHED:
            status = "finished"
            if utc is None or now - utc > MPAST_FINISHED:
                continue
        elif st_i in _LIVE_MATCH:
            status = "live"
        else:
            status = "scheduled"
            if utc is not None:
                if not (now - MPAST_SCHEDULED <= utc <= now + MAHEAD):
                    continue
            # Nếu đã quá giờ bắt đầu > 5 phút mà status vẫn 0 → coi là live (snapshot trễ)
            if utc is not None and (now - utc).total_seconds() > 300 and (now - utc) < timedelta(hours=3):
                status = "live"

        league = str(m.get("league") or "").strip() or "Thỏ Vàng"
        sport_type = m.get("sportType")
        try:
            sport_slug = _SPORT.get(int(sport_type), "")
        except (TypeError, ValueError):
            sport_slug = ""

        idols = m.get("idols") if isinstance(m.get("idols"), list) else []
        # Mỗi idol = một BLV / một trang xem
        targets = idols if idols else [None]
        for idol in targets:
            idol = idol if isinstance(idol, dict) else {}
            idol_id = idol.get("id") or m.get("id")
            if idol_id is None:
                continue
            blv = str(idol.get("fullName") or "").strip()
            title = str(idol.get("title") or m.get("title") or f"{home} VS {away}").strip()
            path = _match_path(title, idol_id)
            page_url = base.rstrip("/") + path

            row = {
                "name": f"{time_label} | {home} VS {away}" if time_label else f"{home} VS {away}",
                "url": page_url,
                "logo": m.get("mhnLogoUrl") if isinstance(m.get("mhnLogoUrl"), str) else "",
                "source": "thovang",
                "group": league,
                "league": league,
                "home": home,
                "away": away,
                "home_logo": m.get("mhnLogoUrl") if isinstance(m.get("mhnLogoUrl"), str) else "",
                "away_logo": m.get("manLogoUrl") if isinstance(m.get("manLogoUrl"), str) else "",
                "start_time": start_iso,
                "time_label": time_label,
                "status": status,
                "match_status": status,
                "match_id": str(idol_id),
            }
            if sport_slug:
                row["sport_slug"] = sport_slug
                row["sport_basis"] = "source"
            if status == "live":
                row["live_flag"] = True
            if blv:
                row["blv"] = blv
                row["name"] = row["name"] + f" | {blv}"
            events.append(row)

            # Luồng: chỉ khi live + có fetch_stream
            if status == "live" and callable(fetch_stream):
                try:
                    su = fetch_stream(idol_id)
                except Exception:
                    su = ""
                if isinstance(su, str) and su.startswith("http") and "m3u8" in su and "/promo/" not in su.lower():
                    srow = dict(row)
                    srow["url"] = su
                    srow["blv"] = blv or srow.get("blv") or "Thỏ Vàng"
                    srow["name"] = (f"{time_label} | {home} VS {away}" if time_label else f"{home} VS {away}")
                    if srow["blv"]:
                        srow["name"] += f" | {srow['blv']}"
                    streams.append(srow)

    return events, streams


def extract_stream_from_watch(resp: Any) -> str:
    """Lấy m3u8 từ JSON watching-live-by-id."""
    if not isinstance(resp, dict):
        return ""
    if resp.get("code") not in (None, 0, 1, 200, "0", "1"):
        # code -1 = lỗi / chưa phát
        if resp.get("data") is None and resp.get("contentData") is None:
            return ""
    return _pick_stream(resp.get("data") or resp.get("contentData") or resp)

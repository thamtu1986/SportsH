"""Choáng TV (bida VN): lịch + tỷ số + BLV; link HLS lấy từ getDetail cho trận đang diễn ra.

Module chỉ chứa logic thuần (không gọi mạng) để test được; phần gọi API nằm ở fetch_channels.py.
Phản hồi API được đọc "khoan dung": chấp nhận danh sách ở top-level hoặc lồng trong data/list/records/…;
mục thiếu trường thì bỏ qua, không làm hỏng cả nguồn.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

try:
    from sportsh_lib import validate_stream_url
except ImportError:  # chạy dưới dạng package
    from .sportsh_lib import validate_stream_url  # type: ignore

API = "https://api.choangtv25.com/matchSchedule"
SITE = "https://choangtv25.com"
VN = timezone(timedelta(hours=7))

MAX_LIVE = 60
MAX_SCHEDULED = 60
MAX_FINISHED = 20
MAX_DETAIL_CALLS = 20      # chỉ getDetail cho trận đang diễn ra, tối đa chừng này mỗi lần chạy
FINISHED_WITHIN_H = 6      # trận xong trong vòng 6 giờ
SCHEDULED_AHEAD_H = 30
STALE_LIVE_H = 10          # cờ live nhưng đã bắt đầu quá 10 giờ mà chưa "end" → coi là cũ
LIVE_GRACE_MIN = 20        # cờ live nhưng giờ bắt đầu còn xa hơn 20 phút nữa → chưa tới giờ

_TIME_RX = re.compile(
    r"^\s*(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?\s*(Z|[+-]\d{2}(?::?\d{2})?)?\s*$"
)


def parse_time(s: Any) -> Optional[datetime]:
    """'2026-12-16 11:30:00+07' → datetime UTC. Thiếu múi giờ thì coi là giờ VN (+07)."""
    m = _TIME_RX.match(str(s or ""))
    if not m:
        return None
    y, mo, d, h, mi, sec, tz = m.groups()
    if tz is None:
        off = timedelta(hours=7)
    elif tz == "Z":
        off = timedelta(0)
    else:
        sign = -1 if tz[0] == "-" else 1
        digits = tz[1:].replace(":", "")
        hh = int(digits[:2])
        mm = int(digits[2:4]) if len(digits) >= 4 else 0
        off = sign * timedelta(hours=hh, minutes=mm)
    try:
        local = datetime(int(y), int(mo), int(d), int(h), int(mi), int(sec or 0), tzinfo=timezone(off))
    except ValueError:
        return None
    return local.astimezone(timezone.utc)


YESTERDAY_UNTIL_HOUR = 8   # trước 08:00 giờ VN còn hỏi thêm danh sách hôm qua (trận khai cuộc tối qua có thể vẫn đang đấu)


def day_keys(now_utc: datetime) -> list[str]:
    """Hôm nay và ngày mai theo giờ VN (định dạng YYYY-MM-DD thật; API từ chối chuỗi chữ).

    Rạng sáng (< 08:00 VN) thêm hôm qua ở đầu: trận bắt đầu tối qua mà còn đang diễn ra nằm trong danh sách của ngày hôm qua.
    """
    vn = now_utc.astimezone(VN)
    days = [vn, vn + timedelta(days=1)]
    if vn.hour < YESTERDAY_UNTIL_HOUR:
        days.insert(0, vn - timedelta(days=1))
    return [d.strftime("%Y-%m-%d") for d in days]


def _is_row(x: Any) -> bool:
    return isinstance(x, dict) and x.get("id") is not None and (x.get("name1") or x.get("name2"))


def extract_rows(payload: Any, _depth: int = 0) -> list[dict]:
    """Tìm danh sách trận trong phản hồi getList (độ sâu tối đa 4)."""
    if _depth > 4:
        return []
    if isinstance(payload, list):
        rows = [x for x in payload if _is_row(x)]
        if rows:
            return rows
        out: list[dict] = []
        for x in payload:
            out.extend(extract_rows(x, _depth + 1))
        return out
    if isinstance(payload, dict):
        if _is_row(payload):
            return [payload]
        for key in ("data", "list", "records", "items", "result", "rows", "matches"):
            if key in payload:
                rows = extract_rows(payload[key], _depth + 1)
                if rows:
                    return rows
        out = []
        for v in payload.values():
            if isinstance(v, (list, dict)):
                out.extend(extract_rows(v, _depth + 1))
        return out
    return []


def extract_live_url(payload: Any, _depth: int = 0) -> str:
    """Lấy liveUrl (.m3u8 hợp lệ) trong phản hồi getDetail; rỗng nếu không có/không hợp lệ."""
    if _depth > 4:
        return ""
    if isinstance(payload, dict):
        u = payload.get("liveUrl")
        if isinstance(u, str) and validate_stream_url(u.strip()):
            return u.strip()
        for v in payload.values():
            if isinstance(v, (dict, list)):
                r = extract_live_url(v, _depth + 1)
                if r:
                    return r
    elif isinstance(payload, list):
        for v in payload:
            r = extract_live_url(v, _depth + 1)
            if r:
                return r
    return ""


_LIVE_WORDS = {"live", "living", "ongoing", "playing", "inplay", "in_play", "started", "đang diễn ra", "dang dien ra", "1"}
_END_WORDS = {"end", "ended", "finish", "finished", "ft", "closed", "đã kết thúc", "da ket thuc"}


def _truthy(v: Any) -> bool:
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "y")
    return bool(v)


def _flag_live(row: dict) -> bool:
    """Cờ LIVE của nguồn: chấp nhận live/ongoing như cũ, thêm isLive/is_live/playing và status/state dạng chữ."""
    if any(_truthy(row.get(k)) for k in ("live", "ongoing", "isLive", "is_live", "playing", "inplay")):
        return True
    for k in ("status", "state", "matchStatus", "liveStatus"):
        v = row.get(k)
        if isinstance(v, str) and v.strip().lower() in _LIVE_WORDS:
            return True
    return False


def _flag_end(row: dict) -> bool:
    if any(_truthy(row.get(k)) for k in ("end", "ended", "isEnd", "is_end", "finished")):
        return True
    for k in ("status", "state", "matchStatus", "liveStatus"):
        v = row.get(k)
        if isinstance(v, str) and v.strip().lower() in _END_WORDS:
            return True
    return False


def map_status(row: dict, start: Optional[datetime], now_utc: datetime) -> str:
    """live / scheduled / finished từ cờ của nguồn, có kiểm chứng bằng giờ bắt đầu."""
    if _flag_end(row):
        return "finished"
    flagged_live = _flag_live(row)
    if start is None:
        return "live" if flagged_live else "scheduled"
    delta_min = (start - now_utc).total_seconds() / 60
    if flagged_live:
        if delta_min > LIVE_GRACE_MIN:
            return "scheduled"          # cờ live nhưng chưa tới giờ (có thể là "đã mở phòng")
        if delta_min < -STALE_LIVE_H * 60:
            return "finished"           # cờ kẹt
        return "live"
    return "scheduled"


def live_ids(rows: list[dict], now_utc: datetime) -> list[str]:
    """Id các trận đang diễn ra cần gọi getDetail (giới hạn MAX_DETAIL_CALLS)."""
    out: list[str] = []
    for r in rows:
        start = parse_time(r.get("time"))
        if map_status(r, start, now_utc) == "live":
            out.append(str(r.get("id")))
    return list(dict.fromkeys(out))[:MAX_DETAIL_CALLS]


def _logo(row: dict, i: int) -> str:
    for k in (f"logo{i}", f"logoUrl{i}", f"avatar{i}", f"icon{i}", f"img{i}"):
        v = row.get(k)
        if isinstance(v, str) and v.startswith("https://"):
            return v
    return ""


def _num(v: Any) -> Optional[int]:
    try:
        if v is None or v == "":
            return None
        return int(float(v))
    except (TypeError, ValueError):
        return None


def build_items(rows: list[dict], details: dict[str, str], now_utc: datetime) -> tuple[list[dict], dict]:
    live: list[dict] = []
    sched: list[dict] = []
    fin: list[dict] = []
    seen_ids: set[str] = set()
    dropped = {"scheduled_out_of_window": 0, "finished_out_of_window": 0}
    for r in rows:
        rid = str(r.get("id") or "").strip()
        if not rid or rid in seen_ids:
            continue
        seen_ids.add(rid)
        home = str(r.get("name1") or "").strip() or "?"
        away = str(r.get("name2") or "").strip() or "?"
        start = parse_time(r.get("time"))
        status = map_status(r, start, now_utc)
        delta_h = (start - now_utc).total_seconds() / 3600 if start else None
        if status == "scheduled":
            if delta_h is None or not (-1 <= delta_h <= SCHEDULED_AHEAD_H):
                dropped["scheduled_out_of_window"] += 1
                continue
            bucket = sched
        elif status == "finished":
            if delta_h is None or not (-FINISHED_WITHIN_H <= delta_h <= 1):
                dropped["finished_out_of_window"] += 1
                continue
            bucket = fin
        else:
            bucket = live
        league = str(r.get("league") or "").strip() or "Choáng TV"
        label = (start.astimezone(VN)).strftime("%H:%M - %d/%m") if start else ""
        page = f"{SITE}/match/{rid}"
        hls = details.get(rid) or ""
        has_score = status != "scheduled"
        bucket.append({
            "name": f"{label} | {home} VS {away}" if label else f"{home} VS {away}",
            "url": hls or page,
            "group": league,
            "league": league,
            "home": home,
            "away": away,
            "logo": _logo(r, 1),
            "home_logo": _logo(r, 1),
            "away_logo": _logo(r, 2),
            "source": "choang",
            "home_score": _num(r.get("score1")) if has_score else None,
            "away_score": _num(r.get("score2")) if has_score else None,
            "match_status": status,
            "status": status,
            # Tin trạng thái của nguồn: không để client suy "đang live"/"hết giờ" từ giờ bắt đầu (trận bida kéo dài hơn khung 150 phút)
            **({"live_flag": True} if status == "live" else {"live_flag": False} if status == "scheduled" else {}),
            "start_time": start.strftime("%Y-%m-%dT%H:%M:%SZ") if start else None,
            "time_label": label,
            "blv": str(r.get("caster") or "").strip(),
            "sport_slug": "snooker",
            "sport_basis": "source",
            "match_id": rid,
        })
    key = lambda it: it["start_time"] or "9999"  # noqa: E731
    sched.sort(key=key)
    fin.sort(key=key, reverse=True)
    items = live[:MAX_LIVE] + sched[:MAX_SCHEDULED] + fin[:MAX_FINISHED]
    stats = {"rows": len(rows), "live": len(live), "scheduled": len(sched), "finished": len(fin),
             "kept": len(items), "dropped": dropped, "with_hls": sum(1 for it in items if it["url"].endswith(".m3u8"))}
    return items, stats

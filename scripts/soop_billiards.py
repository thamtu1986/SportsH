"""SOOP Billiards (billiards.sooplive.com) → event_link. Hàm thuần, test offline được.

Lỗi cũ: (1) cắt cứng 40 trận theo thứ tự thời gian tăng dần nên trận ĐANG ĐẤU (muộn hơn) bị rớt;
(2) coi `match_datetime` (naive, múi giờ của SOOP) là UTC nên start_time lệch nhiều giờ;
(3) chỉ nhận vài giá trị status. Giờ: live luôn được giữ, múi giờ suy luận từ các trận đang PLAYING
(hoặc đặt tay bằng env SOOP_TZ_HOURS), status map theo từ khoá.
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

LIVE_GAME_STATUS = {"PLAYING", "LIVE", "ONGOING", "IN_PROGRESS", "RUNNING", "INPLAY"}
ENDED_GAME_STATUS = {"FINISHED", "ENDED", "END", "CLOSED", "COMPLETE", "COMPLETED", "DONE"}

TZ_CANDIDATES = (0, 1, 2, 3, 7, 8, 9)
DEFAULT_TZ_HOURS = 9  # SOOP là nền tảng Hàn Quốc (KST) — chỉ dùng khi không suy luận được
VN_OFFSET = timedelta(hours=7)

MAX_LIVE = 200
MAX_SCHEDULED = 25
MAX_FINISHED = 25
SCHEDULED_AHEAD_H = 36
SCHEDULED_PAST_H = 2
FINISHED_WITHIN_H = 12


def map_match_status(raw: Any) -> str:
    """Trả "live" | "finished" | "scheduled". Kiểm tra finished trước để "PLAYED" không bị tính là live."""
    st = str(raw or "").strip().upper().replace(" ", "_")
    if not st:
        return "scheduled"
    if any(k in st for k in ("FINISH", "END", "DONE", "COMPLETE", "RESULT", "PLAYED", "FINAL")):
        return "finished"
    if any(k in st for k in ("PLAY", "LIVE", "PROGRESS", "ONGOING", "RUNNING", "STARTED")):
        return "live"
    return "scheduled"


def parse_dt(s: Any) -> Optional[datetime]:
    """"YYYY-MM-DD HH:MM:SS" (naive, giờ địa phương của SOOP) → datetime naive."""
    try:
        return datetime.strptime(str(s)[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S")
    except Exception:
        return None


def choose_games(games: list[dict], max_games: int = 3) -> list[dict]:
    """Giải đang diễn ra trước; nếu không có thì các giải chưa kết thúc; cuối cùng 2 giải mới nhất (game_no lớn)."""
    def status(g):
        return str(g.get("game_status") or "").strip().upper()

    def gno(g):
        try:
            return int(g.get("game_no"))
        except (TypeError, ValueError):
            return -1

    valid = [g for g in games if g.get("game_no")]
    live = sorted((g for g in valid if status(g) in LIVE_GAME_STATUS), key=gno, reverse=True)
    if live:
        return live[:max_games]
    open_ = sorted((g for g in valid if status(g) not in ENDED_GAME_STATUS), key=gno, reverse=True)
    if open_:
        return open_[:max_games]
    return sorted(valid, key=gno, reverse=True)[:2]


def schedule_bounds(matches: list[dict]) -> dict:
    """Giá trị thô (chưa đổi múi giờ) để chẩn đoán: trận xong muộn nhất / trận chưa đấu sớm nhất."""
    fin = [d for m in matches if map_match_status(m.get("match_status")) == "finished"
           for d in [parse_dt(m.get("match_datetime"))] if d]
    sch = [d for m in matches if map_match_status(m.get("match_status")) == "scheduled"
           for d in [parse_dt(m.get("match_datetime"))] if d]
    fmt = lambda d: d.strftime("%Y-%m-%d %H:%M") if d else None  # noqa: E731
    return {"latest_finished_raw": fmt(max(fin) if fin else None),
            "earliest_scheduled_raw": fmt(min(sch) if sch else None)}


def infer_tz_hours(matches: list[dict], now_utc: datetime, override: Optional[str] = None) -> tuple[int, str]:
    """Múi giờ của match_datetime (số giờ so với UTC) + cách xác định.

    Ràng buộc với mỗi ứng viên h (giờ UTC = raw - h): trận đang đấu bắt đầu trong ≤10 giờ qua; trận đã xong
    không được ở tương lai; trận READY không được cũ hơn 6 giờ. Có trận live → ưu tiên DEFAULT_TZ_HOURS nếu khả thi, không thì h khả thi gần DEFAULT_TZ_HOURS nhất;
    chỉ có lịch → lấy h khả thi gần DEFAULT_TZ_HOURS nhất; không có ứng viên → DEFAULT.
    """
    if override not in (None, ""):
        try:
            return int(float(override)), "env"
        except ValueError:
            pass
    now = now_utc.replace(tzinfo=None)

    def dts(kind):
        return [d for m in matches if map_match_status(m.get("match_status")) == kind
                for d in [parse_dt(m.get("match_datetime"))] if d]

    live, fin, sch = dts("live"), dts("finished"), dts("scheduled")

    def feasible(h: int) -> bool:
        off = timedelta(hours=h)
        if any(not (now - timedelta(hours=10) <= d - off <= now + timedelta(minutes=20)) for d in live):
            return False
        if fin and max(fin) - off > now + timedelta(minutes=30):
            return False
        if sch and min(sch) - off < now - timedelta(hours=6):
            return False
        return True

    cands = [h for h in TZ_CANDIDATES if feasible(h)]
    if cands and live:
        # SOOP là nền tảng Hàn Quốc (KST): nếu DEFAULT_TZ_HOURS còn hợp lý thì giữ nó. Chọn "h nhỏ nhất khả thi" làm
        # múi giờ nhảy 9 → 8 ngay khi trận live vừa qua giờ bắt đầu (mọi start_time bị lệch +1 giờ, vd. "từ 18:00"
        # thay vì 17:00). Chỉ khi 9 vô lý (ví dụ SOOP đổi múi giờ) mới lấy ứng viên khả thi gần 9 nhất.
        if DEFAULT_TZ_HOURS in cands:
            return DEFAULT_TZ_HOURS, "inferred"
        return min(cands, key=lambda h: (abs(h - DEFAULT_TZ_HOURS), h)), "inferred"   # gần KST nhất
    if cands and (fin or sch):
        return min(cands, key=lambda h: (abs(h - DEFAULT_TZ_HOURS), h)), "inferred_schedule"
    return DEFAULT_TZ_HOURS, "default"


# SOOP gắn ảnh mặc định ".../players/fs.png" cho cơ thủ chưa có ảnh: coi như không có ảnh (UI dùng icon bi-a chung).
_DEFAULT_PHOTO_RX = re.compile(r"/players/fs\.png(?:\?.*)?$", re.I)


def player_photo(p: dict) -> str:
    u = str(p.get("photo") or "").strip()
    return "" if not u or _DEFAULT_PHOTO_RX.search(u) else u


def build_items(game: dict, matches: list[dict], now_utc: datetime, tz_hours: int) -> tuple[list[dict], dict]:
    title = game.get("title_en") or game.get("title_ko") or f"Billiards {game.get('game_no')}"
    gno = game.get("game_no")
    now = now_utc.astimezone(timezone.utc)
    live, sched, fin = [], [], []
    seen_status: Counter = Counter()

    for m in matches:
        players = m.get("player_list") or []
        if len(players) < 2:
            continue
        status = map_match_status(m.get("match_status"))
        seen_status[f"{m.get('match_status')}->{status}"] += 1
        dt = parse_dt(m.get("match_datetime"))
        start = (dt - timedelta(hours=tz_hours)).replace(tzinfo=timezone.utc) if dt else None
        delta_h = (start - now).total_seconds() / 3600 if start else None

        if status == "live":
            bucket = live
        elif status == "scheduled":
            if delta_h is not None and not (-SCHEDULED_PAST_H <= delta_h <= SCHEDULED_AHEAD_H):
                continue
            bucket = sched
        else:
            if delta_h is not None and not (-FINISHED_WITHIN_H <= delta_h <= 1):
                continue
            bucket = fin

        p1, p2 = players[0], players[1]
        home = p1.get("name_en") or p1.get("nick") or p1.get("name_ko") or "?"
        away = p2.get("name_en") or p2.get("nick") or p2.get("name_ko") or "?"
        label = (start + VN_OFFSET).strftime("%H:%M - %d/%m") if start else ""
        bucket.append({
            "name": f"{label} | {home} VS {away} ({title})" if label else f"{home} VS {away} ({title})",
            "group": title,
            "league": title,
            "home": home,
            "away": away,
            "logo": player_photo(p1) or game.get("logo_url") or "",   # giữ cho tương thích
            "home_logo": player_photo(p1),
            "away_logo": player_photo(p2),
            "source": "soop_bida",
            "type": "event_link",
            "url": f"https://billiards.sooplive.com/schedule/{gno}",
            "home_score": p1.get("total_score"),
            "away_score": p2.get("total_score"),
            "match_status": status,
            "status": status,
            "start_time": start.strftime("%Y-%m-%dT%H:%M:%SZ") if start else None,
            "time_label": label,
            "sport_slug": "snooker",
            "sport_basis": "source",
            "match_id": str(m.get("match_no") or m.get("match_id") or ""),
        })

    key = lambda it: it["start_time"] or "9999"  # noqa: E731
    sched.sort(key=key)
    fin.sort(key=key, reverse=True)
    items = live[:MAX_LIVE] + sched[:MAX_SCHEDULED] + fin[:MAX_FINISHED]
    stats = {"live": len(live), "scheduled": len(sched), "finished": len(fin),
             "kept": len(items), "statuses": dict(seen_status)}
    return items, stats

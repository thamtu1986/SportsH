"""Khô Gà TV (khoga.live / khoga.tv): cùng nền tảng với Xoiche — GET /api/matches/?ordering=smart&page_size=100.

Mỗi phần tử `results`: id, slug, status, start_time (ISO +07), home_score/away_score, match_time, home_team/away_team {name, logo},
tournament {name}, sport {slug}, commentators [{name, stream_url, flv_stream_url}], commentator_streams, primary_stream_url, backup_stream_url.
Trình duyệt trên github.io bị CORS chặn nên chỉ pipeline đọc được; trả (event_rows, stream_rows) như hoiquan_tv.
"""
import re
from datetime import datetime, timedelta, timezone

KHOGA_DOMAINS = ("khoga.live", "khoga.tv")
API_QUERY = "/api/matches/?ordering=smart&page_size=100"
MAX_PAGES = 10
MAHEAD = timedelta(hours=36)         # trận sắp diễn ra: tối đa 36 giờ tới (client cũng ẩn trận xa hơn)
MPAST_SCHEDULED = timedelta(hours=3)  # chưa chuyển trạng thái dù đã quá giờ đá
MPAST_FINISHED = timedelta(hours=6)

_STREAM_OK_RX = re.compile(r"^https://[a-z0-9.-]+/[^\s?#]+\.m3u8(?:\?[^\s#]*)?$", re.I)
_SLUG_RX = re.compile(r"^[a-z0-9][a-z0-9-]{3,200}$")
_SPORT_RX = re.compile(r"^[a-z][a-z-]{1,24}$")
_LIVE = {"live", "inplay", "in_play", "1h", "2h", "ht", "half_time", "halftime"}
_FINISHED = {"finished", "ft", "after_pen", "after_et"}
_SKIP = {"postponed", "cancelled", "canceled", "abandoned"}


def _hls(u) -> str:
    s = str(u or "").strip()
    return s if _STREAM_OK_RX.match(s) else ""


def _start(v):
    """ISO có múi giờ (mặc định +07 nếu thiếu) → (datetime UTC, 'YYYY-MM-DDTHH:MM:SSZ', 'HH:MM - DD/MM' giờ VN)."""
    try:
        dt = datetime.fromisoformat(str(v).strip().replace("Z", "+00:00"))
    except ValueError:
        return None, None, ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone(timedelta(hours=7)))
    utc = dt.astimezone(timezone.utc)
    return utc, utc.strftime("%Y-%m-%dT%H:%M:%SZ"), (utc + timedelta(hours=7)).strftime("%H:%M - %d/%m")


def _streams_of(m: dict):
    """[(tên BLV, link m3u8)] — cùng thứ tự ưu tiên với client (commentators, commentator_streams, chính, dự phòng)."""
    out = []
    for c in m.get("commentators") or []:
        if isinstance(c, dict):
            out.append((str(c.get("name") or "BLV").strip(), _hls(c.get("stream_url")) or _hls(c.get("flv_stream_url"))))
    for c in m.get("commentator_streams") or []:
        if isinstance(c, dict):
            com = c.get("commentator") if isinstance(c.get("commentator"), dict) else {}
            name = str(com.get("name") or c.get("fan_tag") or "BLV").strip()
            out.append((name, _hls(c.get("stream_url")) or _hls(com.get("stream_url"))))
    out.append(("Chính", _hls(m.get("primary_stream_url"))))
    out.append(("Dự phòng", _hls(m.get("backup_stream_url"))))
    return [(n, u) for n, u in out if u]


def parse_results(results, now=None, base: str = "https://khoga.live") -> tuple[list, list]:
    """Giữ: trận đang đá; sắp diễn ra trong 36 giờ tới; vừa kết thúc trong 6 giờ qua. Bỏ hoãn/huỷ."""
    now = now or datetime.now(timezone.utc)
    events, streams = [], []
    for m in results if isinstance(results, list) else []:
        if not isinstance(m, dict) or m.get("is_active") is False:
            continue
        ht, at = m.get("home_team"), m.get("away_team")
        home = str(ht.get("name") or "").strip() if isinstance(ht, dict) else ""
        away = str(at.get("name") or "").strip() if isinstance(at, dict) else ""
        st = str(m.get("status") or "").strip().lower()
        if not home or not away or st in _SKIP:
            continue
        utc, start_iso, time_label = _start(m.get("start_time"))
        if st in _LIVE:
            status = "live"
        elif st in _FINISHED:
            status = "finished"
            if utc is None or now - utc > MPAST_FINISHED:
                continue
        else:
            status = "scheduled"
            if utc is None or not (now - MPAST_SCHEDULED <= utc <= now + MAHEAD):
                continue
        tour = m.get("tournament") if isinstance(m.get("tournament"), dict) else {}
        league = str(tour.get("name") or "").strip() or "Khô Gà"
        slug = str(m.get("slug") or "").strip().lower()
        mid = str(m.get("id") or len(events) + 1)
        title = f"{home} VS {away}"
        row = {
            "name": f"{time_label} | {title}" if time_label else title,
            "url": f"{base}/truc-tiep/{slug}" if _SLUG_RX.match(slug) else f"{base}/#{mid}",
            "logo": ht.get("logo") if isinstance(ht.get("logo"), str) else "",
            "source": "khoga",
            "group": league,
            "league": league,
            "home": home,
            "away": away,
            "home_logo": ht.get("logo") if isinstance(ht.get("logo"), str) else "",
            "away_logo": at.get("logo") if isinstance(at.get("logo"), str) else "",
            "start_time": start_iso,
            "time_label": time_label,
            "status": status,
            "match_status": status,
            "match_id": slug if _SLUG_RX.match(slug) else mid,
        }
        sport = m.get("sport") if isinstance(m.get("sport"), dict) else {}
        sp = str(sport.get("slug") or "").strip().lower()
        if _SPORT_RX.match(sp):
            row["sport_slug"] = sp
        if status == "live":
            row["live_flag"] = True
        if status in ("live", "finished"):
            hs, as_ = m.get("home_score"), m.get("away_score")
            if all(isinstance(v, int) and not isinstance(v, bool) for v in (hs, as_)):
                row["home_score"], row["away_score"] = hs, as_
        events.append(row)
        if status != "finished":
            seen = set()
            for name, url in _streams_of(m):
                if url in seen:
                    continue
                seen.add(url)
                srow = dict(row)
                srow["url"] = url
                srow["blv"] = name
                srow["name"] = row["name"] + (f" | {name}" if name else "")
                streams.append(srow)
    return events, streams

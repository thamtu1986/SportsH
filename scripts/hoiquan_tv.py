"""Hội Quán TV (hoiquantv.tv): lịch + trạng thái + tỷ số + luồng BLV từ cổng JSON của chính site.

GET https://hoiquantv.tv/?streamgate_gateway=1&sg_api=/api/live → {"live_count", "matches": [{id, status, is_live, start_time (ISO +07),
home_team/away_team {name, logo, score}, tournament {name, icon}, streams: [{commentator_name, stream_url}]}]}.
stream_url có dạng "/api/proxy?url=<m3u8 thật, đã mã hoá>" (proxy cùng origin, trình duyệt github.io không gọi được) → giải mã lấy
link m3u8 thật (host CDN riêng, token ký sẵn).
"""
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

HOIQUAN_DOMAINS = ("hoiquantv.tv",)
API_QUERY = "/?streamgate_gateway=1&sg_api=/api/live?t="
MAX_ITEMS = 120

_STREAM_OK_RX = re.compile(r"^https://[a-z0-9.-]+/[^\s?#]+\.m3u8(?:\?[^\s#]*)?$", re.I)
_LIVE = {"live", "playing", "inplay", "in_play", "ongoing"}
_FINISHED = {"finished", "ended", "ft", "completed", "closed", "full_time"}
_SKIP = {"cancelled", "canceled", "postponed", "abandoned"}


def real_stream_url(stream_url) -> str:
    """'/api/proxy?url=https%3A%2F%2F…m3u8%3Ftoken%3D…' (hoặc link https trực tiếp) → link m3u8 thật; không hợp lệ → ''."""
    s = str(stream_url or "").strip()
    cand = s if s.startswith("https://") else (parse_qs(urlparse(s).query).get("url") or [""])[0].strip()
    return cand if _STREAM_OK_RX.match(cand) else ""


def _status(m: dict) -> str:
    st = str(m.get("status") or "").strip().lower()
    if st in _SKIP:
        return ""
    if m.get("is_live") is True or st in _LIVE:
        return "live"
    if st in _FINISHED:
        return "finished"
    return "scheduled"


def _start(v):
    """ISO có múi giờ (mặc định +07 nếu thiếu) → (UTC 'YYYY-MM-DDTHH:MM:SSZ', 'HH:MM - DD/MM' giờ VN)."""
    try:
        dt = datetime.fromisoformat(str(v).strip().replace("Z", "+00:00"))
    except ValueError:
        return None, ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone(timedelta(hours=7)))
    utc = dt.astimezone(timezone.utc)
    return utc.strftime("%Y-%m-%dT%H:%M:%SZ"), (utc + timedelta(hours=7)).strftime("%H:%M - %d/%m")


def _score(team):
    v = team.get("score") if isinstance(team, dict) else None
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def parse_matches(data, base: str = "https://hoiquantv.tv") -> tuple[list, list]:
    """Trả (event_rows, stream_rows). Mỗi trận có một event_row (lịch/trạng thái/tỷ số, nút mở site);
    mỗi luồng BLV hợp lệ thêm một stream_row (không gồm trận bị huỷ/hoãn)."""
    rows = data.get("matches") if isinstance(data, dict) else None
    events, streams = [], []
    for m in rows if isinstance(rows, list) else []:
        if not isinstance(m, dict):
            continue
        ht, at = m.get("home_team"), m.get("away_team")
        home = str(ht.get("name") or "").strip() if isinstance(ht, dict) else ""
        away = str(at.get("name") or "").strip() if isinstance(at, dict) else ""
        status = _status(m)
        if not home or not away or not status:
            continue
        tour = m.get("tournament") if isinstance(m.get("tournament"), dict) else {}
        league = str(tour.get("name") or "").strip() or "Hội Quán"
        start_iso, time_label = _start(m.get("start_time"))
        title = f"{home} VS {away}"
        row = {
            "name": f"{time_label} | {title}" if time_label else title,
            # add_items loại trùng theo URL → mỗi trận cần URL riêng; #<id> không đổi trang đích (vẫn là trang chủ)
            "url": f"{base}/#{m.get('id') or len(events) + 1}",
            "logo": (ht.get("logo") or "") if isinstance(ht.get("logo"), str) else "",
            "source": "hoiquan",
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
            "match_id": str(m.get("id") or ""),
        }
        if status == "live":
            row["live_flag"] = True
        if status in ("live", "finished"):
            hs, as_ = _score(ht), _score(at)
            if hs is not None and as_ is not None:
                row["home_score"], row["away_score"] = hs, as_
        events.append(row)
        if status != "finished":
            seen = set()
            for s in m.get("streams") or []:
                url = real_stream_url(s.get("stream_url")) if isinstance(s, dict) else ""
                if not url or url in seen:
                    continue
                seen.add(url)
                blv = str(s.get("commentator_name") or "").strip()
                srow = dict(row)
                srow["url"] = url
                srow["blv"] = blv
                srow["name"] = row["name"] + (f" | {blv}" if blv else "")
                streams.append(srow)
        if len(events) >= MAX_ITEMS:
            break
    return events, streams

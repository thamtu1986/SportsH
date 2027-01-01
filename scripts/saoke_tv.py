"""Sao Kê TV (saoketv.cc): lịch đọc từ api.gvapi.cc/api/matches — chính API mà trang saoketv.cc gọi (kiểm tra 01/01/2027).

`data` là dict {slug: trận}; slug trùng đường dẫn trang trận https://saoketv.cc/truc-tiep/<slug>/.
Chỉ sinh event_link (lịch + trạng thái + tỷ số + BLV + nút mở trang trận); không lấy link luồng.
"""
import re
from datetime import datetime, timedelta, timezone

API_URLS = ("https://api.gvapi.cc/api/matches", "https://api.cltvlv.com/api/matches")   # cltvlv: cùng dữ liệu, dự phòng
PAGE_BASE = "https://saoketv.cc/truc-tiep/"
MAHEAD = timedelta(hours=36)
MPAST_SCHEDULED = timedelta(hours=3)
MPAST_FINISHED = timedelta(hours=6)
_SLUG_RX = re.compile(r"^[a-z0-9][a-z0-9-]{3,200}$")
_SPORTS = {1: "football", 2: "basketball"}
_STATUS = {2: "live", 3: "finished"}


def _score(v):
    if isinstance(v, list) and v and isinstance(v[0], int):
        return v[0]
    return None


def parse_matches(payload, now=None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    blob = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(blob, dict):
        return []
    out = []
    for slug, m in blob.items():
        slug = str(slug).strip().lower()
        if not isinstance(m, dict) or not _SLUG_RX.match(slug):
            continue
        home = str(m.get("homeTeamName") or "").strip()
        away = str(m.get("awayTeamName") or "").strip()
        ts = m.get("matchTime")
        if not home or not away or not isinstance(ts, (int, float)):
            continue
        start = datetime.fromtimestamp(int(ts), tz=timezone.utc)
        status = _STATUS.get(m.get("matchStatus"), "scheduled")
        if status == "scheduled" and not (now - MPAST_SCHEDULED <= start <= now + MAHEAD):
            continue
        if status == "finished" and start < now - MPAST_FINISHED:
            continue
        anchors = [a for a in (m.get("anchorAppointmentVoList") or []) if isinstance(a, dict)]
        names = list(dict.fromkeys(str(a.get("nickName") or "").strip() for a in anchors if a.get("nickName")))
        uid = str(anchors[0].get("uid") or "") if anchors else ""
        url = PAGE_BASE + slug + "/" + ("?houseId=" + uid if uid.isdigit() else "")
        time_label = (start + timedelta(hours=7)).strftime("%H:%M - %d/%m")
        league = str(m.get("competitionName") or "").strip()
        row = {
            "name": f"{time_label} | {home} VS {away}",
            "url": url,
            "source": "saoke",
            "group": league,
            "league": league,
            "home": home,
            "away": away,
            "logo": str(m.get("homeTeamLogo") or ""),
            "home_logo": str(m.get("homeTeamLogo") or ""),
            "away_logo": str(m.get("awayTeamLogo") or ""),
            "start_time": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "time_label": time_label,
            "status": status,
            "match_status": status,
            "match_id": slug,
        }
        if m.get("sportId") in _SPORTS:
            row["sport_slug"] = _SPORTS[m["sportId"]]
        if names:
            row["blv"] = ", ".join(names[:3])
        if status == "live":
            row["live_flag"] = True
        hs, as_ = _score(m.get("homeScore")), _score(m.get("awayScore"))
        if status != "scheduled" and hs is not None and as_ is not None:
            row["home_score"], row["away_score"] = hs, as_
        out.append(row)
    return out

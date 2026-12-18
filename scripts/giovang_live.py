"""Giờ Vàng live.json (live-api.keonhacaitp.one/storage/livestream/live.json) → trạng thái + tỷ số thật.

Pure functions, không gọi mạng. Playlist m3u của Giờ Vàng không có tỷ số/trạng thái; file này mới là nguồn chính thức
(trang giovang.cash (trước là giovang.hair) tự gọi mỗi giây).
"""
from __future__ import annotations

from datetime import datetime, timezone

try:
    from sportsh_lib import team_names_compatible
except ImportError:  # chạy từ thư mục khác
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from sportsh_lib import team_names_compatible

GV_LIVE_URL = "https://live-api.keonhacaitp.one/storage/livestream/live.json"
MATCH_TOL_MIN = 15


def _clean(s) -> str:
    return " ".join(str(s or "").replace("·", " ").split())


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def parse_live(data) -> list[dict]:
    rows = data.get("response") if isinstance(data, dict) else None
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        teams = r.get("teams") or {}
        home = _clean((teams.get("home") or {}).get("name"))
        away = _clean((teams.get("away") or {}).get("name"))
        ts = _int(r.get("time_start"))
        if not home or not away or not ts:
            continue
        ft = (r.get("score") or {}).get("fulltime") or {}
        out.append({
            "id": str(r.get("id") or r.get("fi") or ""),
            "type": str(r.get("type") or ""),
            "home": home,
            "away": away,
            "start": ts,
            "live": r.get("is_live") is True or str(r.get("status_code") or "").upper() == "LIVE",
            "hs": _int(ft.get("home")),
            "as": _int(ft.get("away")),
        })
    return out


def _start_epoch(item):
    t = item.get("start_time")
    try:
        return int(datetime.strptime(t, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp())
    except (TypeError, ValueError):
        return None


def apply_live(items, fixtures, source: str = "giovang", tol_min: int = MATCH_TOL_MIN) -> dict:
    """Ghi live_flag/match_status/tỷ số cho stream Giờ Vàng khớp một trận đang live (theo giờ ± tol_min và tên đội)."""
    stats = {"fixtures_live": sum(1 for f in fixtures if f["live"]), "matched": 0}
    live = [f for f in fixtures if f["live"]]
    for it in items:
        if (it.get("source") or "") != source:
            continue
        t0 = _start_epoch(it)
        if t0 is None:
            continue
        ih, ia = _clean(it.get("home")), _clean(it.get("away"))
        for f in live:
            if abs(f["start"] - t0) > tol_min * 60:
                continue
            same = team_names_compatible(ih, f["home"]) and team_names_compatible(ia, f["away"])
            swap = team_names_compatible(ih, f["away"]) and team_names_compatible(ia, f["home"])
            if not (same or swap):
                continue
            it["live_flag"] = True
            it["match_status"] = it["status"] = "live"
            if f["type"]:
                it["gv_type"] = f["type"]
            hs, aws = (f["hs"], f["as"]) if same else (f["as"], f["hs"])
            if hs is not None and aws is not None:
                it["home_score"], it["away_score"] = hs, aws
            stats["matched"] += 1
            break
    return stats

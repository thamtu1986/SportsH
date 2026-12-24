"""Vua Sân Cỏ (vscvn.com): lịch + tỷ số + BLV + link HLS cho bóng đá.

Chỉ chứa logic thuần (không gọi mạng) để test được; phần gọi API nằm ở fetch_channels.py.
Phản hồi: {"success":true,"data":{"total":N,"matches":[{id, info{...}, livestreams{available, links[]}}],
"relation":{"teams":[...], "competitions":[...]}}}. Đọc khoan dung: mục thiếu trường thì bỏ qua.
statusId theo TheSports: 1 chưa đá, 2-7 đang đá (2 H1, 3 nghỉ giữa hiệp, 4 H2, 5/6 hiệp phụ, 7 luân lưu),
8 kết thúc, 9 hoãn tạm, 10 gián đoạn, 11/12 hủy/cắt, 13 chưa xác định giờ.
"""
from __future__ import annotations

import html as _html
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from urllib.parse import urlencode

try:
    from sportsh_lib import validate_stream_url
    from choang_tv import parse_time
except ImportError:  # chạy dưới dạng package
    from .sportsh_lib import validate_stream_url  # type: ignore
    from .choang_tv import parse_time  # type: ignore

SITE = "https://vscvn.com"
API = SITE + "/api/matches/"
# Trang chủ vscvn.com lấy trận đang đá kèm link phát từ API này (file phản hồi thật 24/12/2026)
LIVE_API = SITE + "/api/livestream/matches/?sortCompetition=desc&statuses=LIVE"
VN = timezone(timedelta(hours=7))

PAGE_LIMIT = 50
MAX_PAGES = 4
FROM_PAST_H = 6            # lấy từ 6 giờ trước (trận vừa xong / đang đá)
TO_AHEAD_H = 30
FINISHED_WITHIN_H = 6
SCHEDULED_AHEAD_H = 30
LIVE_GRACE_MIN = 20        # cờ đang đá nhưng còn >20 phút mới tới giờ → chưa tới giờ
STALE_LIVE_H = 6           # đang đá nhưng đã bắt đầu >6 giờ mà chưa "ended" → coi là cũ
MAX_LINKS_PER_MATCH = 4
MAX_LIVE = 80
MAX_SCHEDULED = 120
MAX_FINISHED = 30

LIVE_STATUS = {2, 3, 4, 5, 6, 7, 10}
SCHEDULED_STATUS = {1, 9, 13}
FINISHED_STATUS = {8}
SKIP_STATUS = {11, 12}


RETURN_LIST = ("info", "livestreams")


def _return_list(style: str) -> list[tuple[str, str]]:
    """Trang vscvn.com tự gọi API với returnList=[info, livestreams]; thiếu tham số này API chỉ trả {"id"} + relation rỗng
    (log 19/12/2026). Cách mã hoá mảng chưa rõ → thử lần lượt: key lặp, phân tách dấu phẩy, dạng returnList[]."""
    if style == "comma":
        return [("returnList", ",".join(RETURN_LIST))]
    key = "returnList[]" if style == "bracket" else "returnList"
    return [(key, v) for v in RETURN_LIST]


RETURN_STYLES = ("repeat", "comma", "bracket")


def build_query(now_utc: datetime, page: int = 1, live_only: bool = False, style: str = "repeat") -> str:
    """Query gọn (xin info + livestreams, không xin tỷ lệ cược/companyIds). live_only: chỉ trận đang đá, không giới hạn ngày."""
    if live_only:
        return API + "?" + urlencode([("page", page), ("limit", PAGE_LIMIT), ("lang", "vi"), ("statuses", "LIVE")]
                                     + _return_list(style) + [("isIncludedRelation", "true"), ("sortMatchTime", "asc")])
    f = (now_utc - timedelta(hours=FROM_PAST_H)).astimezone(VN).strftime("%Y-%m-%dT%H:%M:%S+07:00")
    t = (now_utc + timedelta(hours=TO_AHEAD_H)).astimezone(VN).strftime("%Y-%m-%dT%H:%M:%S+07:00")
    q = ([("page", page), ("limit", PAGE_LIMIT), ("lang", "vi"), ("fromDate", f), ("toDate", t),
          ("statuses", "LIVE"), ("statuses", "UPCOMING")]
         + _return_list(style) + [("isIncludedRelation", "true"), ("sortMatchTime", "asc")])
    return API + "?" + urlencode(q)


def extract(payload: Any) -> tuple[list[dict], dict, dict, int]:
    """→ (matches, {teamId: team}, {competitionId: competition}, total)."""
    if not isinstance(payload, dict):
        return [], {}, {}, 0
    data = payload.get("data")
    if not isinstance(data, dict):
        return [], {}, {}, 0
    matches = [m for m in (data.get("matches") or []) if isinstance(m, dict)]
    rel = data.get("relation") if isinstance(data.get("relation"), dict) else {}
    teams = {str(t.get("id")): t for t in (rel.get("teams") or []) if isinstance(t, dict) and t.get("id")}
    comps = {str(c.get("id")): c for c in (rel.get("competitions") or []) if isinstance(c, dict) and c.get("id")}
    try:
        total = int(data.get("total") or 0)
    except (TypeError, ValueError):
        total = 0
    return matches, teams, comps, total


_STATE_RE = re.compile(r'data-gwd-state="([^"]+)"')


def extract_embedded(page_html: str) -> Optional[dict]:
    """Trang chủ vscvn.com nhúng sẵn phản hồi /api/matches/ (đủ info + relation) trong thuộc tính data-gwd-state.
    → payload cùng dạng API ({"success":..,"data":{matches,relation,total}}) hoặc None."""
    for raw in _STATE_RE.findall(page_html or ""):
        try:
            st = json.loads(_html.unescape(raw))
        except ValueError:
            continue
        d = st.get("data") if isinstance(st, dict) else None
        if isinstance(d, dict) and isinstance(d.get("data"), dict) and isinstance(d["data"].get("matches"), list):
            return d
    return None


def has_teams(page: tuple) -> bool:
    """Trang kết quả có ít nhất một trận dựng được tên cả hai đội từ relation.teams."""
    ms, teams, _c, _t = page
    for m in ms:
        info = m.get("info") if isinstance(m.get("info"), dict) else {}
        h, a = teams.get(str(info.get("homeTeamId"))), teams.get(str(info.get("awayTeamId")))
        if (h or {}).get("name") and (a or {}).get("name"):
            return True
    return False


def merge_relations(pages: list[tuple[list[dict], dict, dict, int]]) -> tuple[list[dict], dict, dict]:
    ms: list[dict] = []
    teams: dict = {}
    comps: dict = {}
    for m, t, c, _ in pages:
        ms.extend(m)
        teams.update(t)
        comps.update(c)
    return ms, teams, comps


def merge_live(live: tuple, matches: list[dict], teams: dict, comps: dict) -> tuple[list[dict], dict, dict]:
    """Gộp phản hồi LIVE_API vào lịch: cùng id thì trạng thái/tỷ số theo LIVE_API (mới hơn), link phát không bị
    bản null ghi đè; trận chỉ có ở LIVE_API được thêm vào."""
    live_ms, live_teams, live_comps, _ = live
    by_id = {str(m.get("id")): m for m in matches}
    for m in live_ms:
        old = by_id.get(str(m.get("id"))) or {}
        by_id[str(m.get("id"))] = {**old, **m, "livestreams": m.get("livestreams") or old.get("livestreams")}
    return list(by_id.values()), {**teams, **live_teams}, {**comps, **live_comps}


def slugify(name: str) -> str:
    """Giống slug của trang: bỏ dấu, chữ đ/Đ bị loại (Lâm Đồng → lam-ong)."""
    import re
    import unicodedata
    t = unicodedata.normalize("NFD", name or "").lower()
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def page_url(home: str, away: str, mid: str) -> str:
    slug = "-vs-".join(x for x in (slugify(home), slugify(away)) if x)
    return f"{SITE}/truc-tiep/{slug}-{mid}/" if slug else f"{SITE}/#{mid}"


def _score(arr: Any) -> Optional[int]:
    try:
        return int(arr[0])
    except (TypeError, ValueError, IndexError, KeyError):
        return None


def map_status(info: dict, start: Optional[datetime], now_utc: datetime) -> str:
    """live / scheduled / finished / skip; statusId của nguồn, có kiểm chứng bằng giờ bắt đầu."""
    try:
        sid = int(info.get("statusId"))
    except (TypeError, ValueError):
        sid = 1
    if sid in SKIP_STATUS:
        return "skip"
    if sid in FINISHED_STATUS or info.get("ended"):
        return "finished"
    if sid in LIVE_STATUS:
        if start is not None:
            delta_min = (start - now_utc).total_seconds() / 60
            if delta_min > LIVE_GRACE_MIN:
                return "scheduled"
            if delta_min < -STALE_LIVE_H * 60:
                return "finished"
        return "live"
    return "scheduled"


def _links(m: dict, status: str) -> list[dict]:
    """Link HLS dùng được: chỉ cho trận đang đá.

    Ưu tiên `url` (công khai, không token → matches/channels.json không đổi mỗi 10 phút; đúng link trình phát của trang dùng
    cho BLV Nhà Đài ở station1-global.ebaclofen.org). Riêng losartang.org (trang gốc cũng bị CORS chặn khi gọi bằng `url` thuần)
    thì dùng `linkHls` đã ký trước."""
    if status != "live":
        return []
    ls = m.get("livestreams")
    if not isinstance(ls, dict):
        return []
    raw = [x for x in (ls.get("links") or []) if isinstance(x, dict)]
    streaming = [x for x in raw if x.get("isStreaming")]
    chosen = streaming or (raw if ls.get("available") else [])
    out, seen = [], set()
    for lk in chosen:
        keys = ("linkHls", "url") if "losartang.org" in str(lk.get("url") or "") else ("url", "linkHls")
        for key in keys:
            u = lk.get(key)
            if isinstance(u, str) and validate_stream_url(u):
                if u not in seen:
                    seen.add(u)
                    out.append({"url": u, "blv": str(lk.get("commentator") or "").strip()})
                break
        if len(out) >= MAX_LINKS_PER_MATCH:
            break
    return out


def _logo(t: Optional[dict]) -> str:
    v = (t or {}).get("logo")
    return v if isinstance(v, str) and v.startswith("https://") else ""


def build_items(matches: list[dict], teams: dict, comps: dict, now_utc: datetime) -> tuple[list[dict], dict]:
    live: list[dict] = []
    sched: list[dict] = []
    fin: list[dict] = []
    seen: set[str] = set()
    dropped = {"no_teams": 0, "scheduled_out_of_window": 0, "finished_out_of_window": 0, "skipped": 0}
    for m in matches:
        info = m.get("info") if isinstance(m.get("info"), dict) else {}
        mid = str(m.get("id") or info.get("id") or "").strip()
        if not mid or mid in seen:
            continue
        seen.add(mid)
        ht, at = teams.get(str(info.get("homeTeamId"))), teams.get(str(info.get("awayTeamId")))
        home = str((ht or {}).get("name") or "").strip()
        away = str((at or {}).get("name") or "").strip()
        if not home or not away:
            dropped["no_teams"] += 1
            continue
        start = parse_time(info.get("matchTime"))
        status = map_status(info, start, now_utc)
        if status == "skip":
            dropped["skipped"] += 1
            continue
        delta_h = (start - now_utc).total_seconds() / 3600 if start else None
        if status == "scheduled":
            if delta_h is None or not (-1 <= delta_h <= SCHEDULED_AHEAD_H):
                dropped["scheduled_out_of_window"] += 1
                continue
            bucket = sched
        elif status == "finished":
            ended = info.get("ended")
            try:
                age_h = (now_utc - datetime.fromtimestamp(int(ended), timezone.utc)).total_seconds() / 3600 if ended else None
            except (TypeError, ValueError, OverflowError, OSError):
                age_h = None
            if age_h is None:
                age_h = -delta_h if delta_h is not None else None
            if age_h is None or age_h > FINISHED_WITHIN_H:
                dropped["finished_out_of_window"] += 1
                continue
            bucket = fin
        else:
            bucket = live
        comp = comps.get(str(info.get("competitionId"))) or {}
        league = str(comp.get("name") or "").strip()
        label = start.astimezone(VN).strftime("%H:%M - %d/%m") if start else ""
        name = f"{label} | {home} VS {away}" if label else f"{home} VS {away}"
        has_score = status != "scheduled"
        base = {
            "name": name,
            "group": "Vua Sân Cỏ",
            "league": league,
            "home": home,
            "away": away,
            "logo": _logo(ht),
            "home_logo": _logo(ht),
            "away_logo": _logo(at),
            "source": "vuasan",
            "home_score": _score(info.get("homeScores")) if has_score else None,
            "away_score": _score(info.get("awayScores")) if has_score else None,
            "match_status": status,
            "status": status,
            # Tin statusId của nguồn: client không suy LIVE/hết giờ từ giờ bắt đầu (hiệp phụ, bù giờ, hoãn...)
            **({"live_flag": True} if status == "live" else {"live_flag": False} if status == "scheduled" else {}),
            "start_time": start.strftime("%Y-%m-%dT%H:%M:%SZ") if start else None,
            "time_label": label,
            "sport_slug": "football",
            "sport_basis": "source",
            "match_id": mid,
        }
        links = _links(m, status)
        if links:
            for lk in links:
                bucket.append({**base, "url": lk["url"], "blv": lk["blv"]})
        else:
            # Chưa có HLS: thẻ để xem lịch/tỷ số, trỏ trang trận thật vscvn.com/truc-tiep/<đội-nhà>-vs-<đội-khách>-<id>/
            bucket.append({**base, "url": page_url(home, away, mid), "blv": ""})
    key = lambda it: it["start_time"] or "9999"  # noqa: E731
    live.sort(key=key)
    sched.sort(key=key)
    fin.sort(key=key, reverse=True)
    items = live[:MAX_LIVE] + sched[:MAX_SCHEDULED] + fin[:MAX_FINISHED]
    stats = {"rows": len(matches), "live": len(live), "scheduled": len(sched), "finished": len(fin),
             "kept": len(items), "dropped": dropped,
             "with_hls": sum(1 for it in items if it["url"].split("?")[0].endswith(".m3u8"))}
    return items, stats


def diagnose(payload: Any) -> str:
    """Một dòng mô tả hình dạng phản hồi (chỉ tên trường/số lượng, không in giá trị) để chẩn đoán khi không dựng được thẻ."""
    if not isinstance(payload, dict):
        return f"payload {type(payload).__name__}"
    data = payload.get("data")
    if not isinstance(data, dict):
        return f"keys={sorted(payload)[:8]} data={type(data).__name__} error={str(payload.get('error'))[:120]}"
    rel = data.get("relation") if isinstance(data.get("relation"), dict) else {}
    ms = [m for m in (data.get("matches") or []) if isinstance(m, dict)]
    m0 = ms[0] if ms else {}
    info = m0.get("info") if isinstance(m0.get("info"), dict) else {}
    return ("data=" + str(sorted(data)[:8]) + " relation=" + str({k: len(v) for k, v in rel.items() if isinstance(v, list)})
            + " match0=" + str(sorted(m0)[:14]) + " info0=" + str(sorted(info)[:24]))

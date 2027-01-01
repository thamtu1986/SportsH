"""Sút Bóng TV (sutbong.live): đọc lịch từ HTML trang chủ (WordPress dựng sẵn phía máy chủ, không có API công khai).

Mỗi thẻ .match-item có: data-match-id (mã TheSports), data-bucket (live/upcoming/finished), sport-id (1 bóng đá, 2 bóng rổ),
link /truc-tiep/<slug>/, giờ "HH:MM DD/MM" (giờ Việt Nam), tỷ số. Không có m3u8 trong HTML (luồng nạp bằng JS khi vào trang trận)
→ chỉ sinh event_link: lịch + trạng thái + tỷ số + nút mở trang trận.
"""
import html as _html
import re
from datetime import datetime, timedelta, timezone

# Kiểm tra thực tế 01/01/2027 (đếm thẻ «<div class="match-item » trong HTML gốc):
#   tructiepbongda24h.site  24 thẻ + link /truc-tiep/  → còn nền tảng cũ, dựng sẵn thẻ: collector đọc được (thử đầu tiên)
#   sutbong1.live (sutbong.live chuyển về đây), sutbongtv.com  0 thẻ → trang dựng bằng script/mã hoá phía trình duyệt: HTML gốc không có trận
#   bongda24.live, tructiepus.site  101 thẻ nhưng KHÔNG có link /truc-tiep/ (nền tảng Cola TV, dữ liệu trùng nguồn Cola) → không dùng
# Tên miền không có trận chỉ tốn một lượt gọi; giữ các tên miền cũ để tự hoạt động lại nếu site đổi lại.
SUTBONG_DOMAINS = ("tructiepbongda24h.site", "sutbong-tv.ink", "sutbongtv.com", "sutbong.live", "sutbong1.live")
SPORT_BY_ID = {"1": "football", "2": "basketball"}
MAX_ITEMS = 60

_CARD_SPLIT = re.compile(r'(?=<div class="match-item )')
_SLUG_RX = re.compile(r"^/truc-tiep/([a-z0-9][a-z0-9-]{3,200})/?$", re.I)


def _attr(block: str, name: str) -> str:
    m = re.search(r'\b' + re.escape(name) + r'="([^"]*)"', block[:900])
    return _html.unescape(m.group(1)).strip() if m else ""


def _text(block: str, pattern: str) -> str:
    m = re.search(pattern, block, re.S)
    return _html.unescape(re.sub(r"\s+", " ", m.group(1))).strip() if m else ""


def _logo(block: str, side: str) -> str:
    m = re.search(r'logo-team logo-' + side + r'.*?<img[^>]*?\ssrc="(https://[^"]+)"', block, re.S)
    return m.group(1) if m else ""


def _score(block: str, cls: str):
    v = _text(block, r'class="' + cls + r'-score[^"]*">\s*([^<]*)<')
    return int(v) if v.isdigit() else None


def parse_home(page: str, now_utc: datetime, base: str = "https://sutbong.live") -> list[dict]:
    out, seen = [], set()
    for card in _CARD_SPLIT.split(page)[1:]:
        head = card[:900]
        if "data-match-id=" not in head:
            continue
        link = re.search(r'<a href="(/truc-tiep/[^"?#]+)"[^>]*class="link-match"', card)
        sm = _SLUG_RX.match(link.group(1)) if link else None
        if not sm:
            continue
        slug = sm.group(1).lower()
        if slug in seen:
            continue
        seen.add(slug)
        bucket = _attr(card, "data-bucket")
        status_text = _attr(card, "data-status-text")
        if bucket == "live":
            status = "live"
        elif bucket == "finished":
            if "huỷ" in status_text.lower() or "hủy" in status_text.lower():
                continue                                  # trận huỷ: không hiện
            status = "finished"
        else:
            status = "scheduled"
        home = _text(card, r'name-team name-home">.*?<span>(.*?)</span>')
        away = _text(card, r'name-team name-away">.*?<span>(.*?)</span>')
        if not home or not away:
            continue
        league = _text(card, r'match-item__comp">(.*?)</div>')
        tm = re.search(r"(\d{1,2}):(\d{2})\s+(\d{1,2})/(\d{1,2})", _text(card, r'match-item__time"><span>(.*?)</span>'))
        start_iso, time_label = None, ""
        if tm:
            hh, mi, dd, mo = (int(x) for x in tm.groups())
            ym = re.search(r"-(\d{1,2})-(\d{1,2})-(\d{4})$", slug)
            year = int(ym.group(3)) if ym else (now_utc + timedelta(hours=7)).year
            try:
                dt = datetime(year, mo, dd, hh, mi, tzinfo=timezone.utc) - timedelta(hours=7)   # giờ VN → UTC
                start_iso = dt.strftime("%Y-%m-%dT%H:%M:%SZ")
                time_label = f"{hh:02d}:{mi:02d} - {dd:02d}/{mo:02d}"
            except ValueError:
                pass
        row = {
            "name": f"{time_label} | {home} VS {away}" if time_label else f"{home} VS {away}",
            "url": f"{base}/truc-tiep/{slug}/",
            "logo": _logo(card, "home"),
            "source": "sutbong",
            "group": league,
            "league": league,
            "home": home,
            "away": away,
            "home_logo": _logo(card, "home"),
            "away_logo": _logo(card, "away"),
            "start_time": start_iso,
            "time_label": time_label,
            "status": status,
            "match_status": status,
            "sport_slug": SPORT_BY_ID.get(_attr(card, "sport-id"), "football"),
            "match_id": slug,
        }
        blvs, seen_uid = [], set()
        for uid, nm in re.findall(r'\?blv=(\d+)"[^>]*>.*?<span>([^<]*)</span>', card, re.S):
            if uid not in seen_uid:
                seen_uid.add(uid)
                blvs.append({"uid": uid, "name": _html.unescape(nm).strip()})
        if blvs:
            row["blvs"] = blvs[:12]
        if status == "live":
            row["live_flag"] = True
        if status in ("live", "finished"):
            hs, as_ = _score(card, "home"), _score(card, "away")
            if hs is not None and as_ is not None:
                row["home_score"], row["away_score"] = hs, as_
        out.append(row)
        if len(out) >= MAX_ITEMS:
            break
    return out


_SCSTREAM_RX = re.compile(r"^https://pull[0-9]+\.scstream\.net/", re.I)
_STREAM_OK_RX = re.compile(r"^https://[a-z0-9.-]+/[^\s?#]+\.m3u8(?:\?[^\s#]*)?$", re.I)


def parse_living_room(data) -> dict:
    """biz.vnres.co/api/live/livingRoom → {uid BLV: link m3u8}. Trang gốc: hàng có id == uid và có stream; đổi host pull*.scstream.net
    → pull.niues.live, đuôi .flv → .m3u8 (đúng như script trang trận)."""
    rows = data if isinstance(data, list) else (data.get("data") if isinstance(data, dict) else None)
    out = {}
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict) or not r.get("stream"):
            continue
        u = _SCSTREAM_RX.sub("https://pull.niues.live/", str(r["stream"]).strip())
        u = re.sub(r"\.flv(?=([?#]|$))", ".m3u8", u, flags=re.I)
        if _STREAM_OK_RX.match(u):
            out[str(r.get("id"))] = u
    return out


def build_streams(items: list, rooms: dict) -> tuple[list, int]:
    """Gắn luồng của từng BLV vào trận ĐANG LIVE có BLV đó. BLV xuất hiện ở >1 trận live cùng lúc → không biết luồng thuộc trận nào,
    bỏ qua (đếm vào giá trị trả về thứ hai). Mỗi item giữ nguyên thông tin trận; url = link m3u8, name có tên BLV."""
    live = [it for it in items if it.get("status") == "live"]
    count = {}
    for it in live:
        for b in it.get("blvs") or []:
            count[b["uid"]] = count.get(b["uid"], 0) + 1
    out, ambiguous = [], 0
    for it in live:
        for b in it.get("blvs") or []:
            url = rooms.get(b["uid"])
            if not url:
                continue
            if count[b["uid"]] > 1:
                ambiguous += 1
                continue
            row = {k: v for k, v in it.items() if k not in ("blvs", "url", "name", "match_id")}
            row["url"] = url
            row["blv"] = b["name"]
            row["name"] = f"{it['name']} | {b['name']}"
            row["match_id"] = it["match_id"]
            out.append(row)
    return out, ambiguous

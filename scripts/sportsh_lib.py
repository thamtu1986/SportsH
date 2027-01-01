"""
SportsH shared helpers — pure functions, safe to unit-test offline.
"""
from __future__ import annotations

import ipaddress
import re
import unicodedata
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import urlparse

# Nguồn DUY NHẤT của allowlist host cho mọi script fetch (fetch_channels.py import từ đây).
ALLOWED_HOSTS = {
    "bongda-1.onrender.com",
    "api.cltvlv.com",
    "live-api.keonhacaitp.one",
    "sv.hoiquantv.xyz",
    "hoiquantv.tv",
    "khoga.live",
    "www.khoga.live",
    "khoga.tv",
    "www.khoga.tv",
    "www.hoiquantv.tv",
    "sv.thiendinhtv.xyz",
    "sv.bugiotv.xyz",
    "api.plapi202624081158.com",
    "xoiche.live",
    "www.xoiche.live",
    "gavangtv-api.adviceme.io",
    "api.gvapi.cc",
    "saoketv.cc",
    "thtt.pages.dev",
    "billiards.sooplive.com",
    "api.choangtv25.com",
    "vscvn.com",
    "www.vscvn.com",
    "nembientv.com",
    "www.nembientv.com",
    "play.saigon8386.live",
    "biz.vnres.co",
    "sutbong.live",
    "www.sutbong.live",
    "sutbong-tv.ink",
    "www.sutbong-tv.ink",
    "sutbongtv.com",
    "www.sutbongtv.com",
    "sutbong1.live",
    "www.sutbong1.live",
    "bongda24.live",
    "www.bongda24.live",
    "tructiepbongda24h.site",
    "www.tructiepbongda24h.site",
    "tructiepus.site",
    "www.tructiepus.site",
    "biaomtv.one",
    "www.biaomtv.one",
    "biaomtv.vin",
    "www.biaomtv.vin",
    "biaomtv.design",
    "www.biaomtv.design",
    "biaomtv.live",
    "www.biaomtv.live",
    "biaomtv.fit",
    "www.biaomtv.fit",
    "biaomtv.tech",
    "www.biaomtv.tech",
    "sv1.thexxyz.uk",
    "thovangtvus.net",
    "www.thovangtvus.net",
}

# Bia Ôm: thử lần lượt (tên miền chính hiện tại trước). .vin/.tech đang chuyển hướng sang .design —
# redirect chỉ đi được khi host đích nằm trong ALLOWED_HOSTS (ở trên).
BIAOM_DOMAINS = ("biaomtv.one", "biaomtv.design", "biaomtv.live", "biaomtv.fit", "biaomtv.vin", "biaomtv.tech")
_BIAOM_RX = re.compile(r"^(?:www\.)?biaomtv\.(?:one|design|live|fit|vin|tech)$", re.I)


def is_biaom_url(u: str) -> bool:
    try:
        return bool(_BIAOM_RX.match(urlparse(u or "").hostname or ""))
    except ValueError:
        return False

XOICHE_HOSTS = ("xoiche.live", "www.xoiche.live")

MIN_STREAMS = 5
MIN_RETENTION_RATIO = 0.50
MAX_SNAPSHOT_AGE_HOURS = 6.0

_TEAM_ALIASES = {
    "man": "manchester",
    "utd": "united",
    "united": "united",
    "fc": "",
    "cf": "",
    "sc": "",
    "afc": "",
    "city": "city",
}


# Tên đội bị nguồn dịch máy làm hỏng (nguồn cola: "Tasmania JackJumpers" → "Tasmania JackNgười Nhảy").
# Thêm cặp (regex lỗi, tên chuẩn) vào đây khi gặp trường hợp mới.
MISTRANSLATED_NAMES: list[tuple[re.Pattern, str]] = [
    (re.compile(r"Jack\s*Người\s*Nhảy", re.I), "JackJumpers"),
]
NAME_FIELDS = ("name", "home", "away", "title", "home_team_name", "away_team_name")


def fix_team_name(text: Any) -> Any:
    """Trả lại tên gốc cho cụm bị dịch máy; chuỗi không liên quan giữ nguyên."""
    if not isinstance(text, str) or not text:
        return text
    for rx, good in MISTRANSLATED_NAMES:
        text = rx.sub(good, text)
    return text


def fix_mistranslated_names(items: list[dict]) -> int:
    """Sửa tại chỗ các trường tên trong danh sách item; trả về số trường đã sửa."""
    n = 0
    for it in items:
        for f in NAME_FIELDS:
            old = it.get(f)
            new = fix_team_name(old)
            if new != old:
                it[f] = new
                n += 1
    return n


def host_allowed(url: str, allowed: Optional[set] = None) -> bool:
    hosts = allowed if allowed is not None else ALLOWED_HOSTS
    try:
        p = urlparse(url)
        if p.scheme != "https" or not p.hostname:
            return False
        return p.hostname.lower() in hosts
    except Exception:
        return False


def host_ok_xoiche(url: str) -> bool:
    try:
        p = urlparse(url)
        return p.scheme == "https" and (p.hostname or "").lower() in XOICHE_HOSTS
    except Exception:
        return False


def validate_stream_url(u: str) -> bool:
    """HTTPS HLS only; reject credentials and non-global IP literals."""
    try:
        p = urlparse(u)
        if p.scheme != "https":
            return False
        if not p.hostname or p.username or p.password:
            return False
        try:
            ip = ipaddress.ip_address(p.hostname)
            if not ip.is_global:
                return False
        except ValueError:
            pass
        path = (p.path or "").lower()
        if not path.endswith(".m3u8"):
            return False
        return True
    except Exception:
        return False


# Tên đội tuyển quốc gia khác ngôn ngữ ("Pháp U17" = "France U17") → quy về tên Anh; giữ bảng này đồng bộ với COUNTRY_ALIAS trong index.html.
COUNTRY_ALIAS: dict[str, str] = {
 "phap": "france",
 "anh": "england",
 "duc": "germany",
 "y": "italy",
 "tay ban nha": "spain",
 "bo dao nha": "portugal",
 "ha lan": "netherlands",
 "holland": "netherlands",
 "bi": "belgium",
 "thuy si": "switzerland",
 "thuy dien": "sweden",
 "na uy": "norway",
 "dan mach": "denmark",
 "phan lan": "finland",
 "ba lan": "poland",
 "ao": "austria",
 "hung ga ri": "hungary",
 "cong hoa sec": "czechia",
 "czech republic": "czechia",
 "sec": "czechia",
 "hy lap": "greece",
 "tho nhi ky": "turkey",
 "turkiye": "turkey",
 "nga": "russia",
 "ukraina": "ukraine",
 "ai len": "ireland",
 "xcot len": "scotland",
 "nhat ban": "japan",
 "han quoc": "south korea",
 "korea republic": "south korea",
 "trieu tien": "north korea",
 "trung quoc": "china",
 "dai loan": "chinese taipei",
 "thai lan": "thailand",
 "viet nam": "vietnam",
 "uc": "australia",
 "an do": "india",
 "a rap xe ut": "saudi arabia",
 "ai cap": "egypt",
 "ma roc": "morocco",
 "nam phi": "south africa",
 "bo bien nga": "cote d ivoire",
 "ivory coast": "cote d ivoire",
 "hoa ky": "usa",
 "united states": "usa",
 "united states of america": "usa",
 "uzbekistan": "uzbekistan",
 "son vuong": "shan united"
}
_TEAM_SUFFIX_RX = re.compile(r"^(u\d{2}|w|nu|women|olympic)$")


def _alias_country(v: str) -> str:
    t = v.split(" ")
    tail: list[str] = []
    while t and _TEAM_SUFFIX_RX.match(t[-1]):
        tail.insert(0, t.pop())
    if not t:
        return v
    en = COUNTRY_ALIAS.get(" ".join(t))
    return " ".join([en] + tail) if en else v


def norm_team_key(s: str) -> str:
    # "đ/Đ" KHÔNG tách được bằng NFD (không phải chữ + dấu) → phải đổi tay, nếu không "Lâm Đồng" → "lam ong" (≠ "Lam Dong")
    # và "Đức" → "uc" (= "Úc" → bị gom thành Australia). Phải đồng bộ với normScoreKey() trong index.html.
    s = unicodedata.normalize("NFD", str(s or "").lower().replace("đ", "d"))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return _alias_country(re.sub(r"\butd\b", "united", s))   # viết tắt phổ biến: "Yangon Utd" = "Yangon United"


def _team_tokens(s: str) -> list[str]:
    out: list[str] = []
    for w in norm_team_key(s).split():
        if len(w) < 2:
            continue
        w2 = _TEAM_ALIASES.get(w, w)
        if not w2:
            continue
        if w2 not in out:
            out.append(w2)
    return out


def _token_match(a: str, b: str) -> bool:
    if a == b:
        return True
    if len(a) >= 3 and b.startswith(a):
        return True
    if len(b) >= 3 and a.startswith(b):
        return True
    return False


def team_pair_key(home: str, away: str) -> str:
    h, a = norm_team_key(home), norm_team_key(away)
    if not h or not a:
        return ""
    return h + "||" + a if h < a else a + "||" + h


def team_names_compatible(a: str, b: str) -> bool:
    """
    Exact / containment / token-subset (alias + prefix).
    AC Milan ≠ Inter Milan; Man United ≈ Manchester United; Erchim ⊂ Khaan Khuns-Erchim.
    """
    na, nb = norm_team_key(a), norm_team_key(b)
    if not na or not nb:
        return False
    if na == nb or na in nb or nb in na:
        return True

    ta, tb = _team_tokens(a), _team_tokens(b)
    if not ta or not tb:
        return False

    def covers(short: list[str], long: list[str]) -> bool:
        return all(any(_token_match(s, L) for L in long) for s in short)

    if len(ta) <= len(tb) and covers(ta, tb):
        return True
    if len(tb) <= len(ta) and covers(tb, ta):
        return True

    shared = 0
    used: set[int] = set()
    for s in ta:
        for i, L in enumerate(tb):
            if i in used:
                continue
            if _token_match(s, L):
                shared += 1
                used.add(i)
                break
    return shared >= 2


def quality_gate(
    stream_count: int,
    prev_stream_count: int = 0,
    min_streams: int = MIN_STREAMS,
    retention_ratio: float = MIN_RETENTION_RATIO,
) -> dict[str, Any]:
    if stream_count < min_streams:
        return {
            "status": "skipped_quality_gate",
            "reason": "insufficient_valid_streams",
            "publish": False,
        }
    if prev_stream_count and stream_count < prev_stream_count * retention_ratio:
        return {
            "status": "skipped_quality_gate",
            "reason": "unexpected_stream_count_drop",
            "publish": False,
        }
    return {"status": "updated", "reason": "ok", "publish": True}


def snapshot_age_hours(updated_at: Optional[str], now: Optional[datetime] = None) -> Optional[float]:
    if not updated_at:
        return None
    try:
        s = str(updated_at).replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        now = now or datetime.now(timezone.utc)
        return max(0.0, (now - dt).total_seconds() / 3600.0)
    except Exception:
        return None


def should_hard_fail_stale(
    publish: bool,
    updated_at: Optional[str],
    max_age_hours: float = MAX_SNAPSHOT_AGE_HOURS,
    source_errors: int = 0,
    source_total: int = 0,
    max_error_ratio: float = 0.75,
) -> dict[str, Any]:
    age = snapshot_age_hours(updated_at)
    if not publish and age is not None and age > max_age_hours:
        return {
            "hard_fail": True,
            "reason": f"stale_snapshot age_h={age:.1f} > {max_age_hours}",
        }
    if source_total > 0 and source_errors / source_total >= max_error_ratio:
        return {
            "hard_fail": True,
            "reason": f"source_error_ratio {source_errors}/{source_total}",
        }
    return {"hard_fail": False, "reason": "ok"}


_LEAGUE_HINT = re.compile(
    r"league|liga|\bcup\b|copa|serie|premier|champion|bundesliga|ligue|division|super\s*league|"
    r"\bnba\b|\bncaa\b|\bcba\b|\bkbl\b|\batp\b|\bwta\b|\buefa\b|\bafc\b|\bfifa\b|\bworld\b|"
    r"\bu-?\d{2}\b|olympic|sea\s*games|friendl|giao\s*hữu|vô\s*địch|vđqg|hạng|giải|đại\s*hội|"
    r"cúp|euro|conference|nations|qualif|vòng\s*loại|association|\bnfl\b|\bnhl\b|\bmlb\b|ligi\b|"
    r"basketball|volleyball|ngoại\s*hạng|championship|\bcsl\b|\bj\d?\s*league",
    re.I,
)


def looks_like_league(token: str) -> bool:
    """Chữ trong ngoặc có giống tên giải đấu không (khác biệt danh BLV)."""
    return bool(_LEAGUE_HINT.search(str(token or "")))


_VS_SPLIT = re.compile(r"\s+VS\s+|\s+vs\s+")
# Tiền tố sự kiện kiểu "BKFC 97: Henry" → giải "BKFC 97", đội "Henry"
_EVENT_PREFIX = re.compile(r"^([^:]{2,40}?\d[^:]{0,20}?):\s*(\S.*)$")


def _undouble_title(mid: str) -> Optional[tuple[str, str]]:
    """Nguồn ghép tiêu đề thành "A vs B VS A vs B": nửa đầu == nửa sau → trả (A, B), ngược lại None."""
    core = re.sub(r"\([^)]*\)\s*$", "", mid).strip()
    p = [x.strip() for x in _VS_SPLIT.split(core)]
    if len(p) == 4 and [x.lower() for x in p[:2]] == [x.lower() for x in p[2:]] and p[0] and p[1]:
        return p[0], p[1]
    return None


def parse_m3u_entry_name(name: str) -> dict[str, str]:
    raw0 = str(name or "")
    segs = [x.strip() for x in raw0.split("|") if x.strip()]
    # Dạng "A VS B | BLV" (không có nhãn giờ): đoạn đầu là tiêu đề, đoạn sau là BLV
    title_blv = ""
    if len(segs) == 2 and _VS_SPLIT.search(segs[0]) and not re.search(r"\d{1,2}:\d{2}", segs[0]):
        raw0, title_blv = segs[0], segs[1]
    r = _parse_m3u_entry_name(raw0)
    if title_blv and not r["blv"]:
        r["blv"] = title_blv
    # Nguồn ghép tiêu đề thành "A vs B VS A vs B" ở dạng bất kỳ (có/không "|", BLV trong ngoặc…)
    if r["home"] and r["away"] and _VS_SPLIT.search(r["away"]):
        d = _undouble_title(r["home"] + " vs " + r["away"])
        if d:
            r["home"], r["away"] = d
            em = _EVENT_PREFIX.match(r["home"])
            if em:
                r["league"] = r["league"] or em.group(1).strip()
                r["home"] = em.group(2).strip()
    return r


def _parse_m3u_entry_name(name: str) -> dict[str, str]:
    home = away = league = blv = time_label = ""
    raw = str(name or "")
    parts = [p.strip() for p in raw.split("|") if p.strip()]
    if len(parts) >= 2:
        time_label = parts[0]
        mid = parts[1]
        doubled = _undouble_title(mid)
        vs = re.split(r"\s+VS\s+|\s+vs\s+", mid, maxsplit=1)
        if doubled:
            home, away = doubled
            em = _EVENT_PREFIX.match(home)
            if em:
                league, home = em.group(1).strip(), em.group(2).strip()
            lgd = re.search(r"\(([^)]+)\)\s*$", mid)
            if lgd and not league:
                league = lgd.group(1)
        elif len(vs) >= 2:
            home = re.sub(r"\([^)]*\)\s*$", "", vs[0]).strip()
            rest = vs[1]
            lg = re.search(r"\(([^)]+)\)\s*$", rest)
            away = re.sub(r"\([^)]*\)\s*$", "", rest).strip()
            if lg:
                league = lg.group(1)
        else:
            home = mid
        if len(parts) >= 3:
            blv = parts[2]
    else:
        cleaned = re.sub(r"[🟢🟡🔴⚽]", " ", raw)
        cleaned = re.sub(r"\[.*?\]", " ", cleaned)
        tm = re.search(r"(\d{1,2}:\d{2})\s*[-–]?\s*(\d{1,2}/\d{1,2})?", cleaned)
        if tm:
            time_label = (tm.group(1) + (" - " + tm.group(2) if tm.group(2) else "")).strip()
        vs = re.split(r"\s+VS\s+|\s+vs\s+", cleaned, maxsplit=1)
        if len(vs) >= 2:
            left = re.sub(r"\d{1,2}:\d{2}", " ", vs[0])
            left = re.sub(r"\d{1,2}/\d{1,2}", " ", left)
            home = re.sub(r"\([^)]*\)", " ", left)
            home = re.sub(r"\s+", " ", home).strip(" -–|")
            right = vs[1]
            tokens = [t.strip() for t in re.findall(r"\(([^)]+)\)", right) if t.strip()]
            if tokens:
                # Chữ trong ngoặc thường là biệt danh BLV ("Chuối Chao", "LÝ LONG"); chỉ coi là
                # giải khi trông giống tên giải (league, cup, U17, vô địch…).
                # Nhiều ngoặc ("Al Ittihad(KSA) (LÃM LÀNG)"): ngoặc cuối là BLV, ngoặc đầu là giải/khu vực.
                if len(tokens) >= 2:
                    league = tokens[0] if looks_like_league(tokens[0]) else ""
                    blv = tokens[-1]
                else:
                    token = tokens[0]
                    if re.search(r"blv", token, re.I) or not looks_like_league(token):
                        blv = token
                    else:
                        league = token
                right = re.sub(r"\([^)]*\)", " ", right)
            away = re.sub(r"\s+", " ", right).strip()
        else:
            home = raw
    return {
        "home": home,
        "away": away,
        "league": league,
        "blv": blv,
        "time_label": time_label,
    }


# ---------------------------------------------------------------------------
# Gán môn thể thao (sport_slug) — ghi ở workflow để client không phải đoán
# ---------------------------------------------------------------------------
# Slug khớp SPORT_LABELS ở index.html
SPORT_EMOJI: dict[str, str] = {
    "⚽": "football",
    "🏀": "basketball",
    "🏐": "volleyball",
    "🎾": "tennis",
    "🏸": "badminton",
    "🏓": "tabletennis",
    "🏒": "hockey",
    "⚾": "baseball",
    "🏉": "rugby",
    "🏏": "cricket",
    "🥊": "boxing",
    "🎱": "snooker",
    "🎮": "esports",
    "⛳": "golf",
}
_SPORT_EMOJI_RE = re.compile("(" + "|".join(re.escape(e) for e in SPORT_EMOJI) + ")️?")

# (slug, regex) áp dụng lên TÊN GIẢI — không áp dụng lên tên đội
_LEAGUE_SPORT_RULES: list[tuple[str, re.Pattern]] = [
    ("basketball", re.compile(
        r"\bnba\b|\bwnba\b|\bnbl1?\b|\bncaa\b|\bcba\b|\bkbl\b|\bpba\b|\bfiba\b|\bb[.\s-]?league\b|basketball|baloncesto|basquet|euroleague|eurocup|bóng\s*rổ", re.I)),
    ("volleyball", re.compile(r"volley|\bvnl\b|\bsv[.\s-]?league\b|sultanlar|superlega|plusliga|\blega\s*volley|bóng\s*chuyền|\bchuyền\b", re.I)),
    ("hockey", re.compile(r"\bnhl\b|\bkhl\b|hockey|khúc\s*côn", re.I)),
    ("tennis", re.compile(r"\batp\b|\bwta\b|tennis|quần\s*vợt|grand\s*slam|wimbledon", re.I)),
    ("badminton", re.compile(r"badminton|cầu\s*lông|\bbwf\b", re.I)),
    ("tabletennis", re.compile(r"table\s*tennis|bóng\s*bàn|\bwtt\b", re.I)),
    ("baseball", re.compile(r"\bmlb\b|\bnpb\b|\bkbo\b|baseball|bóng\s*chày", re.I)),
    # "Bia Ôm" là tên nguồn (biaomtv) chứ không phải môn bida → loại bằng lookahead
    ("snooker", re.compile(r"snooker|billiard|\bbi-?a\b(?!\s*[oô]m)|3[\s-]?cushion|\bbida\b|\bcarom\b|3\s*băng|\bpool\b", re.I)),
    ("esports", re.compile(
        r"esports?|e-sports?|dreamleague|\besl\b|\biem\b|blast|\bpgl\b|\bcs2\b|counter[\s-]?strike|"
        r"\bdota\b|valorant|\bvct\b|league of legends|\blck\b|\blpl\b|\blcs\b|\bmsi\b|mobile legends|\bmlbb\b", re.I)),
    ("mma", re.compile(
        r"\bufc\b|\bmma\b|one\s*championship|one\s*(?:fight\s*night|friday\s*fights)|\bpfl\b|bellator|\bksw\b|"
        r"cage\s*warriors|\bglory\b|kick\s*box|muay\s*thai|\bfight\s*night\b", re.I)),
    ("boxing", re.compile(
        r"boxing|quyền\s*anh|\bbkfc\b|bare\s*knuckle|\bwbc\b|\bwba\b|\bibf\b|\bwbo\b|"
        r"\b(?:heavy|cruiser|light[\s-]?heavy|super[\s-]?middle|middle|welter|light|feather|bantam|fly)[\s-]?weight\b", re.I)),
    # đua xe: chưa có môn riêng ở client → "Khác" (trước đây rơi xuống mặc định bóng đá)
    ("other", re.compile(r"\bf1\b|formula\s*(?:1|one|e)\b|motogp|nascar|indycar|\bfia\b|rally", re.I)),
    ("other", re.compile(r"\bnfl\b|american\s*football", re.I)),
    ("football", re.compile(
        r"football|soccer|bóng\s*đá|v[\s.-]?league|premier\s*league|la\s*liga|serie\s*a|bundesliga|ligue\s*1|"
        r"champions\s*league|europa\s*league|world\s*cup|\bafc\b|\bmls\b|vđqg|vô\s*địch\s*quốc\s*gia|"
        r"\buefa\b|youth\s*league|indonesian\s*super\s*league", re.I)),
]

# Tên đầy đủ "thành phố + biệt danh" của 30 đội NBA (so khớp trên norm_team_key)
_NBA_FULL = [
    "atlanta hawks", "boston celtics", "brooklyn nets", "charlotte hornets", "chicago bulls",
    "cleveland cavaliers", "dallas mavericks", "denver nuggets", "detroit pistons",
    "golden state warriors", "houston rockets", "indiana pacers", "la clippers",
    "los angeles clippers", "los angeles lakers", "la lakers", "memphis grizzlies", "miami heat",
    "milwaukee bucks", "minnesota timberwolves", "new orleans pelicans", "new york knicks",
    "oklahoma city thunder", "orlando magic", "philadelphia 76ers", "phoenix suns",
    "portland trail blazers", "sacramento kings", "san antonio spurs", "toronto raptors",
    "utah jazz", "washington wizards",
]
# Biệt danh đủ đặc trưng để nhận diện riêng lẻ (không trùng môn/đội khác)
_NBA_UNIQUE_NICK = {
    "lakers", "celtics", "nuggets", "knicks", "clippers", "pelicans", "pacers", "pistons",
    "raptors", "timberwolves", "trail blazers", "grizzlies", "wizards", "cavaliers",
    "mavericks", "76ers", "sixers", "bucks",
}


def sport_from_emoji(text: str) -> Optional[str]:
    """
    Emoji môn (🏀, 🏐, 🎾…) → slug; không có → None.
    ⚽ KHÔNG tính: nhiều nguồn gắn ⚽ cho mọi trận (kể cả bóng chuyền) nên không đáng tin.
    """
    for m in _SPORT_EMOJI_RE.finditer(str(text or "")):
        slug = SPORT_EMOJI[m.group(1)]
        if slug != "football":
            return slug
    return None


def strip_sport_emoji(text: str) -> str:
    """Bỏ emoji môn khỏi tên đội, gọn khoảng trắng."""
    s = _SPORT_EMOJI_RE.sub(" ", str(text or ""))
    return re.sub(r"\s+", " ", s).strip()


def _is_nba_team(name: str) -> bool:
    key = norm_team_key(name)
    if not key:
        return False
    if any(full in key for full in _NBA_FULL):
        return True
    return any(re.search(r"\b" + re.escape(n) + r"\b", key) for n in _NBA_UNIQUE_NICK)


# CLB bóng chuyền nổi tiếng (giải CLB thế giới nữ… tên giải trùng với bóng đá nên cần tên đội)
_VOLLEY_CLUBS = re.compile(
    r"red\s*rockets|vak[ıi]fbank|eczac[ıi]ba[sş][ıi]|zhetysu|fenerbah[cç]e\s*(opet|women|nữ)|"
    r"galatasaray\s*(daikin|women|nữ)|sada\s*cruzeiro|itambe|minas\s*t[eê]nis|osasco|"
    r"sesc\s*flamengo|praia\s*clube|imoco|conegliano|scandicci|allianz\s*milano|trentino\s*itas|"
    r"suntory\s*sunbirds|jt\s*thunders|sir\s*safety|zenit\s*kazan|resovia|jastrzebski|zaksa",
    re.I,
)


# CLB bóng rổ NBL (Úc/New Zealand): nguồn như Cola hay không ghi tên giải, mà tên đội ("Sydney", "Hawks"…) trùng bóng đá.
# Chỉ dùng tên đầy đủ "thành phố + biệt danh" để không nhầm với CLB bóng đá.
_BASKETBALL_CLUBS = re.compile(
    r"new\s*zealand\s*breakers|\bnz\s*breakers\b|sydney\s*kings|illawarra\s*hawks|tasmania\s*jack\s*jumpers|"
    r"melbourne\s*united|perth\s*wildcats|adelaide\s*36ers|brisbane\s*bullets|cairns\s*taipans|"
    r"south\s*east\s*melbourne\s*phoenix|\bse\s*melbourne\s*phoenix\b",
    re.I,
)


# `type` trong live.json của Giờ Vàng → slug (chỉ những loại chắc chắn; "rugby" ở đó thực ra chứa NHL nên bỏ qua)
GV_TYPE_SPORT: dict[str, str] = {
    "vothuat": "boxing",
    "bongban": "tabletennis",
    "caulong": "badminton",
    "basketball": "basketball",
}


def _name_without_teams(name: str, home: str, away: str) -> str:
    """`name` dạng "giờ | A VS B (giải) | BLV": bỏ tên đội và đoạn BLV (đoạn `|` cuối nếu ≥3 đoạn)."""
    parts = [p for p in str(name or "").split("|")]
    if len(parts) >= 3:
        parts = parts[:-1]
    text = " ".join(parts)
    for team in (home, away):
        t = strip_sport_emoji(team or "")
        if t:
            text = re.sub(re.escape(t), " ", text, flags=re.I)
    return re.sub(r"\s+", " ", text).strip()


def _detect(league: str, home: str, away: str, name: str) -> tuple[Optional[str], str]:
    for text in (name, home, away):
        slug = sport_from_emoji(text)
        if slug:
            return slug, "emoji"
    lg = str(league or "")
    if lg:
        for slug, rx in _LEAGUE_SPORT_RULES:
            if rx.search(lg):
                return slug, "league"
    if _is_nba_team(home) or _is_nba_team(away):
        return "basketball", "team"
    if _BASKETBALL_CLUBS.search(home) or _BASKETBALL_CLUBS.search(away):
        return "basketball", "team"
    if _VOLLEY_CLUBS.search(home) or _VOLLEY_CLUBS.search(away):
        return "volleyball", "team"
    # Nguồn m3u ghi thẻ đấu võ/quyền dạng "Tyson Fury vs. Anthony Joshua": tên "giải" chính là tiêu đề trận (vs. có dấu chấm).
    if re.search(r"\bvs\.\s", lg):
        return "other", "event"
    # Dự phòng cuối: quét `name` nhưng đã bỏ tên đội + đoạn BLV — luật môn chỉ dành cho TÊN GIẢI,
    # nếu không "Tennis Borussia", "Bidasoa", "Real Pool" sẽ bị gán nhầm môn.
    nm = _name_without_teams(name, home, away)
    if nm:
        for slug, rx in _LEAGUE_SPORT_RULES:
            if slug != "football" and rx.search(nm):
                return slug, "name"
    return None, ""


def detect_sport(league: str = "", home: str = "", away: str = "", name: str = "") -> Optional[str]:
    """
    Môn từ dấu hiệu TRỰC TIẾP của một dòng; không chắc → None.
    Thứ tự: emoji (trừ ⚽) → tên giải → đội NBA.
    """
    return _detect(league, home, away, name)[0]


def _parse_iso(s: Any) -> Optional[datetime]:
    try:
        return datetime.strptime(str(s)[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _same_fixture(a: dict, b: dict, max_hours: float) -> bool:
    ah, aa, bh, ba = a.get("home"), a.get("away"), b.get("home"), b.get("away")
    if not (ah and aa and bh and ba):
        return False
    ta, tb = _parse_iso(a.get("start_time")), _parse_iso(b.get("start_time"))
    if not ta or not tb or abs((ta - tb).total_seconds()) > max_hours * 3600:
        return False
    straight = team_names_compatible(ah, bh) and team_names_compatible(aa, ba)
    swapped = team_names_compatible(ah, ba) and team_names_compatible(aa, bh)
    return straight or swapped


def assign_sports(items: list[dict], max_hours: float = 36.0) -> dict[str, int]:
    """
    Gán item["sport_slug"] + item["sport_basis"] tại chỗ, dọn emoji môn khỏi tên đội.
    1) direct: emoji (trừ ⚽) / tên giải / đội NBA
    2) fixture: mượn môn của cùng trận ở nguồn khác (đúng 1 môn, lệch ≤ max_hours)
    3) default: trận có đủ home/away mà chưa có dấu hiệu nào → football (đa số trận trên các nguồn)
    Dòng không có home/away (kênh TV thường) giữ nguyên, không gán môn.
    """
    stats = {"direct": 0, "fixture": 0, "default": 0, "none": 0}
    for it in items:
        if it.get("sport_slug") and it.get("sport_basis") == "source":
            # nguồn tự biết môn (vd SOOP Bida) → tin luôn, không để luật tên giải ghi đè
            for k in ("home", "away"):
                if it.get(k):
                    it[k] = strip_sport_emoji(it[k])
            stats["direct"] += 1
            continue
        slug, basis = _detect(it.get("league", ""), it.get("home", ""), it.get("away", ""), it.get("name", ""))
        if not slug and it.get("gv_type") in GV_TYPE_SPORT:
            # Giờ Vàng live.json tự khai loại môn (vd. "vothuat" cho thẻ đấu Fury–Joshua không có từ khoá nào trong tên giải)
            slug, basis = GV_TYPE_SPORT[it["gv_type"]], "source_type"
        for k in ("home", "away"):
            if it.get(k):
                it[k] = strip_sport_emoji(it[k])
        if slug:
            it["sport_slug"], it["sport_basis"] = slug, basis
            stats["direct"] += 1
    known = [it for it in items if it.get("sport_slug")]
    for it in items:
        if it.get("sport_slug"):
            continue
        sports = {k["sport_slug"] for k in known if _same_fixture(it, k, max_hours)}
        if len(sports) == 1:
            it["sport_slug"], it["sport_basis"] = next(iter(sports)), "fixture"
            stats["fixture"] += 1
    for it in items:
        if it.get("sport_slug"):
            continue
        if it.get("home") and it.get("away"):
            it["sport_slug"], it["sport_basis"] = "football", "default"
            stats["default"] += 1
        else:
            stats["none"] += 1
    return stats


def fill_leagues(items: list[dict], max_hours: float = 36.0) -> dict[str, int]:
    """
    Trận chưa có tên giải: mượn từ cùng trận ở nguồn khác (chỉ khi các nguồn thống nhất đúng 1 giải
    và giá trị đó trông giống tên giải). Ghi item["league_basis"] = "fixture".
    """
    stats = {"filled": 0, "ambiguous": 0}
    donors = [it for it in items if it.get("league") and it.get("home") and it.get("away")
              and looks_like_league(it["league"])]
    for it in items:
        if it.get("league") or not (it.get("home") and it.get("away")):
            continue
        found: dict[str, list[str]] = {}
        for d in donors:
            if _same_fixture(it, d, max_hours):
                found.setdefault(d["league"].strip().lower(), []).append(d["league"])
        if not found:
            continue
        # Nhiều cách viết cùng một giải ("World Cup U17" / "FIFA U17 World Cup"): chọn bản phổ biến nhất,
        # hòa thì bản dài hơn (đầy đủ hơn)
        best = max((v for v in found.values()), key=lambda v: (len(v), len(v[0])))[0]
        it["league"] = best
        it["league_basis"] = "fixture"
        stats["filled"] += 1
        if len(found) > 1:
            stats["ambiguous"] += 1
    return stats


# Môn mà 0-0 sau vài phút thường là tỷ số giữ chỗ của nguồn (client cũng coi vậy: scoreIsPlaceholder) → không mượn 0-0 cho các môn này
_PLACEHOLDER_ZERO_SPORTS = {"basketball", "volleyball", "tennis", "badminton", "tabletennis", "esports"}


def _has_score(it: dict) -> bool:
    return all(isinstance(it.get(k), int) and not isinstance(it.get(k), bool) for k in ("home_score", "away_score"))


def propagate_scores(items: list[dict], max_hours: float = 3.0) -> dict[str, int]:
    """
    Thẻ chưa có tỷ số mượn tỷ số của CÙNG trận ở nguồn khác (mọi nguồn có tỷ số: Cola, Giờ Vàng, Choáng TV, Ném Biên, Vua Sân Cỏ…),
    để tab theo từng nguồn / thẻ chỉ có playlist M3U không hiện «- - -» khi nguồn khác đã biết tỷ số.
    - Cùng trận: _same_fixture (tên đội tương thích + giờ lệch ≤ max_hours); hướng nhà/khách xác định được duy nhất.
    - Nhiều nguồn khác nhau: lấy tổng bàn lớn nhất (bàn thắng chỉ tăng — cùng luật với reconcileScores ở client).
    - Không mượn 0-0 cho môn hay có tỷ số giữ chỗ (bóng rổ, bóng chuyền, quần vợt…) và không đụng phiên/sân, SOOP Bida.
    Ghi score_basis="fixture". Gọi SAU assign_sports (cần sport_slug).
    """
    stats = {"filled": 0, "skipped_placeholder": 0}
    skip = lambda it: bool(it.get("is_session")) or it.get("source") == "soop_bida"   # noqa: E731
    donors = [d for d in items if _has_score(d) and d.get("home") and d.get("away") and not skip(d)]
    for it in items:
        if _has_score(it) or not (it.get("home") and it.get("away")) or skip(it):
            continue
        cands: list[tuple[int, int]] = []
        for d in donors:
            if d is it or not _same_fixture(it, d, max_hours):
                continue
            straight = team_names_compatible(it["home"], d["home"]) and team_names_compatible(it["away"], d["away"])
            swapped = team_names_compatible(it["home"], d["away"]) and team_names_compatible(it["away"], d["home"])
            if straight == swapped:      # cả hai (tên mơ hồ) hoặc không cái nào → không biết hướng
                continue
            cands.append((d["home_score"], d["away_score"]) if straight else (d["away_score"], d["home_score"]))
        if not cands:
            continue
        hs, as_ = max(cands, key=lambda c: c[0] + c[1])
        if hs == 0 and as_ == 0 and it.get("sport_slug") in _PLACEHOLDER_ZERO_SPORTS:
            stats["skipped_placeholder"] += 1
            continue
        it["home_score"], it["away_score"], it["score_basis"] = hs, as_, "fixture"
        stats["filled"] += 1
    return stats


# Một số nguồn (Giờ Vàng...) đặt `tvg-logo` là ảnh emoji môn thể thao của Twemoji — không phải logo đội, và hay sai môn
# (⚽ gắn cho cả bóng rổ/cầu lông/bida). Coi là "không có logo" để UI hiện chữ viết tắt thay vì quả bóng.
_PLACEHOLDER_LOGO = re.compile(r"twemoji@[^/]+/assets/|/twemoji/", re.I)
LOGO_FIELDS = ("logo", "home_logo", "away_logo")


def is_placeholder_logo(url: Any) -> bool:
    return bool(_PLACEHOLDER_LOGO.search(str(url or "")))


def clean_logos(items: list[dict]) -> int:
    """Xoá logo giả (emoji) tại chỗ; trả số trường đã xoá."""
    n = 0
    for it in items:
        for k in LOGO_FIELDS:
            if it.get(k) and is_placeholder_logo(it[k]):
                it[k] = ""
                n += 1
    return n


# ---------------------------------------------------------------------------
# Luồng theo phiên / sân (WTT "Day 2 Session 03", BWF "Court 1"): nguồn nhét chúng vào chỗ "đội"
# ---------------------------------------------------------------------------
_SESSION_RX = re.compile(r"\b(court|sân|session|day|ngày|phiên)\s*(\d{1,2})\b", re.I)
_SESSION_ORDER = {"day": 0, "ngày": 0, "session": 1, "phiên": 1, "court": 2, "sân": 2}
_SESSION_NAME = {"day": "Day", "ngày": "Ngày", "session": "Session", "phiên": "Phiên", "court": "Court", "sân": "Sân"}


def _session_label(texts: list[str]) -> str:
    seen: dict[str, str] = {}
    for t in texts:
        for m in _SESSION_RX.finditer(t):
            kind = m.group(1).lower()
            seen.setdefault(kind, f"{_SESSION_NAME[kind]} {m.group(2)}")
    return " · ".join(seen[k] for k in sorted(seen, key=lambda k: _SESSION_ORDER[k]))


def normalize_sessions(items: list[dict]) -> int:
    """
    Dòng có home/away thực chất là (giải, phiên/sân) → home = tên giải, away = nhãn phiên/sân
    ("Court 1", "Day 1 · Session 02"), league = tên giải, is_session = True. Trả số dòng đã sửa.
    Token chỉ ở tên giải (league) mà home/away không phải mảnh của nhau thì KHÔNG đổi — tránh phá trận thật
    có giải kiểu "Cup Day 1".
    """
    n = 0
    for it in items:
        home, away, league = (str(it.get(k) or "") for k in ("home", "away", "league"))
        if it.get("is_session") or not home.strip() or not away.strip():
            continue
        in_teams = [k for k, v in (("home", home), ("away", away)) if _SESSION_RX.search(v)]
        if not in_teams:
            if not _SESSION_RX.search(league):
                continue
            nh, na = norm_team_key(home), norm_team_key(away)
            if not (nh and na and (nh in na or na in nh)):
                continue  # league có "Day 1" nhưng hai đội là đội thật
        others = [v for v in (league, home, away) if v.strip() and not _SESSION_RX.search(v)]
        if not others:
            continue
        tournament = max(others, key=len).strip()
        label = _session_label([home, away, league])
        if not label:
            continue
        it["home"], it["away"], it["league"] = tournament, label, tournament
        it["is_session"], it["session_label"] = True, label
        n += 1
    return n


NESTED_FIELDS = {
    "home_team": ("name", "logo"),
    "away_team": ("name", "logo"),
    "tournament": ("name",),
    "sport": ("name", "slug"),
}


def slim_match(match):
    """Trả về bản sao đã bỏ object lồng, không sửa dữ liệu gốc."""
    out = dict(match)
    for obj, fields in NESTED_FIELDS.items():
        nested = out.get(obj)
        if not isinstance(nested, dict):
            continue
        for field in fields:
            flat = f"{obj}_{field}"
            if not out.get(flat) and nested.get(field):
                out[flat] = nested[field]
        del out[obj]
    return out


# --- Cờ LIVE do nguồn gắn (Giờ Vàng thêm hậu tố " LIVE" vào tên BLV khi trận đang phát) ---
LIVE_FLAG_SOURCES = ("giovang",)
LIVE_FLAG_GRACE_MIN = 30
_LIVE_SUFFIX = re.compile(r"\s*\bLIVE\s*$")


def apply_live_flags(items, now=None, grace_min: int = LIVE_FLAG_GRACE_MIN, sources=LIVE_FLAG_SOURCES) -> dict:
    """Biến hậu tố " LIVE" ở tên BLV thành trạng thái thật.

    - Có " LIVE": live_flag=True, match_status/status="live", bỏ hậu tố khỏi tên BLV.
    - Không có, đã qua giờ bắt đầu > grace_min và nguồn chưa báo live/finished: live_flag=False
      (client không suy "đang live" từ giờ nữa, tránh trận chưa phát / link chết bị hiện LIVE).
    - Không có và chưa tới giờ: giữ nguyên (client tự xử lý).
    """
    now = now or datetime.now(timezone.utc)
    stats = {"live": 0, "not_live": 0}
    for it in items:
        if (it.get("source") or "") not in sources:
            continue
        blv = it.get("blv") or ""
        if _LIVE_SUFFIX.search(blv) and blv != "LIVE":
            it["blv"] = _LIVE_SUFFIX.sub("", blv).strip()
            it["live_flag"] = True
            it["match_status"] = "live"
            it["status"] = "live"
            stats["live"] += 1
            continue
        if blv == "LIVE":
            it["blv"] = ""
            it["live_flag"] = True
            it["match_status"] = "live"
            it["status"] = "live"
            stats["live"] += 1
            continue
        st = str(it.get("match_status") or "").lower()
        if st in ("live", "finished", "ft"):
            continue
        t = it.get("start_time")
        try:
            t0 = datetime.strptime(t, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) if t else None
        except ValueError:
            t0 = None
        if t0 and (now - t0).total_seconds() / 60 > grace_min:
            it["live_flag"] = False
            stats["not_live"] += 1
    return stats


_HLS_RX = re.compile(r"https://[^\s\"'<>\\)]+?\.m3u8(?:\?[^\s\"'<>\\)]*)?", re.I)


# Luồng "chờ" của nhà cung cấp (vòng lặp chờ phát, không phải trận): vd. live.nembientv.com/nembien_tv_wait_hls/index.m3u8
# "nembientv_reconnect_blue_hls": màn hình "đang kết nối lại" của Ném Biên (live.../load.nembientv.com) — cũng không phải trận.
# Giữ đồng bộ với PLACEHOLDER_STREAM_RX trong index.html.
_PLACEHOLDER_STREAM_RX = re.compile(r"wait_hls|tv_wait|reconnect|/standby/|/waiting/", re.I)


def is_placeholder_stream(u: str) -> bool:
    return bool(_PLACEHOLDER_STREAM_RX.search(u or ""))


_EMBED_RE = re.compile(r"^https://matchora\.pro/embed/(?:match|channel)/\d{1,12}$")


def safe_embed_url(u) -> str:
    """Link khung nhúng trình phát matchora.pro (Ném Biên). Chỉ nhận đúng dạng https://matchora.pro/embed/match|channel/<số>."""
    s = str(u or "").strip()
    return s if _EMBED_RE.match(s) else ""


def nembien_embed_urls(row: dict, limit: int = 6) -> list:
    """Khung nhúng của trận Ném Biên: khung «trận» trước, rồi từng kênh (embed/channel/<số>). Kênh bận («This channel is busy
    right now») thì chuyển sang khung khác. Chỉ giữ URL hợp lệ (safe_embed_url), bỏ trùng."""
    out: list = []
    cands = [row.get("embed_url")] + [c.get("embed_url") for c in (row.get("channels") or []) if isinstance(c, dict)]
    for u in cands:
        v = safe_embed_url(u)
        if v and v not in out:
            out.append(v)
        if len(out) >= limit:
            break
    return out


def fill_cola_twins(items: list) -> int:
    """Cola có hai bản của cùng một luồng: API (…/live/<id>.m3u8, đủ trạng thái/giờ/giải) và M3U (…/live/<id>_tsc.m3u8, thiếu
    trạng thái/giải). Cùng <id> → bản thiếu mượn match_status/start_time/league từ bản kia. Giữ cả hai (bản _tsc là luồng dự phòng).
    Sửa tại chỗ, trả về số trường đã bổ sung."""
    def sid(u):
        m = re.search(r"/live/(\d+)(?:_tsc)?\.m3u8", str(u or ""))
        return m.group(1) if m else ""

    best = {}
    for it in items:
        if it.get("source") == "cola" and sid(it.get("url")):
            best.setdefault(sid(it["url"]), []).append(it)
    n = 0
    for group in best.values():
        if len(group) < 2:
            continue
        for key in ("match_status", "start_time", "league", "match_id"):
            val = next((g.get(key) for g in group if g.get(key)), None)
            if not val:
                continue
            for g in group:
                if not g.get(key):
                    g[key] = val
                    if key == "match_status":
                        g["status"] = val
                    n += 1
    return n


def drop_shadowed_vsc(items: list) -> list:
    """Vua Sân Cỏ xuất hiện hai lần: từ API riêng (có match_id, link ký sẵn dùng được) và từ playlist tổng hợp (không match_id,
    link thuần .../live/vsc-channel-N.m3u8 bị CORS chặn). Cùng kênh (đuôi URL) → bỏ bản tổng hợp. Sửa tại chỗ, trả về các mục đã bỏ."""
    def tail(u):
        try:
            return urlparse(str(u or "")).path.rsplit("/", 1)[-1].lower()
        except Exception:
            return ""

    own = {tail(it.get("url")) for it in items if it.get("source") == "vuasan" and it.get("match_id") and tail(it.get("url"))}
    dropped = [it for it in items if it.get("source") == "vuasan" and not it.get("match_id") and tail(it.get("url")) in own]
    if dropped:
        ids = {id(x) for x in dropped}
        items[:] = [it for it in items if id(it) not in ids]
    return dropped


def find_hls_urls(data: Any, _depth: int = 0) -> list[str]:
    """Mọi URL .m3u8 hợp lệ (validate_stream_url) trong chuỗi / dict / list lồng nhau, giữ thứ tự, không trùng.

    Chuỗi được bỏ escape JSON thường gặp (\\/ và \\u002F) trước khi tìm, để đọc được cả HTML/JS nhúng.
    """
    out: list[str] = []
    if _depth > 6:
        return out
    if isinstance(data, str):
        text = data.replace("\\/", "/").replace("\\u002F", "/").replace("\\u002f", "/").replace("\\u0026", "&")
        for u in _HLS_RX.findall(text):
            if validate_stream_url(u) and not is_placeholder_stream(u) and u not in out:
                out.append(u)
    elif isinstance(data, dict):
        for v in data.values():
            for u in find_hls_urls(v, _depth + 1):
                if u not in out:
                    out.append(u)
    elif isinstance(data, list):
        for v in data:
            for u in find_hls_urls(v, _depth + 1):
                if u not in out:
                    out.append(u)
    return out


# Ném Biên phát qua play.saigon8386.live; mẫu quan sát được:
#   https://play.saigon8386.live/live_<16hex>/live_<16hex>@saigon8386.m3u8   (CORS: *)
# Mã live_<16hex> nằm trong dữ liệu của trận (khác matchId trên trang nembientv.com/truc-tiep/<matchId>).
SAIGON_PLAY_HOST = "play.saigon8386.live"
_STREAM_ID_RX = re.compile(r"\blive_[0-9a-f]{16}\b", re.I)


def find_stream_ids(data: Any, _depth: int = 0) -> list[str]:
    """Các mã live_<16hex> (chữ thường, không trùng) trong chuỗi / dict / list lồng nhau."""
    out: list[str] = []
    if _depth > 6:
        return out
    if isinstance(data, str):
        for m in _STREAM_ID_RX.findall(data):
            m = m.lower()
            if m not in out:
                out.append(m)
    elif isinstance(data, dict):
        children = list(data.values())
        for v in children:
            for m in find_stream_ids(v, _depth + 1):
                if m not in out:
                    out.append(m)
    elif isinstance(data, list):
        for v in data:
            for m in find_stream_ids(v, _depth + 1):
                if m not in out:
                    out.append(m)
    return out


def saigon_hls_url(stream_id: str) -> str:
    sid = (stream_id or "").lower()
    if not re.fullmatch(r"live_[0-9a-f]{16}", sid):
        return ""
    return f"https://{SAIGON_PLAY_HOST}/{sid}/{sid}@saigon8386.m3u8"


_SCORE_RX = re.compile(r"^\s*(\d{1,3})\s*[-:]\s*(\d{1,3})\s*$")
NEMBIEN_STARTED_MAX_MIN = 210


def nembien_row_state(row: dict, start_epoch=None, now_epoch=None) -> dict:
    """Trạng thái/tỷ số của một dòng cms-schedule.json của Ném Biên.

    Dòng sắp diễn ra: hasLiveSource / early_stream (nguồn có thể mở sớm → còn > 20 phút mới đá thì vẫn là sắp diễn ra).
    Dòng đang đá (provider livenb): live=true, finished=false, score "40-35", status "Q3"/"1H", minute — tin cờ này.
    → {"status": "live|scheduled|finished", "live_flag": True|None, "home_score": int|None, "away_score": int|None}
    """
    out = {"status": "scheduled", "live_flag": None, "home_score": None, "away_score": None}
    if not isinstance(row, dict):
        return out
    if row.get("finished") is True:
        out["status"] = "finished"
    elif row.get("live") is True:
        out["status"] = "live"
        out["live_flag"] = True
    elif row.get("hasLiveSource") or row.get("early_stream"):
        out["status"] = "live"
        if start_epoch is not None and now_epoch is not None and start_epoch - now_epoch > 20 * 60:
            out["status"] = "scheduled"
    # Log thật (nembien diag): cms-schedule có HAI loại dòng.
    #   A (không có provider): hasLiveSource=False, early_stream=0, KHÔNG có live/status/hasSource — vd. bóng chuyền BD19, SV.League,
    #      Volleyball League Nữ; trang Ném Biên vẫn ghi «Đang diễn ra» khi đã quá giờ → coi là đang đá (live_flag để client không
    #      cắt ở khung mềm 150 phút). Trần NEMBIEN_STARTED_MAX_MIN để dòng bị bỏ quên (không bao giờ finished) không LIVE mãi.
    #   B (provider livenb): live=False + status="NS" (chưa đá) / live=True khi đang đá → tin cờ của provider, không suy từ giờ.
    # (Bản v67 loại nhầm loại A vì chặn hasLiveSource=False.)
    if (out["status"] == "scheduled" and row.get("finished") is not True
            and row.get("live") is None and not row.get("status")
            and start_epoch is not None and now_epoch is not None
            and 0 <= now_epoch - start_epoch <= NEMBIEN_STARTED_MAX_MIN * 60):
        out["status"] = "live"
        out["live_flag"] = True
    if out["status"] in ("live", "finished"):
        m = _SCORE_RX.match(str(row.get("score") or ""))
        if m:
            out["home_score"], out["away_score"] = int(m.group(1)), int(m.group(2))
    return out

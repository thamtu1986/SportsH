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

ALLOWED_HOSTS = {
    "bongda-1.onrender.com",
    "api.cltvlv.com",
    "live-api.keonhacaitp.one",
    "sv.hoiquantv.xyz",
    "sv.thiendinhtv.xyz",
    "sv.bugiotv.xyz",
    "api.plapi202624081158.com",
    "xoiche.live",
    "www.xoiche.live",
    "gavangtv-api.adviceme.io",
    "api.gvapi.cc",
    "thtt.pages.dev",
    "billiards.sooplive.com",
}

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


def norm_team_key(s: str) -> str:
    s = unicodedata.normalize("NFD", str(s or "").lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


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


def parse_m3u_entry_name(name: str) -> dict[str, str]:
    home = away = league = blv = time_label = ""
    raw = str(name or "")
    parts = [p.strip() for p in raw.split("|") if p.strip()]
    if len(parts) >= 2:
        time_label = parts[0]
        mid = parts[1]
        vs = re.split(r"\s+VS\s+|\s+vs\s+", mid, maxsplit=1)
        if len(vs) >= 2:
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
            blv_m = re.search(r"\(([^)]+)\)", right)
            if blv_m and re.search(r"blv|\d{2,}", blv_m.group(1), re.I):
                blv = blv_m.group(1).strip()
                right = right.replace(blv_m.group(0), " ")
            else:
                lg = re.search(r"\(([^)]+)\)", right)
                if lg:
                    league = lg.group(1)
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

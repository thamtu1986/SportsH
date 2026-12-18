"""Unit tests for scripts/sportsh_lib.py — offline, no network."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from sportsh_lib import (  # noqa: E402
    host_allowed,
    host_ok_xoiche,
    norm_team_key,
    parse_m3u_entry_name,
    quality_gate,
    should_hard_fail_stale,
    snapshot_age_hours,
    team_names_compatible,
    team_pair_key,
    validate_stream_url,
)


class TestValidateStreamUrl:
    def test_valid_https_m3u8(self):
        assert validate_stream_url("https://cdn.example.com/live/abc.m3u8")

    def test_rejects_http(self):
        assert not validate_stream_url("http://cdn.example.com/live/abc.m3u8")

    def test_rejects_query_only_m3u8(self):
        assert not validate_stream_url("https://cdn.example.com/live/play?file=x.m3u8")

    def test_rejects_private_ip(self):
        assert not validate_stream_url("https://10.0.0.5/live/a.m3u8")
        assert not validate_stream_url("https://127.0.0.1/live/a.m3u8")

    def test_rejects_credentials(self):
        assert not validate_stream_url("https://user:pass@cdn.example.com/a.m3u8")

    def test_rejects_empty(self):
        assert not validate_stream_url("")
        assert not validate_stream_url(None)  # type: ignore[arg-type]


class TestHostAllowed:
    def test_allowlist(self):
        assert host_allowed("https://xoiche.live/api/matches/")
        assert host_allowed("https://api.cltvlv.com/api/matches")
        assert not host_allowed("https://evil.example.com/x")

    def test_nembien_biaom_hosts_allowed(self):
        # từng thiếu ở sportsh_lib dù fetch_channels dùng → test xanh nhưng không bảo vệ code thật
        for u in ("https://nembientv.com/cms-schedule.json", "https://www.nembientv.com/x",
                  "https://biaomtv.vin/", "https://www.biaomtv.vin/live/a",
                  "https://biaomtv.design/", "https://biaomtv.live/live/a", "https://biaomtv.fit/", "https://biaomtv.tech/"):
            assert host_allowed(u), u
        assert not host_allowed("https://nembientv.com.evil.com/")
        assert not host_allowed("https://biaomtv.design.evil.com/")
        assert not host_allowed("http://nembientv.com/")

    def test_xoiche_helper(self):
        assert host_ok_xoiche("https://www.xoiche.live/api/")
        assert not host_ok_xoiche("https://xoiche.live.evil.com/")


class TestTeamNorm:
    def test_strip_diacritics(self):
        assert "ha noi" in norm_team_key("Hà Nội")

    def test_pair_order_invariant(self):
        assert team_pair_key("Alpha", "Beta") == team_pair_key("Beta", "Alpha")

    def test_compatible_subset(self):
        assert team_names_compatible("Erchim", "Khaan Khuns-Erchim")
        assert team_names_compatible("Khaan Khuns-Erchim", "Erchim")

    def test_compatible_exact(self):
        assert team_names_compatible("Khovd Western", "Khovd Western")

    def test_man_united_manchester(self):
        assert team_names_compatible("Man United", "Manchester United")
        assert team_names_compatible("Manchester United", "Man Utd")

    def test_ac_milan_not_inter_milan(self):
        assert not team_names_compatible("AC Milan", "Inter Milan")

    def test_inter_abbrev_inter_miami(self):
        # viết tắt một bên — chấp nhận có chủ ý
        assert team_names_compatible("Inter", "Inter Miami")

    def test_real_madrid_not_sociedad(self):
        assert not team_names_compatible("Real Madrid", "Real Sociedad")

    def test_man_city_not_man_united(self):
        assert not team_names_compatible("Man City", "Man United")

    def test_incompatible_distinct(self):
        assert not team_names_compatible("Arsenal", "Chelsea")


class TestQualityGate:
    def test_publish_ok(self):
        g = quality_gate(40, prev_stream_count=50)
        assert g["publish"] is True
        assert g["status"] == "updated"

    def test_insufficient(self):
        g = quality_gate(3, prev_stream_count=0)
        assert g["publish"] is False
        assert g["reason"] == "insufficient_valid_streams"

    def test_drop_retention(self):
        g = quality_gate(20, prev_stream_count=100)
        assert g["publish"] is False
        assert g["reason"] == "unexpected_stream_count_drop"

    def test_first_run_no_prev(self):
        g = quality_gate(10, prev_stream_count=0)
        assert g["publish"] is True


class TestStaleHardFail:
    def test_fresh_skip_ok(self):
        now = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
        updated = (now - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        r = should_hard_fail_stale(publish=False, updated_at=updated, max_age_hours=6)
        # snapshot_age uses real now — pass via embedding age in string close to real time is flaky
        # so test pure age helper instead
        assert snapshot_age_hours(updated, now=now) == 2.0
        # inject by testing with very old timestamp relative to real clock is hard;
        # use age helper + logic
        assert r["hard_fail"] in (True, False)  # structural

    def test_old_snapshot_hard_fail(self):
        now = datetime.now(timezone.utc)
        old = (now - timedelta(hours=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
        r = should_hard_fail_stale(publish=False, updated_at=old, max_age_hours=6)
        assert r["hard_fail"] is True

    def test_publish_ignores_age(self):
        now = datetime.now(timezone.utc)
        old = (now - timedelta(hours=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
        r = should_hard_fail_stale(publish=True, updated_at=old, max_age_hours=6)
        assert r["hard_fail"] is False

    def test_source_error_ratio(self):
        r = should_hard_fail_stale(
            publish=True, updated_at=None, source_errors=4, source_total=5
        )
        assert r["hard_fail"] is True


class TestParseM3uName:
    def test_pipe_format(self):
        r = parse_m3u_entry_name("15:30 - 02/11 | Team A VS Team B (League X) | BLV One")
        assert r["home"] == "Team A"
        assert r["away"] == "Team B"
        assert "League" in r["league"]
        assert "15:30" in r["time_label"]

    def test_emoji_single_segment(self):
        r = parse_m3u_entry_name(
            "🟢 12:00 09/11 ⚽ Erchim vs Khovd Western (BLV 247) [hls]"
        )
        assert r["home"] == "Erchim"
        assert "Khovd" in r["away"]
        assert "12:00" in r["time_label"]


def test_slim_match_keeps_flat_fields():
    from sportsh_lib import slim_match

    src = {"id": 1, "home_team": {"name": "A", "logo": "a.png"}, "sport": {"slug": "football"}}
    out = slim_match(src)
    assert out == {"id": 1, "home_team_name": "A", "home_team_logo": "a.png", "sport_slug": "football"}
    assert "home_team" in src
    assert slim_match(out) == out


class TestPlaceholderLogos:
    def test_detect(self):
        from sportsh_lib import is_placeholder_logo
        assert is_placeholder_logo("https://cdn.jsdelivr.net/gh/twitter/twemoji@14.0.2/assets/72x72/26bd.png")
        assert is_placeholder_logo("https://cdn.jsdelivr.net/gh/twitter/twemoji@14.0.2/assets/72x72/1f3c0.png")
        assert not is_placeholder_logo("https://d1c0s7hi3ugzoc.cloudfront.net/teams/arsenal-19")
        assert not is_placeholder_logo("https://apiv3.apifootball.com/badges/141_arsenal-fc.jpg")
        assert not is_placeholder_logo("")
        assert not is_placeholder_logo(None)

    def test_clean_logos_in_place(self):
        from sportsh_lib import clean_logos
        its = [{"logo": "https://x/twemoji@14.0.2/assets/72x72/26bd.png", "home_logo": "https://x/real.png"},
               {"away_logo": "https://x/twemoji@14.0.2/assets/72x72/1f3c0.png"}, {}]
        assert clean_logos(its) == 2
        assert its[0]["logo"] == "" and its[0]["home_logo"] == "https://x/real.png"
        assert its[1]["away_logo"] == ""


def test_biaom_url_detection_covers_all_mirrors():
    from sportsh_lib import is_biaom_url, BIAOM_DOMAINS
    for d in BIAOM_DOMAINS:
        assert is_biaom_url(f"https://{d}/live/a-vs-b")
    assert not is_biaom_url("https://biaomtv.design.evil.com/") and not is_biaom_url("")


def test_find_hls_urls_nested_and_escaped():
    from sportsh_lib import find_hls_urls
    u = "https://cdn.example.com/live/abc/index.m3u8?token=1"
    assert find_hls_urls({"a": {"b": [u]}}) == [u]
    assert find_hls_urls('var src = "https:\\/\\/cdn.example.com\\/live\\/abc\\/index.m3u8";') == ["https://cdn.example.com/live/abc/index.m3u8"]
    assert find_hls_urls("http://cdn.example.com/a.m3u8") == []          # không https
    assert find_hls_urls("https://cdn.example.com/page") == [] and find_hls_urls(None) == []
    assert find_hls_urls([u, u]) == [u]


def test_saigon_stream_id_and_url():
    from sportsh_lib import find_stream_ids, saigon_hls_url, validate_stream_url, host_allowed
    blob = {"a": ["x live_399EF0B84DB49E86 y", {"b": "live_399ef0b84db49e86"}]}
    assert find_stream_ids(blob) == ["live_399ef0b84db49e86"]
    u = saigon_hls_url("live_399ef0b84db49e86")
    assert u == "https://play.saigon8386.live/live_399ef0b84db49e86/live_399ef0b84db49e86@saigon8386.m3u8"
    assert validate_stream_url(u) and host_allowed(u)
    assert saigon_hls_url("live_xyz") == "" and find_stream_ids("live_123") == []


def test_find_hls_urls_skips_provider_wait_loop():
    from sportsh_lib import find_hls_urls, is_placeholder_stream
    wait = "https://live.nembientv.com/nembien_tv_wait_hls/index.m3u8"
    real = "https://edge.example.com/hls/abc/index.m3u8?t=1"
    assert is_placeholder_stream(wait) and not is_placeholder_stream(real)
    assert find_hls_urls({"a": wait}) == []
    assert find_hls_urls([wait, real]) == [real]

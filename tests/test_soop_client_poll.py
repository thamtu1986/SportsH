from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "index.html").read_text(encoding="utf-8")


def test_soop_poll_wired_and_fail_safe():
    assert "async function pollSoopScores" in HTML
    assert "/api/game/" in HTML and "/matches" in HTML
    assert "const SOOP_API_BASE = \"https://sportsh-soop-proxy." in HTML
    assert "soopPollOff" not in HTML          # không tắt vĩnh viễn nữa
    assert "SOOP_BACKOFF_MAX_MS" in HTML and 'window.addEventListener("online", kick)' in HTML
    assert 'document.visibilityState === "visible"' in HTML
    assert "applySoopOverlay(allMatches);" in HTML
    assert "startSoopPoll();" in HTML


def test_channel_mapper_carries_soop_ids():
    assert "_soopGame:" in HTML and "_soopNo:" in HTML


def test_proxy_worker_restricts_path_and_origin():
    w = (Path(__file__).resolve().parent.parent / "worker" / "soop-proxy.js").read_text(encoding="utf-8")
    assert "Access-Control-Allow-Origin" in w and "thamtu1986.github.io" in w
    assert "(\\d{1,6})" in w and "matches" in w


def test_poll_promotes_near_start_scheduled_but_ignores_future():
    assert "const nearStart = (m) =>" in HTML
    assert "diffMin <= 30 && diffMin >= -90" in HTML
    assert 'if (o.st === "scheduled") continue;' in HTML


def test_overlay_matches_scores_by_player_name_not_position():
    assert "function soopBuildOverlay" in HTML
    assert "o.sc[hk]" in HTML and "o.sc[ak]" in HTML
    assert "pl[0].total_score" not in HTML


def test_overlay_never_moves_scores_or_status_backwards():
    assert "Math.max(Number(m.home_score) || 0, hs)" in HTML
    assert "nxt > (cur == null ? 0 : cur)" in HTML


def test_client_maps_both_soop_player_photos():
    assert '"home_logo" in ch ? ch.home_logo : ch.logo' in HTML
    assert 'away_team_logo: ch.away_logo || ""' in HTML

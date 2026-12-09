"""Import script không được có side-effect (không mạng, không ghi file) + test hàm thuần."""
from __future__ import annotations

import importlib
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def test_import_has_no_side_effects(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("API_FOOTBALL_KEY", raising=False)
    for name in ("fetch_matches", "enrich_scores"):
        importlib.import_module(name)
    assert list(tmp_path.iterdir()) == []


def test_has_stream_and_is_relevant():
    import fetch_matches as fm

    assert fm.has_stream({"primary_stream_url": "https://x/a.m3u8"})
    assert fm.has_stream({"commentator_streams": [{"commentator": {"stream_url": "https://x/b.m3u8"}}]})
    assert not fm.has_stream({"primary_stream_url": "", "commentators": [{"stream_url": "rtmp://x"}]})
    assert fm.is_relevant({"status": "scheduled"})
    assert fm.is_relevant({"status": "live"})
    assert not fm.is_relevant({"status": "finished"})
    assert fm.is_relevant({"status": "finished", "backup_stream_url": "https://x/a.m3u8"})


def test_age_minutes_is_timezone_safe():
    import enrich_scores as es

    ts = (datetime.now(timezone.utc) - timedelta(minutes=90)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert 89 <= es.age_minutes(ts) <= 91
    assert es.age_minutes(None) > 1e8
    assert es.age_minutes("garbage") > 1e8


def test_enrich_main_without_key_is_noop_and_writes_marker(tmp_path, monkeypatch):
    import enrich_scores as es

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(es, "KEY", "")
    es.main()
    assert (tmp_path / "scores.json").is_file()


def test_allowed_hosts_single_source_of_truth():
    """fetch_channels.py không được tự khai báo lại allowlist (từng lệch với sportsh_lib)."""
    src = (ROOT / "scripts" / "fetch_channels.py").read_text(encoding="utf-8")
    assert "ALLOWED_HOSTS = {" not in src
    assert "host_allowed," in src

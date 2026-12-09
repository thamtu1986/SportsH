"""Tests for scripts/data_changed.py — offline."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from data_changed import main, meaningful_change, strip_volatile  # noqa: E402

IGN = {"updated_at"}


def j(**kw):
    return json.dumps(kw)


def test_only_timestamp_differs_is_not_change():
    assert not meaningful_change(j(updated_at="a", results=[1]), j(updated_at="b", results=[1]), IGN)


def test_content_change_detected():
    assert meaningful_change(j(updated_at="a", results=[1]), j(updated_at="a", results=[2]), IGN)


def test_new_file_is_change():
    assert meaningful_change(None, j(updated_at="a"), IGN)


def test_other_timestamp_keys_not_ignored_by_default():
    assert meaningful_change(j(updated_at="a", live_fetched_at="x"), j(updated_at="a", live_fetched_at="y"), IGN)


def test_invalid_json_falls_back_to_text_compare():
    assert meaningful_change("{bad", "{worse", IGN)
    assert not meaningful_change("{bad", "{bad", IGN)


def test_volatile_ignores_view_counts_and_sync_times():
    old = j(updated_at="a", results=[{"id": 1, "views_count": 5, "last_synced": "x", "home_score": 0}])
    new = j(updated_at="b", results=[{"id": 1, "views_count": 99, "last_synced": "y", "home_score": 0}])
    assert meaningful_change(old, new, IGN)                      # mức publish: vẫn thấy khác
    assert not meaningful_change(old, new, IGN, volatile=True)   # mức deploy: bỏ qua


def test_volatile_still_detects_real_change():
    old = j(updated_at="a", results=[{"id": 1, "views_count": 5, "home_score": 0}])
    new = j(updated_at="a", results=[{"id": 1, "views_count": 5, "home_score": 1}])
    assert meaningful_change(old, new, IGN, volatile=True)
    old = j(results=[{"id": 1}])
    new = j(results=[{"id": 1}, {"id": 2}])
    assert meaningful_change(old, new, IGN, volatile=True)


def test_volatile_scores_quota_keys_only_root():
    old = j(updated_at="a", live_fetched_at="x", request_count=1, items=[1])
    new = j(updated_at="b", live_fetched_at="y", request_count=0, items=[1])
    assert not meaningful_change(old, new, IGN, volatile=True)
    assert meaningful_change(old, j(updated_at="b", live_fetched_at="y", items=[2]), IGN, volatile=True)


def test_strip_volatile_does_not_mutate_input():
    d = {"views_count": 1, "results": [{"views_count": 2, "id": 7}]}
    out = strip_volatile(d)
    assert out == {"results": [{"id": 7}]}
    assert d["results"][0]["views_count"] == 2


def test_cli_exit_codes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main([]) == 2                                   # thiếu FILE
    assert main(["missing.json"]) == 1                     # file không tồn tại
    assert main(["f.json", "--bogus"]) == 2


def test_cli_ref_order_independent(tmp_path, monkeypatch):
    """Regression: --ignore từng nuốt --ref nếu đứng trước nó."""
    import subprocess
    monkeypatch.chdir(tmp_path)
    run = lambda *a: subprocess.run(a, check=True, capture_output=True, text=True)  # noqa: E731
    run("git", "init", "-q")
    run("git", "config", "user.name", "t")
    run("git", "config", "user.email", "t@t")
    Path("f.json").write_text(j(updated_at="a", v=1), encoding="utf-8")
    run("git", "add", "f.json")
    run("git", "commit", "-qm", "c1")
    run("git", "branch", "old")
    Path("f.json").write_text(j(updated_at="b", v=2), encoding="utf-8")
    run("git", "commit", "-qam", "c2")
    assert main(["f.json", "--ref", "old", "--ignore", "updated_at"]) == 0
    assert main(["f.json", "--ignore", "updated_at", "--ref", "old"]) == 0
    assert main(["f.json", "--ignore", "updated_at", "v", "--ref", "old"]) == 1

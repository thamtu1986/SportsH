"""Tests for scripts/data_changed.py — offline."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from data_changed import meaningful_change  # noqa: E402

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


def test_commit_script_retries_on_race(tmp_path):
    """Hai clone cùng đẩy: bản chậm hơn phải resync và vẫn push được, không mất dữ liệu."""
    def sh(cwd, *a):
        return subprocess.run(a, cwd=cwd, check=True, capture_output=True, text=True).stdout

    remote = tmp_path / "remote.git"
    sh(tmp_path, "git", "init", "-q", "--bare", "-b", "main", str(remote))
    seed = tmp_path / "seed"
    sh(tmp_path, "git", "clone", "-q", str(remote), str(seed))
    for k in ("user.name", "user.email"):
        sh(seed, "git", "config", k, "t")
    (seed / "scripts").mkdir()
    for n in ("data_changed.py", "commit_data.sh"):
        (seed / "scripts" / n).write_text((ROOT / "scripts" / n).read_text(encoding="utf-8"), encoding="utf-8")
    (seed / "matches.json").write_text(j(updated_at="t0", results=[1]), encoding="utf-8")
    sh(seed, "git", "add", "-A")
    sh(seed, "git", "commit", "-qm", "seed")
    sh(seed, "git", "push", "-q", "origin", "HEAD:main")

    a, b = tmp_path / "a", tmp_path / "b"
    for d in (a, b):
        sh(tmp_path, "git", "clone", "-q", str(remote), str(d))
    env = {"GITHUB_REF_NAME": "main", "PATH": __import__("os").environ["PATH"], "HOME": str(tmp_path)}

    # timestamp-only → không commit
    (a / "matches.json").write_text(j(updated_at="t1", results=[1]), encoding="utf-8")
    r = subprocess.run(["bash", "scripts/commit_data.sh"], cwd=a, env=env, capture_output=True, text=True)
    assert r.returncode == 0 and "No meaningful" in r.stdout
    assert sh(a, "git", "rev-list", "--count", "HEAD").strip() == "1"

    # a push dữ liệu thật; b (đã lỗi thời) push channels.json → phải resync + thành công
    (a / "matches.json").write_text(j(updated_at="t2", results=[2]), encoding="utf-8")
    assert subprocess.run(["bash", "scripts/commit_data.sh"], cwd=a, env=env).returncode == 0
    (b / "channels.json").write_text(j(updated_at="t3", streams=[1]), encoding="utf-8")
    r = subprocess.run(["bash", "scripts/commit_data.sh"], cwd=b, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "push failed" in r.stdout  # đã đi qua nhánh retry thật
    final = tmp_path / "final"
    sh(tmp_path, "git", "clone", "-q", str(remote), str(final))
    assert json.loads((final / "matches.json").read_text())["results"] == [2]
    assert (final / "channels.json").is_file()

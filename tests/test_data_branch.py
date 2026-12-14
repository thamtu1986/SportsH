"""publish_data.sh / pull_data.sh chạy trên remote bare thật — offline."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ("data_changed.py", "publish_data.sh", "pull_data.sh")


def sh(cwd, *a, check=True, env=None):
    return subprocess.run(a, cwd=cwd, check=check, capture_output=True, encoding="utf-8", errors="replace", env=env)


def j(**kw):
    return json.dumps(kw)


def make_env(tmp_path):
    remote = tmp_path / "remote.git"
    sh(tmp_path, "git", "init", "-q", "--bare", "-b", "main", str(remote))
    seed = tmp_path / "work"
    sh(tmp_path, "git", "clone", "-q", str(remote), str(seed))
    sh(seed, "git", "config", "user.name", "t")
    sh(seed, "git", "config", "user.email", "t@t")
    (seed / "scripts").mkdir()
    for n in SCRIPTS:
        (seed / "scripts" / n).write_text((ROOT / "scripts" / n).read_text(encoding="utf-8"), encoding="utf-8")
    (seed / "index.html").write_text("<html>", encoding="utf-8")
    sh(seed, "git", "add", "-A")
    sh(seed, "git", "commit", "-qm", "code")
    sh(seed, "git", "push", "-q", "origin", "HEAD:main")
    tools_bin = str(ROOT / ".tools" / "bin")
    cur_path = os.environ.get("PATH", "")
    merged_path = tools_bin if not cur_path else f"{tools_bin}{os.pathsep}{cur_path}"
    env = {**os.environ, "PATH": merged_path, "GITHUB_OUTPUT": str(tmp_path / "out.txt"), "HOME": str(tmp_path), "DEPLOY_HEARTBEAT": "0"}
    return remote, seed, env


def publish(seed, env):
    Path(env["GITHUB_OUTPUT"]).write_text("", encoding="utf-8")
    r = sh(seed, "bash", "scripts/publish_data.sh", check=False, env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    return Path(env["GITHUB_OUTPUT"]).read_text(encoding="utf-8").strip()


def remote_show(remote, path):
    r = sh(remote, "git", "show", f"data:{path}", check=False)
    return r.stdout if r.returncode == 0 else None


def test_publish_flow(tmp_path):
    remote, work, env = make_env(tmp_path)
    main_before = sh(remote, "git", "rev-parse", "main").stdout

    # 1) nhánh data chưa có → tạo mới
    (work / "matches.json").write_text(j(updated_at="t0", results=[1]), encoding="utf-8")
    (work / "channels.json").write_text(j(updated_at="t0", streams=[1]), encoding="utf-8")
    assert publish(work, env) == "changed=true"
    assert json.loads(remote_show(remote, "matches.json"))["results"] == [1]

    # 2) chỉ khác timestamp → không publish
    (work / "matches.json").write_text(j(updated_at="t1", results=[1]), encoding="utf-8")
    (work / "channels.json").write_text(j(updated_at="t1", streams=[1]), encoding="utf-8")
    assert publish(work, env) == "changed=false"
    assert json.loads(remote_show(remote, "matches.json"))["updated_at"] == "t0"

    # 3) matches đổi thật, channels chỉ đổi timestamp → matches mới, channels giữ nguyên bản cũ
    (work / "matches.json").write_text(j(updated_at="t2", results=[2]), encoding="utf-8")
    (work / "channels.json").write_text(j(updated_at="t2", streams=[1]), encoding="utf-8")
    assert publish(work, env) == "changed=true"
    assert json.loads(remote_show(remote, "matches.json"))["results"] == [2]
    assert json.loads(remote_show(remote, "channels.json"))["updated_at"] == "t0"

    # 4) lịch sử data luôn 1 commit; main không bị đụng
    assert sh(remote, "git", "rev-list", "--count", "data").stdout.strip() == "1"
    assert sh(remote, "git", "rev-parse", "main").stdout == main_before
    assert remote_show(remote, "index.html") is None

    # 5) scores.json: file mới → deploy; sau đó *_fetched_at đổi thì PHẢI publish (điều khiển quota)
    #    nhưng KHÔNG cần deploy lại Pages vì nội dung hiển thị không đổi
    (work / "scores.json").write_text(j(updated_at="a", live_fetched_at="x", items=[]), encoding="utf-8")
    assert publish(work, env) == "changed=true"
    (work / "scores.json").write_text(j(updated_at="b", live_fetched_at="y", items=[]), encoding="utf-8")
    assert publish(work, env) == "changed=false"
    assert json.loads(remote_show(remote, "scores.json"))["live_fetched_at"] == "y"
    # ...nhưng items đổi thì deploy
    (work / "scores.json").write_text(j(updated_at="c", live_fetched_at="z", items=[1]), encoding="utf-8")
    assert publish(work, env) == "changed=true"


def test_volatile_only_publishes_but_does_not_deploy(tmp_path):
    remote, work, env = make_env(tmp_path)
    row = {"id": 1, "views_count": 1, "last_synced": "s0", "home_score": 0}
    (work / "matches.json").write_text(j(updated_at="t0", results=[row]), encoding="utf-8")
    assert publish(work, env) == "changed=true"

    # chỉ views_count / last_synced đổi: data branch được cập nhật, nhưng không deploy
    row2 = {**row, "views_count": 50, "last_synced": "s1"}
    (work / "matches.json").write_text(j(updated_at="t1", results=[row2]), encoding="utf-8")
    assert publish(work, env) == "changed=false"
    assert json.loads(remote_show(remote, "matches.json"))["results"][0]["views_count"] == 50

    # tỷ số đổi thật → deploy
    row3 = {**row2, "home_score": 1}
    (work / "matches.json").write_text(j(updated_at="t2", results=[row3]), encoding="utf-8")
    assert publish(work, env) == "changed=true"


def test_heartbeat_forces_deploy(tmp_path):
    remote, work, env = make_env(tmp_path)
    (work / "matches.json").write_text(j(updated_at="t0", results=[{"id": 1, "views_count": 1}]), encoding="utf-8")
    assert publish(work, env) == "changed=true"
    (work / "matches.json").write_text(j(updated_at="t1", results=[{"id": 1, "views_count": 2}]), encoding="utf-8")
    # giả lập phút UTC = 03 khi DEPLOY_HEARTBEAT=1
    env2 = {**env, "DEPLOY_HEARTBEAT": "1", "SPORTSH_UTC_MINUTE": "3"}
    assert publish(work, env2) == "changed=true"


def test_pull_data(tmp_path):
    remote, work, env = make_env(tmp_path)
    # chưa có nhánh data: không tạo file rỗng, không lỗi
    r = sh(work, "bash", "scripts/pull_data.sh", env=env)
    assert r.returncode == 0 and not (work / "matches.json").exists()

    (work / "matches.json").write_text(j(updated_at="t0", results=[7]), encoding="utf-8")
    publish(work, env)
    (work / "matches.json").unlink()
    sh(work, "bash", "scripts/pull_data.sh", env=env)
    assert json.loads((work / "matches.json").read_text())["results"] == [7]
    assert not (work / "channels.json").exists()  # file chưa có trên data → không tạo file rỗng

"""mvPickOptions() trong index.html chạy bằng Node: ô MultiView ưu tiên trận khác nhau."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

HTML = (Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="cần Node.js")


def _extract(name: str) -> str:
    i = HTML.index(f"function {name}(")
    depth, k = 0, HTML.index("{", i)
    while True:
        c = HTML[k]
        depth += c == "{"
        depth -= c == "}"
        k += 1
        if depth == 0:
            return HTML[i:k]


def pick(fx_list, prev, n):
    src = _extract("mvPickOptions") + "\nconst a = JSON.parse(process.argv[1]);" \
        "\nconst opts = a.fx.map((f, i) => ({ fx: f, i }));" \
        "\nconsole.log(JSON.stringify(mvPickOptions(opts, a.prev, a.n, (o) => o.fx)));"
    r = subprocess.run(["node", "-e", src, json.dumps({"fx": fx_list, "prev": prev, "n": n})], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def test_six_cells_prefer_six_different_fixtures():
    # 3 luồng trận A, 3 luồng trận B, rồi C, D, E, F mỗi trận một luồng
    fx = ["A", "A", "A", "B", "B", "B", "C", "D", "E", "F"]
    picks = pick(fx, [None] * 6, 6)
    assert len({fx[k] for k in picks}) == 6 and len(set(picks)) == 6


def test_falls_back_to_other_streams_when_few_fixtures():
    fx = ["A", "A", "B", "B", "B"]
    picks = pick(fx, [None] * 4, 4)
    assert len(set(picks)) == 4 and {fx[k] for k in picks} == {"A", "B"}


def test_keeps_existing_cells_and_avoids_their_fixture():
    fx = ["A", "A", "B", "C"]
    picks = pick(fx, [0, None, None], 3)
    assert picks[0] == 0 and sorted(fx[k] for k in picks) == ["A", "B", "C"]


def test_low_priority_source_picked_last():
    src = _extract("mvPickOptions") + "\nconst opts = [{fx:'A',low:true},{fx:'A',low:false},{fx:'B',low:true}];" \
        "\nconsole.log(JSON.stringify(mvPickOptions(opts, [null,null,null], 3, (o) => o.fx, (o) => o.low)));"
    r = subprocess.run(["node", "-e", src], capture_output=True, text=True, check=True)
    picks = json.loads(r.stdout)
    assert picks == [1, 2, 0]  # luồng tốt trước; hết thì trận khác (nguồn kém) trước luồng trùng trận


def test_proxy_filled_and_lowprio_wired():
    assert 'const XOICHE_PROXY = "https://xoiche-proxy.thamtulungdanh1986.workers.dev"' in HTML
    assert "mvIsLowPrio);" in HTML


def test_failover_wired():
    assert "if (mvFailover(i)) return;" in HTML
    assert "mvMarkGood(mvOpts[st.opt]);" in HTML
    assert "sportsh.mvbad" in HTML

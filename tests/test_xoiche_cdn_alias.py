"""v2.3.97: host CDN Xoiche (cdnfastter→cdnfaster) và link trang trận /truc-tiep/<slug> — chạy JS thật bằng Node."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "index.html").read_text(encoding="utf-8")

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="cần Node.js")


def _extract(name: str) -> str:
    i = HTML.index(f"function {name}(")
    depth, j = 0, HTML.index("{", i)
    k = j
    while True:
        c = HTML[k]
        depth += c == "{"
        depth -= c == "}"
        k += 1
        if depth == 0:
            return HTML[i:k]


def run(src: str, arg) -> object:
    r = subprocess.run(["node", "-e", src, json.dumps(arg)], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def test_alias_cdn_host():
    src = _extract("aliasCdnHost") + "\nconsole.log(JSON.stringify(JSON.parse(process.argv[1]).map(aliasCdnHost)));"
    out = run(src, [
        "https://livecdn321.cdnfastter.xyz/live/live_062e5de010/index.m3u8?token=a&expires=1",
        "https://livecdn321.cdnfaster.xyz/live/x/index.m3u8",
        "https://cdnfastter.xyz.evil.com/a.m3u8",
        "https://khogalive.b-cdn.net/a.m3u8",
        "",
    ])
    assert out[0].startswith("https://livecdn321.cdnfaster.xyz/live/live_062e5de010/index.m3u8?token=a&expires=1")
    assert out[1] == "https://livecdn321.cdnfaster.xyz/live/x/index.m3u8"
    assert out[2] == "https://cdnfastter.xyz.evil.com/a.m3u8"  # không đụng host lạ
    assert out[3] == "https://khogalive.b-cdn.net/a.m3u8" and out[4] == ""


def test_next_cdn_host_tries_old_spelling_once():
    html_fn = _extract("nextCdnHost")
    src = "const allMatches = [];\n" + html_fn + """
const u = "https://livecdn321.cdnfaster.xyz/live/a/index.m3u8?t=1";
const tried = new Set(["livecdn321.cdnfaster.xyz"]);
const a = nextCdnHost(u, tried);
tried.add(new URL(a).hostname);
console.log(JSON.stringify([a, nextCdnHost(a, tried)]));"""
    a, b = run(src, None)
    assert a.startswith("https://livecdn321.cdnfastter.xyz/live/a/index.m3u8")
    assert b == ""


def test_xoiche_origin_uses_slug_page():
    seg = HTML[HTML.index('if (src === "xoiche") {'):]
    seg = seg[:seg.index("return null;")]
    assert '"https://xoiche.live/truc-tiep/"' in seg and '"https://xoiche.live/match/' not in seg

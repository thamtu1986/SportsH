"""validateStreamUrl() trong index.html chạy thật bằng Node — chặn host nội bộ / IPv6 literal."""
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


def validate_many(urls):
    src = _extract("isPrivateOrLiteralHost") + "\n" + _extract("validateStreamUrl") + \
        "\nconst urls = JSON.parse(process.argv[1]);" \
        "\nconsole.log(JSON.stringify(urls.map(u => validateStreamUrl(u))));"
    r = subprocess.run(["node", "-e", src, json.dumps(urls)], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


GOOD = ["https://cdn.example.com/live/a.m3u8", "https://cdn.example.com/a.m3u8?token=abc&e=1",
        "https://172.32.0.1/a.m3u8", "https://8.8.8.8/a.m3u8",
        # proxy của Hội Quán: hợp lệ khi link m3u8 bên trong hợp lệ
        "https://streamgate.101livestream.com/api/proxy?url=https%3A%2F%2Flivecdn321.cdnfastter.xyz%2Flive%2Fa%2Findex.m3u8%3Ftoken%3Dx"]
BAD = [
    "https://streamgate.101livestream.com/api/proxy?url=https%3A%2F%2Fcdn.example.com%2Fa.mp4",   # proxy nhưng link trong sai đuôi
    "https://streamgate.101livestream.com/api/proxy?url=https%3A%2F%2F127.0.0.1%2Fa.m3u8",        # proxy tới host nội bộ
    "https://streamgate.101livestream.com/other?url=https%3A%2F%2Fcdn.example.com%2Fa.m3u8",      # sai đường dẫn proxy
    "http://cdn.example.com/a.m3u8",            # không HTTPS
    "https://cdn.example.com/a.mp4",            # sai đuôi
    "https://u:p@cdn.example.com/a.m3u8",       # có credential
    "https://localhost/a.m3u8",
    "https://127.0.0.1/a.m3u8", "https://127.5.5.5/a.m3u8",
    "https://10.0.0.1/a.m3u8", "https://192.168.1.1/a.m3u8", "https://172.16.0.1/a.m3u8",
    "https://169.254.169.254/a.m3u8", "https://0.0.0.0/a.m3u8", "https://100.64.0.1/a.m3u8",
    "https://[::1]/a.m3u8",                      # regression: hostname có ngoặc vuông
    "https://[fd00::1]/a.m3u8", "https://[fe80::1]/a.m3u8", "https://[::ffff:10.0.0.1]/a.m3u8",
    "https://printer.local/a.m3u8",
    "", "not a url",
]


def test_good_urls_pass():
    out = validate_many(GOOD)
    assert all(out), dict(zip(GOOD, out))


def test_bad_urls_rejected():
    out = validate_many(BAD)
    assert not any(out), {u: o for u, o in zip(BAD, out) if o}


def test_dead_allowlist_removed():
    assert "STREAM_HOST_STRICT" not in HTML and "STREAM_HOST_ALLOW" not in HTML


def test_real_logo_drops_twemoji_placeholder():
    src = _extract("realLogo") + """
const L = JSON.parse(process.argv[1]);
console.log(JSON.stringify(L.map(realLogo)));"""
    urls = ["https://cdn.jsdelivr.net/gh/twitter/twemoji@14.0.2/assets/72x72/26bd.png",
            "https://d1c0s7hi3ugzoc.cloudfront.net/teams/arsenal-19", "", None]
    r = subprocess.run(["node", "-e", src, json.dumps(urls)], capture_output=True, text=True, check=True)
    assert json.loads(r.stdout) == ["", urls[1], "", ""]


def test_no_logo_fallback_uses_sport_icon_not_initials():
    assert "const initials" not in HTML
    assert 'team-avatar sport' in HTML and "sportIco" in HTML


def test_via_hoiquan_proxy_wraps_only_cdnfastter():
    src = _extract("viaHoiquanProxy") + "\nconst urls = JSON.parse(process.argv[1]);" \
        "\nconsole.log(JSON.stringify(urls.map(u => viaHoiquanProxy(u))));"
    real = "https://livecdn321.cdnfastter.xyz/live/live_a/index.m3u8?token=t-k_1&expires=1"
    proxied = "https://streamgate.101livestream.com/api/proxy?url=" + "https%3A%2F%2Flivecdn321.cdnfastter.xyz%2Flive%2Flive_a%2Findex.m3u8%3Ftoken%3Dt-k_1%26expires%3D1"
    other = "https://cdn.example.com/a.m3u8"
    r = subprocess.run(["node", "-e", src, json.dumps([real, proxied, other, "", "not a url"])], capture_output=True, text=True, check=True)
    assert json.loads(r.stdout) == [proxied, proxied, other, "", "not a url"]

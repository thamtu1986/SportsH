"""Hồi quy cho ca «thiếu trận / gán sai có link – NO LINK» (Ném Biên, Vua Sân Cỏ) quan sát ngày 18/12/2026."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from sportsh_lib import (  # noqa: E402
    _PLACEHOLDER_STREAM_RX,
    _same_fixture,
    find_hls_urls,
    is_placeholder_stream,
    norm_team_key,
    team_names_compatible,
)

HTML = (ROOT / "index.html").read_text(encoding="utf-8")
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="cần Node.js")


# --- 1. chữ đ/Đ -------------------------------------------------------------------------------------------------

def test_d_stroke_is_folded_like_d():
    assert norm_team_key("Lâm Đồng") == norm_team_key("Lam Dong") == "lam dong"
    assert norm_team_key("Đồng Tháp") == "dong thap"
    assert team_names_compatible("Lâm Đồng", "Lam Dong")


def test_duc_is_germany_not_australia():
    # trước đây "Đức" → "uc" → bảng COUNTRY_ALIAS đổi thành "australia" (trùng "Úc")
    assert norm_team_key("Đức") == "germany"
    assert norm_team_key("Úc") == "australia"
    assert not team_names_compatible("Đức", "Úc")
    assert team_names_compatible("Đức U17", "Germany U17")


def test_cross_source_fixture_with_and_without_diacritics_is_one_match():
    cola = {"home": "Lâm Đồng", "away": "Thái Nguyên", "start_time": "2026-12-18T08:30:00Z"}
    vsc = {"home": "Lam Dong", "away": "Thai Nguyen", "start_time": "2026-12-18T08:30:00Z"}
    assert _same_fixture(cola, vsc, 36)


def test_js_normalizer_folds_d_stroke():
    assert 'replace(/đ/g, "d").normalize("NFD")' in HTML


@needs_node
def test_js_normScoreKey_matches_python():
    i = HTML.index("function normScoreKey(")
    depth, j = 0, HTML.index("{", i)
    k = j
    while True:
        depth += HTML[k] == "{"
        depth -= HTML[k] == "}"
        k += 1
        if depth == 0:
            break
    ali = re.search(r"const COUNTRY_ALIAS = \{.*?\};", HTML, re.S).group(0)
    src = (ali + "\nconst TEAM_SUFFIX_RX = /^(u\\d{2}|w|nu|women|olympic)$/;\nconst _normMemo = new Map();\n"
           + HTML[HTML.index("function aliasCountry("):HTML.index("function normScoreKey(")]
           + HTML[i:k] + "\nconsole.log(JSON.stringify(JSON.parse(process.argv[1]).map(normScoreKey)));")
    names = ["Lâm Đồng", "Đồng Tháp", "Đức", "Úc", "Đức U17", "Hà Nội FC", "Yangon Utd"]
    out = json.loads(subprocess.run(["node", "-e", src, json.dumps(names)], capture_output=True, text=True, check=True).stdout)
    assert out == [norm_team_key(n) for n in names]


# --- 2. luồng "chờ / đang kết nối lại" không phải trận -----------------------------------------------------------

RECONNECT = "https://load.nembientv.com/nembientv_reconnect_blue_hls/index.m3u8"
REAL = "https://edge.redoboj.cyou/hls/2139000/index.m3u8?t=abc"


def test_reconnect_stream_is_placeholder():
    assert is_placeholder_stream(RECONNECT)
    assert find_hls_urls({"a": RECONNECT}) == []
    assert find_hls_urls({"a": RECONNECT, "b": REAL}) == [REAL]


def test_existing_wait_stream_still_placeholder():
    assert is_placeholder_stream("https://live.nembientv.com/nembien_tv_wait_hls/index.m3u8")
    assert not is_placeholder_stream("https://wncdnhls-global.losartang.org/live/vsc-channel-5.m3u8")


def test_js_and_python_placeholder_patterns_identical():
    m = re.search(r'if \(/(.+?)/i\.test\(s\)\) return "";', HTML)
    assert m
    assert m.group(1).replace("\\/", "/") == _PLACEHOLDER_STREAM_RX.pattern


@needs_node
def test_client_rejects_reconnect_stream():
    i = HTML.index("function validateStreamUrl(")
    depth, j = 0, HTML.index("{", i)
    k = j
    while True:
        depth += HTML[k] == "{"
        depth -= HTML[k] == "}"
        k += 1
        if depth == 0:
            break
    host = HTML[HTML.index("function isPrivateOrLiteralHost("):i]
    src = host + HTML[i:k] + "\nconsole.log(JSON.stringify(JSON.parse(process.argv[1]).map(validateStreamUrl)));"
    out = json.loads(subprocess.run(["node", "-e", src, json.dumps([RECONNECT, REAL])], capture_output=True, text=True, check=True).stdout)
    assert out == ["", REAL]


# --- 3. trận «scheduled» đã quá giờ không được bị lọc mất -----------------------------------------------------

def test_client_filter_keeps_started_scheduled_rows_for_soft_window():
    # classify() coi nguồn phụ không cờ live là LIVE tới softLiveMaxMin; bộ lọc phải dùng cùng khung (trước đây cứng 0.5 giờ)
    assert 'if (st === "scheduled") return diffH >= -36 && diffH <= 0.5;' not in HTML
    assert 'diffH <= Math.max(0.5, softLiveMaxMin(m) / 60)' in HTML

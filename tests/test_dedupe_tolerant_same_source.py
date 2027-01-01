import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="cần node")

JS = """
const M = (src, home, away, start, blv, url, league) => ({
  _source: src, home_team_name: home, away_team_name: away, start_time: start, sport_slug: "football", tournament_name: league || "x",
  status: "live", commentators: url ? [{name: blv, stream_url: url}] : [], primary_stream_url: url || "",
});
const U = (n) => "https://cdn.example.com/live/" + n + "/index.m3u8";
const out = {};
const run = (name, list) => {
  const r = dedupeExternalMatches(list);
  out[name] = { cards: r.length, streams: r.map((m) => getStreams(m).length) };
};
// Bangladesh: tên đội viết khác, giải khác, cùng BLV, link khác
run("bangladesh", [
  M("gavang", "Bangladesh Police Club", "Bashundara Kings", "2027-01-01T08:30:00Z", "A Long", U(1), "Premier League"),
  M("gavang", "Bangladesh Police Club", "Bashundhara Kings", "2027-01-01T08:30:00Z", "A Long", U(2), "VĐQG Bangladesh"),
]);
// Macarthur FC / FC Macarthur, lệch 1 phút, hai BLV khác nhau → một thẻ, giữ cả hai luồng
run("macarthur", [
  M("gavang", "Western Sydney Wanderers FC", "Macarthur FC", "2027-01-01T08:00:00Z", "Gà Ô Long", U(3)),
  M("gavang", "Western Sydney Wanderers FC", "FC Macarthur", "2027-01-01T08:01:00Z", "Cris", U(4)),
]);
// trùng tuyệt đối nhưng BLV khác → một thẻ và vẫn giữ cả hai luồng
run("exact", [
  M("cola", "Arsenal", "Chelsea", "2027-01-01T08:00:00Z", "B1", U(5)),
  M("cola", "Arsenal", "Chelsea", "2027-01-01T08:00:00Z", "B2", U(6)),
]);
// khác nguồn → không gộp ở bước này
run("cross_source", [
  M("gavang", "Arsenal", "Chelsea", "2027-01-01T08:00:00Z", "B1", U(7)),
  M("cola", "Arsenal", "Chelsea", "2027-01-01T08:00:00Z", "B2", U(8)),
]);
// cùng nguồn, khác cặp đội → hai thẻ
run("different_teams", [
  M("gavang", "Arsenal", "Chelsea", "2027-01-01T08:00:00Z", "B1", U(9)),
  M("gavang", "Juventus", "Napoli", "2027-01-01T08:00:00Z", "B2", U(10)),
]);
// cùng cặp đội nhưng cách nhau 2 giờ (lượt đi/về) → hai thẻ
run("two_hours_apart", [
  M("gavang", "Arsenal", "Chelsea", "2027-01-01T08:00:00Z", "B1", U(11)),
  M("gavang", "Arsenal", "Chelsea", "2027-01-01T10:00:00Z", "B2", U(12)),
]);
// SOOP Bida giữ nguyên quy tắc chặt
run("bida", [
  M("soop_bida", "Player A", "Player B", "2027-01-01T08:00:00Z", "S1", U(13)),
  M("soop_bida", "Player A", "Player B", "2027-01-01T08:05:00Z", "S2", U(14)),
]);
out;
"""


def _run():
    r = subprocess.run(
        ["node", str(ROOT / "tests" / "js" / "client_harness.js"), str(ROOT / "index.html"), "(() => {" + JS.replace("out;\n", "return out;") + "})()"],
        capture_output=True, text=True, check=True, timeout=60,
    )
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_same_source_variants_merge_and_keep_streams():
    out = _run()
    assert out["bangladesh"] == {"cards": 1, "streams": [2]}
    assert out["macarthur"] == {"cards": 1, "streams": [2]}
    assert out["exact"] == {"cards": 1, "streams": [2]}


def test_no_false_merges():
    out = _run()
    assert out["cross_source"]["cards"] == 2
    assert out["different_teams"]["cards"] == 2
    assert out["two_hours_apart"]["cards"] == 2
    assert out["bida"]["cards"] == 2

import re
from pathlib import Path

FC = (Path(__file__).resolve().parent.parent / "scripts" / "fetch_channels.py").read_text(encoding="utf-8")


def _source_from_group():
    m = re.search(r"def source_from_group\(group, name=\"\"\):.*?(?=\n\S)", FC, re.S)
    ns = {}
    exec(m.group(0), ns)
    return ns["source_from_group"]


def test_kho_ga_group_is_its_own_source():
    f = _source_from_group()
    assert f("Khô Gà", "BLV Khô Cay") == "khoga"
    assert f("KHO GA TV", "x") == "khoga"
    assert f("Gà Vàng", "Gà Siêu Kiêu") == "gavang"
    assert f("Cola", "BLV PEPSI") == "cola"

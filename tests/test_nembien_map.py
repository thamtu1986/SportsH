"""Map sport token từ API Ném Biên."""
SPORT_MAP = {
    "football": "football", "soccer": "football", "bongda": "football",
    "volleyball": "volleyball", "bongchuyen": "volleyball",
    "basketball": "basketball", "bongro": "basketball",
    "bia": "snooker", "billiard": "snooker", "billiards": "snooker", "pool": "snooker",
    "esport": "esports", "esports": "esports", "game": "esports",
    "tennis": "tennis",
}

def map_sport(raw: str) -> str:
    raw = (raw or "").strip().lower()
    if raw in SPORT_MAP:
        return SPORT_MAP[raw]
    if raw and len(raw) <= 24 and raw.replace("_", "").replace("-", "").isalnum():
        return raw
    return "football" if not raw else "other"

def test_nembien_sports():
    assert map_sport("volleyball") == "volleyball"
    assert map_sport("football") == "football"
    assert map_sport("bia") == "snooker"
    assert map_sport("esports") == "esports"

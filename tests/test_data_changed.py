"""Tests for scripts/data_changed.py — offline."""
from __future__ import annotations

import json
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

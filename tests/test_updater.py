"""Tests for DeskSync self-updater."""

import io
import json
from unittest.mock import patch

from src.updater import check_for_updates, parse_version


def test_parse_version():
    assert parse_version("v1.2.3") == (1, 2, 3)
    assert parse_version("1.0.0") == (1, 0, 0)
    assert parse_version("v1.10.2") > parse_version("v1.2.9")


def test_check_for_updates_up_to_date():
    payload = json.dumps({"tag_name": "v1.1.0", "assets": []}).encode("utf-8")
    with patch("urllib.request.urlopen", return_value=io.BytesIO(payload)):
        assert check_for_updates(current_version="1.1.0") is None


def test_check_for_updates_available_prefers_zip():
    payload = json.dumps({
        "tag_name": "v2.0.0",
        "html_url": "https://github.com/example/releases/v2.0.0",
        "assets": [
            {"name": "DeskSync.exe", "browser_download_url": "https://example.com/DeskSync.exe"},
            {"name": "DeskSync-v2.0.0-Windows.zip", "browser_download_url": "https://example.com/DeskSync.zip"},
        ],
    }).encode("utf-8")
    with patch("urllib.request.urlopen", return_value=io.BytesIO(payload)):
        res = check_for_updates(current_version="1.1.0")
        assert res is not None
        assert res["version"] == "v2.0.0"
        assert res["name"] == "DeskSync-v2.0.0-Windows.zip"
        assert res["url"] == "https://example.com/DeskSync.zip"

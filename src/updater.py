"""Self-update helper for DeskSync using GitHub Releases."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from typing import Callable, Optional

APP_VERSION = "1.1.0"
GITHUB_REPO = "Yrmandan/ambient-light-sync-for-bluetooth-rgb"
LATEST_RELEASE_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"


def parse_version(tag: str) -> tuple[int, ...]:
    """Parse a semantic version tag like 'v1.2.3' into a tuple of ints."""
    nums = re.findall(r"\d+", str(tag))
    return tuple(int(n) for n in nums) if nums else (0,)


def check_for_updates(current_version: str = APP_VERSION, timeout: float = 8.0) -> Optional[dict[str, str]]:
    """Query GitHub Releases for a newer version than current_version.

    Returns:
        Dict with 'version', 'name', 'url', 'html_url' if an update is available, else None.
    """
    req = urllib.request.Request(
        LATEST_RELEASE_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"DeskSync/{current_version}",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    latest_tag = str(data.get("tag_name", "")).strip()
    if parse_version(latest_tag) <= parse_version(current_version):
        return None

    assets = data.get("assets", [])
    chosen = None
    for asset in assets:
        name = str(asset.get("name", ""))
        if name.lower().endswith(".zip"):
            chosen = asset
            break
    if chosen is None:
        for asset in assets:
            name = str(asset.get("name", ""))
            if name.lower().endswith(".exe"):
                chosen = asset
                break

    if chosen is None:
        return None

    return {
        "version": latest_tag,
        "name": str(chosen.get("name", "")),
        "url": str(chosen.get("browser_download_url", "")),
        "html_url": str(data.get("html_url", "")),
    }


def download_and_apply_update(
    asset_url: str,
    asset_name: str,
    on_ready_to_exit: Callable[[], None],
    timeout: float = 60.0,
) -> None:
    """Download the release asset and launch a detached updater script to replace and restart DeskSync."""
    if not getattr(sys, "frozen", False):
        raise RuntimeError("Self-update only applies to packaged DeskSync.exe builds.")

    tmp_dir = tempfile.mkdtemp(prefix="desksync_update_")
    download_path = os.path.join(tmp_dir, asset_name)

    req = urllib.request.Request(asset_url, headers={"User-Agent": f"DeskSync/{APP_VERSION}"})
    with urllib.request.urlopen(req, timeout=timeout) as resp, open(download_path, "wb") as out_file:
        shutil.copyfileobj(resp, out_file)

    exe_path = sys.executable
    app_dir = os.path.dirname(exe_path)
    exe_name = os.path.basename(exe_path)
    bat_path = os.path.join(tmp_dir, "apply_update.bat")

    if asset_name.lower().endswith(".zip"):
        extract_dir = os.path.join(tmp_dir, "extracted")
        with zipfile.ZipFile(download_path, "r") as zf:
            zf.extractall(extract_dir)

        source_dir = extract_dir
        for root, _, files in os.walk(extract_dir):
            if exe_name in files or "DeskSync.exe" in files:
                source_dir = root
                break

        script = (
            "@echo off\r\n"
            "timeout /t 2 /nobreak >nul\r\n"
            f'xcopy /E /Y /I "{source_dir}\\*" "{app_dir}\\" >nul\r\n'
            f'start "" "{exe_path}"\r\n'
            f'rmdir /S /Q "{tmp_dir}" >nul 2>&1\r\n'
        )
    else:
        script = (
            "@echo off\r\n"
            "timeout /t 2 /nobreak >nul\r\n"
            f'copy /Y "{download_path}" "{exe_path}" >nul\r\n'
            f'start "" "{exe_path}"\r\n'
            f'rmdir /S /Q "{tmp_dir}" >nul 2>&1\r\n'
        )

    with open(bat_path, "w", encoding="utf-8") as f:
        f.write(script)

    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen(
        ["cmd.exe", "/c", bat_path],
        creationflags=creation_flags,
        close_fds=True,
    )
    on_ready_to_exit()

"""Update Game Preview in place from the repository's GitHub Releases.

How it works, for a packaged build (GamePreview.exe):

1. ``fetch_latest_release`` reads the newest GitHub Release of the update repo.
2. ``select_asset`` picks its ``GamePreview-windows.zip`` (built by the release
   workflow), and ``download_asset`` downloads it, checking the SHA-256 digest
   GitHub publishes for the file when there is one.
3. ``extract_update`` unpacks it into a temporary folder.
4. ``start_update`` writes a small helper script and starts it. The helper
   waits for Game Preview to close, copies the new files over the install
   folder and starts the new version. Settings live in %LOCALAPPDATA%, so
   they are kept.

This module has no Qt dependency so it can be tested anywhere.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from typing import Any, Callable

DEFAULT_UPDATE_REPO = "Seriarch/game-preview"
ASSET_NAME = "GamePreview-windows.zip"
EXE_NAME = "GamePreview.exe"
USER_AGENT = "game-preview-updater"

_REPO_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
# Hosts a release download may come from: the API, and where GitHub redirects downloads.
_ALLOWED_DOWNLOAD_HOSTS = ("api.github.com", "github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com")


class UpdateError(RuntimeError):
    pass


def get_update_repo(cfg: dict | None = None) -> str:
    """The ``owner/repo`` whose releases are checked (SystemSettings.update_repo)."""
    if cfg is None:
        from game_preview.config import load_config

        cfg = load_config()
    repo = str(cfg.get("SystemSettings", {}).get("update_repo", "") or "").strip()
    return repo if _REPO_PATTERN.match(repo) else DEFAULT_UPDATE_REPO


def releases_api_url(repo: str) -> str:
    return f"https://api.github.com/repos/{repo}/releases/latest"


def releases_page_url(repo: str) -> str:
    return f"https://github.com/{repo}/releases"


def parse_version(tag: str) -> tuple[int, ...]:
    """Turn ``v1.2.3`` or ``1.2.3`` into ``(1, 2, 3)``; unparseable tags give ``()``."""
    clean = str(tag or "").strip().lstrip("Vv")
    try:
        return tuple(int(part) for part in clean.split("."))
    except ValueError:
        return ()


def is_newer(latest: str, current: str) -> bool:
    latest_t, current_t = parse_version(latest), parse_version(current)
    return bool(latest_t and current_t and latest_t > current_t)


def fetch_latest_release(repo: str, timeout: float = 10.0) -> dict[str, Any]:
    request = urllib.request.Request(
        releases_api_url(repo),
        headers={"Accept": "application/vnd.github+json", "User-Agent": USER_AGENT},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode())


def select_asset(release: dict[str, Any]) -> dict[str, Any] | None:
    for asset in release.get("assets") or []:
        if isinstance(asset, dict) and asset.get("name") == ASSET_NAME:
            return asset
    return None


def _check_download_url(url: str) -> None:
    from urllib.parse import urlparse

    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in _ALLOWED_DOWNLOAD_HOSTS:
        raise UpdateError(f"Refusing to download the update from an unexpected address: {url}")


def expected_sha256(asset: dict[str, Any]) -> str:
    digest = str(asset.get("digest") or "")
    if digest.lower().startswith("sha256:"):
        return digest.split(":", 1)[1].strip().lower()
    return ""


def download_asset(
    asset: dict[str, Any],
    dest_path: str,
    progress: Callable[[int, int], None] | None = None,
    timeout: float = 60.0,
) -> str:
    """Download a release asset to ``dest_path`` and verify its SHA-256 when GitHub gives one."""
    url = str(asset.get("browser_download_url") or "")
    _check_download_url(url)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/octet-stream"})
    hasher = hashlib.sha256()
    total = int(asset.get("size") or 0)
    done = 0
    os.makedirs(os.path.dirname(dest_path) or ".", exist_ok=True)
    with urllib.request.urlopen(request, timeout=timeout) as response, open(dest_path, "wb") as out:
        _check_download_url(response.geturl())
        while True:
            chunk = response.read(1024 * 256)
            if not chunk:
                break
            out.write(chunk)
            hasher.update(chunk)
            done += len(chunk)
            if progress is not None:
                progress(done, total)
    expected = expected_sha256(asset)
    if expected and hasher.hexdigest() != expected:
        os.remove(dest_path)
        raise UpdateError("The downloaded update doesn't match its published checksum, so it wasn't installed.")
    return dest_path


def extract_update(zip_path: str, dest_dir: str) -> str:
    """Unpack the update zip safely and return the folder that holds GamePreview.exe."""
    dest_dir = os.path.abspath(dest_dir)
    with zipfile.ZipFile(zip_path) as archive:
        for member in archive.infolist():
            target = os.path.abspath(os.path.join(dest_dir, member.filename))
            if target != dest_dir and not target.startswith(dest_dir + os.sep):
                raise UpdateError(f"The update contains an unsafe path: {member.filename}")
        archive.extractall(dest_dir)
    for current, _dirs, files in os.walk(dest_dir):
        if EXE_NAME in files:
            return current
    raise UpdateError(f"The update doesn't contain {EXE_NAME}.")


def build_updater_script(pid: int, source_dir: str, target_dir: str, exe_name: str = EXE_NAME) -> str:
    """A Windows batch script that swaps in the new files once the app has closed."""
    for value in (source_dir, target_dir, exe_name):
        if '"' in value or "%" in value or "\n" in value:
            raise UpdateError("Unexpected characters in the update paths.")
    return "\r\n".join(
        [
            "@echo off",
            "setlocal",
            ":wait",
            f'tasklist /FI "PID eq {int(pid)}" 2>NUL | find "{int(pid)}" >NUL',
            "if not errorlevel 1 (",
            "  timeout /t 1 /nobreak >NUL",
            "  goto wait",
            ")",
            # /E copies subfolders; robocopy exit codes below 8 mean success.
            f'robocopy "{source_dir}" "{target_dir}" /E /R:5 /W:1 /NFL /NDL /NJH /NJS >NUL',
            "if errorlevel 8 (",
            f'  echo Game Preview could not copy the update into "{target_dir}". > "%TEMP%\\GamePreviewUpdate.log"',
            "  exit /b 1",
            ")",
            f'start "" "{os.path.join(target_dir, exe_name)}"',
            "exit /b 0",
            "",
        ]
    )


def can_self_update() -> bool:
    """Only a packaged Windows build can replace itself."""
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


def install_dir() -> str:
    return os.path.dirname(os.path.abspath(sys.executable))


def prepare_update(asset: dict[str, Any], progress: Callable[[int, int], None] | None = None) -> str:
    """Download and unpack the update; return the folder with the new files."""
    work_dir = tempfile.mkdtemp(prefix="GamePreviewUpdate-")
    zip_path = download_asset(asset, os.path.join(work_dir, ASSET_NAME), progress=progress)
    return extract_update(zip_path, os.path.join(work_dir, "new"))


def start_update(source_dir: str) -> None:
    """Start the helper that finishes the update after this process exits."""
    if not can_self_update():
        raise UpdateError("Only the packaged GamePreview.exe can update itself.")
    target = install_dir()
    script = build_updater_script(os.getpid(), source_dir, target)
    script_path = os.path.join(os.path.dirname(source_dir), "finish_update.cmd")
    with open(script_path, "w", encoding="utf-8", newline="") as f:
        f.write(script)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(["cmd.exe", "/c", script_path], creationflags=flags, close_fds=True)

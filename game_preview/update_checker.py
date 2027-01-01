"""Background update checks and installs for the GUI.

``UpdateChecker`` reads the latest GitHub Release in a worker thread and emits
``update_available(current_version, latest_version, release)`` when a newer
release exists. Errors are logged and swallowed so startup is never affected;
``check_failed`` carries a plain reason for manual checks.

``UpdateInstaller`` downloads and unpacks a release in a worker thread; the
app then calls ``game_preview.updater.start_update`` and quits.
"""

from __future__ import annotations

import logging
import urllib.error

from PySide6.QtCore import QThread, Signal

from game_preview import updater
from game_preview.version import get_app_version

# Kept for callers that link to the releases page.
GITHUB_RELEASES_PAGE = updater.releases_page_url(updater.DEFAULT_UPDATE_REPO)

_log = logging.getLogger(__name__)


def releases_page() -> str:
    return updater.releases_page_url(updater.get_update_repo())


class UpdateChecker(QThread):
    """Worker thread that checks for a newer GitHub release once."""

    update_available: Signal = Signal(str, str, object)  # (current, latest, release dict)
    up_to_date: Signal = Signal(str)  # current version
    check_failed: Signal = Signal(str)  # reason, for manual checks

    def run(self) -> None:  # noqa: D102
        repo = updater.get_update_repo()
        current = get_app_version()
        try:
            release = updater.fetch_latest_release(repo)
        except urllib.error.HTTPError as e:
            _log.debug("Update check failed with HTTP %s", e.code, exc_info=True)
            if e.code == 404:
                self.check_failed.emit(
                    f"No published release was found for {repo}. Releases are only visible to the app when the "
                    "repository is public and has at least one release."
                )
            else:
                self.check_failed.emit(f"GitHub answered with an error ({e.code}).")
            return
        except Exception:
            _log.debug("Update check failed (network/parse error)", exc_info=True)
            self.check_failed.emit("Couldn't reach GitHub to check for updates.")
            return

        latest = str(release.get("tag_name", "") or "").lstrip("Vv")
        # A release whose build is still being attached isn't offered yet.
        if updater.is_newer(latest, current) and updater.select_asset(release) is not None:
            _log.info("Update available: %s -> %s", current, latest)
            self.update_available.emit(current, latest, release)
        else:
            _log.debug("Update check: up to date (current=%s, latest=%s)", current, latest)
            self.up_to_date.emit(current)


class UpdateInstaller(QThread):
    """Worker thread that downloads and unpacks one release."""

    progress: Signal = Signal(int, int)  # bytes done, total
    ready: Signal = Signal(str)  # folder with the new files
    failed: Signal = Signal(str)

    def __init__(self, release: dict, parent=None) -> None:
        super().__init__(parent)
        self._release = release

    def run(self) -> None:  # noqa: D102
        asset = updater.select_asset(self._release)
        if asset is None:
            self.failed.emit(f"This release has no {updater.ASSET_NAME} to install.")
            return
        try:
            folder = updater.prepare_update(asset, progress=lambda done, total: self.progress.emit(done, total))
        except updater.UpdateError as e:
            self.failed.emit(str(e))
            return
        except Exception as e:
            _log.exception("Update download failed")
            self.failed.emit(f"The update couldn't be downloaded: {e}")
            return
        self.ready.emit(folder)

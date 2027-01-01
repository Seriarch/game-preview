from dataclasses import dataclass
import typing
import ctypes
from ctypes import wintypes
import psutil
import logging

from game_preview.game_profile import GameProfile, watch_targets
from game_preview.win32.title_parse import parse_sandbox_name

@dataclass
class ClientWindow:
    hwnd: int
    pid: int
    title: str
    sandbox_name: typing.Optional[str]

user32 = ctypes.windll.user32
WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

logger = logging.getLogger("game_preview")


def _process_username(proc: psutil.Process) -> str:
    try:
        name = proc.username() or ""
    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
        return ""
    return name.split("\\")[-1].strip().lower()


def match_window_profile(
    process_name: str,
    username: typing.Callable[[], str],
    by_user: dict[str, GameProfile],
    any_user: GameProfile | None,
) -> GameProfile | None:
    """Return the game a window belongs to, or None if it isn't one we preview.

    ``username`` is called lazily, only when the process name matches a game,
    because looking up a process owner is comparatively slow.
    """
    name = (process_name or "").lower()
    if any_user is not None and name == any_user.process_name_lower:
        return any_user
    if not any(profile.process_name_lower == name for profile in by_user.values()):
        return None
    profile = by_user.get(username())
    if profile is not None and profile.process_name_lower == name:
        return profile
    return None


def enumerate_windows(cfg: dict | None = None) -> list[ClientWindow]:
    """List visible top-level windows of the games picked for each account."""
    found_windows = []
    if cfg is None:
        from game_preview.config import load_config

        cfg = load_config()
    by_user, any_user = watch_targets(cfg)
    if not by_user and any_user is None:
        return found_windows

    def enum_windows_proc(hwnd, lParam):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buff = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buff, length + 1)
                title = buff.value

                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))

                try:
                    proc = psutil.Process(pid.value)
                    profile = match_window_profile(proc.name(), lambda: _process_username(proc), by_user, any_user)
                    # Skip windows the game's profile excludes (e.g. a mod loader console).
                    if profile is not None and profile.window_title_allowed(title):
                        found_windows.append(ClientWindow(
                            hwnd=hwnd,
                            pid=pid.value,
                            title=title,
                            sandbox_name=parse_sandbox_name(title)
                        ))
                except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                    pass
        return True

    user32.EnumWindows(WNDENUMPROC(enum_windows_proc), 0)
    return found_windows

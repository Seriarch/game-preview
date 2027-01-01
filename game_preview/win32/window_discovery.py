from dataclasses import dataclass
import typing
import ctypes
from ctypes import wintypes
import psutil
import logging

from game_preview.game_profile import GameProfile, get_active_profile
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

def enumerate_windows(profile: GameProfile | None = None) -> list[ClientWindow]:
    """List visible top-level windows that belong to the active game's process."""
    found_windows = []
    profile = profile or get_active_profile()
    if profile is None:
        return found_windows
    target_process = profile.process_name_lower
    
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
                    if proc.name().lower() == target_process:
                        # Skip windows the profile excludes (e.g. a mod loader console).
                        if not profile.window_title_allowed(title):
                            return True
                            
                        sandbox_name = parse_sandbox_name(title)
                        found_windows.append(ClientWindow(
                            hwnd=hwnd,
                            pid=pid.value,
                            title=title,
                            sandbox_name=sandbox_name
                        ))
                except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                    pass
        return True

    user32.EnumWindows(WNDENUMPROC(enum_windows_proc), 0)
    return found_windows

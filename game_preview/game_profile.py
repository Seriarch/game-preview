"""Game profiles: which Steam game the multibox tool launches, finds and previews.

Nothing about a particular game is built in. Each game is a named profile stored
in ``config.json`` under ``"games"`` (Steam app id, process name, optional exe
path, launch arguments and window-title filters).

Steam accounts come first: each native account can be given its own game
(``game_key`` on the instance), or none, in which case only Steam is started.
``games.active`` is the game watched for windows that don't belong to a
native account (Sandboxie mode).

This module only uses the standard library so it can be imported and tested
on any platform.
"""

from __future__ import annotations

import copy
import ntpath
import os
import re
from dataclasses import asdict, dataclass, field
from typing import Any

NO_GAME_MESSAGE = "No game selected. Add a game in Settings > Game first."

DEFAULT_GAMES_CONFIG: dict[str, Any] = {
    "active": "",
    "profiles": {},
}


class GameProfileError(ValueError):
    pass


@dataclass(frozen=True)
class GameProfile:
    """Everything the app needs to know about one game."""

    key: str
    name: str
    steam_app_id: str
    process_name: str
    # Folder names under ``steamapps/common`` to try before reading the app manifest.
    install_dir_names: tuple[str, ...] = ()
    # Optional path of the game exe inside its install folder, e.g. ``Bin64/Game.exe``.
    exe_relative_path: str = ""
    # Extra arguments passed to the game after ``-applaunch <app id>``.
    launch_args: str = ""
    # Optional: only preview windows whose title contains this text (case-insensitive).
    window_title_contains: str = ""
    # Skip windows whose title contains any of these (case-insensitive), e.g. mod consoles.
    window_title_excludes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def process_name_lower(self) -> str:
        return self.process_name.strip().lower()

    @property
    def watched_process_names(self) -> set[str]:
        """Lower-case process names that belong to one running instance."""
        return {"steam.exe", self.process_name_lower}

    def applaunch_args(self) -> str:
        args = f"-applaunch {self.steam_app_id}"
        extra = (self.launch_args or "").strip()
        return f"{args} {extra}" if extra else args

    def window_title_allowed(self, title: str) -> bool:
        lowered = (title or "").lower()
        for excluded in self.window_title_excludes:
            if excluded and excluded.lower() in lowered:
                return False
        required = (self.window_title_contains or "").strip().lower()
        if required and required not in lowered:
            return False
        return True

    def to_config(self) -> dict[str, Any]:
        data = asdict(self)
        data.pop("key", None)
        data["install_dir_names"] = list(self.install_dir_names)
        data["window_title_excludes"] = list(self.window_title_excludes)
        return data


def _as_str_tuple(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return ()
    return tuple(str(item).strip() for item in value if str(item).strip())


def profile_from_dict(key: str, data: dict[str, Any]) -> GameProfile:
    if not isinstance(data, dict):
        raise GameProfileError(f"Game profile '{key}' must be an object")

    app_id = str(data.get("steam_app_id", "")).strip()
    if not app_id.isdigit():
        raise GameProfileError(f"Game profile '{key}' needs a numeric steam_app_id, got '{app_id}'")

    process_name = str(data.get("process_name", "")).strip()
    if not process_name:
        raise GameProfileError(f"Game profile '{key}' needs a process_name such as 'Game.exe'")
    if not process_name.lower().endswith(".exe"):
        process_name = f"{process_name}.exe"

    name = str(data.get("name", "")).strip() or key
    return GameProfile(
        key=key,
        name=name,
        steam_app_id=app_id,
        process_name=process_name,
        install_dir_names=_as_str_tuple(data.get("install_dir_names")),
        exe_relative_path=str(data.get("exe_relative_path", "") or "").strip(),
        launch_args=str(data.get("launch_args", "") or "").strip(),
        window_title_contains=str(data.get("window_title_contains", "") or "").strip(),
        window_title_excludes=_as_str_tuple(data.get("window_title_excludes")),
    )


def profile_data_from_pick(
    *,
    name: str,
    app_id: str,
    exe_path: str,
    install_dir: str = "",
    launch_args: str = "",
    window_title_contains: str = "",
) -> dict[str, Any]:
    """Build a profile from a game picked in the installed-games list.

    ``exe_path`` may be relative to the install folder (as the exe finder gives
    it) or absolute (as a file browser gives it). The profile keeps the exe's
    file name as the process to watch, and its path inside the install folder
    when it has one, so the right exe is found even in a nested folder.
    """
    exe_path = (exe_path or "").strip().strip('"')
    install_dir = (install_dir or "").strip()
    relative = ""
    if exe_path:
        if os.path.isabs(exe_path) or ntpath.isabs(exe_path):
            if install_dir:
                try:
                    candidate = os.path.relpath(exe_path, install_dir)
                except ValueError:
                    candidate = ""
                if candidate and not candidate.startswith(".."):
                    relative = candidate
        else:
            relative = exe_path
    process_name = ntpath.basename(exe_path.replace("/", "\\")) if exe_path else ""
    folder = ntpath.basename(os.path.normpath(install_dir).replace("/", "\\")) if install_dir else ""
    return {
        "name": (name or "").strip() or folder or process_name,
        "steam_app_id": str(app_id or "").strip(),
        "process_name": process_name,
        "install_dir_names": [folder] if folder else [],
        "exe_relative_path": relative.replace("\\", "/") if relative and relative != process_name else "",
        "launch_args": (launch_args or "").strip(),
        "window_title_contains": (window_title_contains or "").strip(),
        "window_title_excludes": [],
    }


def make_profile_key(name: str, existing: set[str] | None = None) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", (name or "").strip().lower()).strip("-") or "game"
    existing = existing or set()
    key = base
    counter = 2
    while key in existing:
        key = f"{base}-{counter}"
        counter += 1
    return key


def normalize_games_config(games: Any) -> tuple[dict[str, Any], bool]:
    """Return a well-formed ``games`` section with a valid (or empty) active key.

    The second value is True when anything had to be added or fixed.
    """
    changed = False
    if not isinstance(games, dict):
        games = {}
        changed = True
    games = copy.deepcopy(games)

    profiles = games.get("profiles")
    if not isinstance(profiles, dict):
        profiles = {}
        changed = True
    games["profiles"] = profiles

    active = str(games.get("active", "") or "").strip()
    if active not in profiles:
        # Fall back to the first saved game, or to "no game selected".
        active = next(iter(profiles), "")
    if games.get("active") != active:
        changed = True
    games["active"] = active
    return games, changed


def list_profiles(cfg: dict[str, Any]) -> list[GameProfile]:
    games, _ = normalize_games_config(cfg.get("games"))
    result: list[GameProfile] = []
    for key, data in games["profiles"].items():
        try:
            result.append(profile_from_dict(key, data))
        except GameProfileError:
            continue
    return result


def active_profile_from_config(cfg: dict[str, Any]) -> GameProfile | None:
    """Return the active game, or None when no (valid) game is selected."""
    games, _ = normalize_games_config(cfg.get("games"))
    key = games["active"]
    if not key:
        return None
    try:
        return profile_from_dict(key, games["profiles"][key])
    except GameProfileError:
        return None


def watched_process_names(profile: GameProfile | None) -> set[str]:
    """Lower-case process names that belong to one running instance."""
    return profile.watched_process_names if profile else {"steam.exe"}


def profile_for_key(cfg: dict[str, Any], key: str | None) -> GameProfile | None:
    """Return the saved game with this key, or None if it is empty, missing or invalid."""
    key = str(key or "").strip()
    if not key:
        return None
    games, _ = normalize_games_config(cfg.get("games"))
    data = games["profiles"].get(key)
    if data is None:
        return None
    try:
        return profile_from_dict(key, data)
    except GameProfileError:
        return None


def _native_instances(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    native = cfg.get("native_mode")
    if not isinstance(native, dict):
        return []
    rows = native.get("instances")
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def instance_game_key(cfg: dict[str, Any], instance_id: str) -> str:
    target = str(instance_id or "").strip().lower()
    for row in _native_instances(cfg):
        if str(row.get("instance_id", "")).strip().lower() == target:
            return str(row.get("game_key", "") or "").strip()
    return ""


def watch_targets(cfg: dict[str, Any]) -> tuple[dict[str, GameProfile], GameProfile | None]:
    """Which game windows to preview.

    Returns ``(by_user, any_user)``: ``by_user`` maps a native account's Windows
    user name (lower case) to the game picked for that account, and ``any_user``
    is the game watched for every user, or None. ``any_user`` is only used
    outside native mode (Sandboxie), so in native mode each account shows
    only the game picked for it.
    """
    by_user: dict[str, GameProfile] = {}
    for row in _native_instances(cfg):
        username = str(row.get("local_username", "") or "").strip().lower()
        profile = profile_for_key(cfg, row.get("game_key"))
        if username and profile is not None:
            by_user[username] = profile
    mode = str(cfg.get("mode", "") or "").strip().lower()
    any_user = None if mode == "native" else active_profile_from_config(cfg)
    return by_user, any_user


def all_game_process_names(cfg: dict[str, Any]) -> set[str]:
    """Lower-case process names of every saved game."""
    return {profile.process_name_lower for profile in list_profiles(cfg)}


# ---- Convenience wrappers that read/write config.json ----

def get_active_profile() -> GameProfile | None:
    from game_preview.config import load_config

    return active_profile_from_config(load_config())


def require_active_profile() -> GameProfile:
    profile = get_active_profile()
    if profile is None:
        raise GameProfileError(NO_GAME_MESSAGE)
    return profile


def set_active_profile(key: str) -> GameProfile:
    from game_preview.config import load_config, save_config

    cfg = load_config()
    games, _ = normalize_games_config(cfg.get("games"))
    if key not in games["profiles"]:
        raise GameProfileError(f"Unknown game profile: {key}")
    profile = profile_from_dict(key, games["profiles"][key])
    games["active"] = key
    cfg["games"] = games
    save_config(cfg)
    return profile


def remove_profile(key: str) -> None:
    """Delete a saved game and clear it from any account that used it."""
    from game_preview.config import load_config, save_config

    cfg = load_config()
    games, _ = normalize_games_config(cfg.get("games"))
    games["profiles"].pop(key, None)
    games, _ = normalize_games_config(games)
    cfg["games"] = games
    for row in _native_instances(cfg):
        if row.get("game_key") == key:
            row["game_key"] = ""
    save_config(cfg)


def set_instance_game(instance_id: str, key: str | None) -> None:
    """Pick the game one native account launches and previews ("" or None for Steam only)."""
    from game_preview.config import load_config, save_config

    cfg = load_config()
    key = str(key or "").strip()
    if key and profile_for_key(cfg, key) is None:
        raise GameProfileError(f"Unknown game profile: {key}")
    target = str(instance_id or "").strip().lower()
    for row in _native_instances(cfg):
        if str(row.get("instance_id", "")).strip().lower() == target:
            row["game_key"] = key
            save_config(cfg)
            return
    raise GameProfileError(f"Unknown account: {instance_id}")


def set_game_for_all_instances(key: str | None) -> int:
    from game_preview.config import load_config, save_config

    cfg = load_config()
    key = str(key or "").strip()
    if key and profile_for_key(cfg, key) is None:
        raise GameProfileError(f"Unknown game profile: {key}")
    rows = _native_instances(cfg)
    for row in rows:
        row["game_key"] = key
    save_config(cfg)
    return len(rows)


def save_profile(profile: GameProfile, *, make_active: bool = False) -> GameProfile:
    from game_preview.config import load_config, save_config

    # Validate by round-tripping through the parser.
    profile = profile_from_dict(profile.key, profile.to_config())
    cfg = load_config()
    games, _ = normalize_games_config(cfg.get("games"))
    games["profiles"][profile.key] = profile.to_config()
    if make_active:
        games["active"] = profile.key
    cfg["games"] = games
    save_config(cfg)
    return profile

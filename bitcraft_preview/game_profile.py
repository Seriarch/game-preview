"""Game profiles: which Steam game the multibox tool launches, finds and previews.

Upstream BitCraft Preview hard-codes BitCraft (Steam app id, ``BitCraft.exe``,
install folder names, window filters). This module moves all of that into
named profiles stored in ``config.json`` under ``"games"``, so any Steam game
can be multiboxed by adding a profile and making it active.

This module only uses the standard library so it can be imported and tested
on any platform.
"""

from __future__ import annotations

import copy
import re
from dataclasses import asdict, dataclass, field
from typing import Any

DEFAULT_PROFILE_KEY = "bitcraft"

# Built-in profiles. Users can add their own in config.json or from the GUI.
BUILTIN_PROFILES: dict[str, dict[str, Any]] = {
    "bitcraft": {
        "name": "BitCraft",
        "steam_app_id": "3454650",
        "process_name": "BitCraft.exe",
        "install_dir_names": ["BitCraft", "BitCraft Online"],
        "exe_relative_path": "",
        "launch_args": "",
        "window_title_contains": "",
        "window_title_excludes": ["MelonLoader"],
    },
}

DEFAULT_GAMES_CONFIG: dict[str, Any] = {
    "active": DEFAULT_PROFILE_KEY,
    "profiles": copy.deepcopy(BUILTIN_PROFILES),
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
    """Return a ``games`` section with built-ins present and a valid active key.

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
    for key, data in BUILTIN_PROFILES.items():
        if key not in profiles:
            profiles[key] = copy.deepcopy(data)
            changed = True
    games["profiles"] = profiles

    active = str(games.get("active", "") or "").strip()
    if active not in profiles:
        active = DEFAULT_PROFILE_KEY
        changed = True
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


def active_profile_from_config(cfg: dict[str, Any]) -> GameProfile:
    games, _ = normalize_games_config(cfg.get("games"))
    key = games["active"]
    try:
        return profile_from_dict(key, games["profiles"][key])
    except GameProfileError:
        return profile_from_dict(DEFAULT_PROFILE_KEY, BUILTIN_PROFILES[DEFAULT_PROFILE_KEY])


# ---- Convenience wrappers that read/write config.json ----

def get_active_profile() -> GameProfile:
    from bitcraft_preview.config import load_config

    return active_profile_from_config(load_config())


def set_active_profile(key: str) -> GameProfile:
    from bitcraft_preview.config import load_config, save_config

    cfg = load_config()
    games, _ = normalize_games_config(cfg.get("games"))
    if key not in games["profiles"]:
        raise GameProfileError(f"Unknown game profile: {key}")
    profile = profile_from_dict(key, games["profiles"][key])
    games["active"] = key
    cfg["games"] = games
    save_config(cfg)
    return profile


def save_profile(profile: GameProfile, *, make_active: bool = False) -> GameProfile:
    from bitcraft_preview.config import load_config, save_config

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

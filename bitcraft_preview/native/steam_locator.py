from __future__ import annotations

import os
import re
import winreg
from dataclasses import dataclass

from bitcraft_preview.game_profile import BUILTIN_PROFILES, DEFAULT_PROFILE_KEY, GameProfile, profile_from_dict


BITCRAFT_APP_ID = BUILTIN_PROFILES["bitcraft"]["steam_app_id"]


class SteamLocatorError(RuntimeError):
    pass


@dataclass
class SteamInstallInfo:
    steam_root: str
    library_path: str
    game_path: str

    @property
    def bitcraft_path(self) -> str:
        # Backward-compatible alias from upstream.
        return self.game_path


def get_primary_steam_path() -> str:
    """Read Steam install root from HKCU\\Software\\Valve\\Steam\\SteamPath."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            value, _ = winreg.QueryValueEx(key, "SteamPath")
    except OSError as e:
        raise SteamLocatorError("Unable to read SteamPath from HKCU registry") from e

    steam_path = os.path.normpath(str(value))
    if not os.path.isdir(steam_path):
        raise SteamLocatorError(f"Steam path from registry does not exist: {steam_path}")
    return steam_path


def _exe_in_install_root(install_root: str, profile: GameProfile) -> str:
    if profile.exe_relative_path:
        candidate = os.path.join(install_root, os.path.normpath(profile.exe_relative_path))
        if os.path.isfile(candidate):
            return candidate
    direct = os.path.join(install_root, profile.process_name)
    if os.path.isfile(direct):
        return direct
    return ""


def _candidate_default_paths(library_root: str, profile: GameProfile) -> list[str]:
    paths: list[str] = []
    common = os.path.join(library_root, "steamapps", "common")
    for dir_name in profile.install_dir_names:
        install_root = os.path.join(common, dir_name)
        if profile.exe_relative_path:
            paths.append(os.path.join(install_root, os.path.normpath(profile.exe_relative_path)))
        paths.append(os.path.join(install_root, profile.process_name))
    return paths


def _extract_library_paths(vdf_text: str) -> list[str]:
    # Supports both old and newer libraryfolders.vdf styles with indexed entries.
    paths: list[str] = []
    for match in re.finditer(r'"path"\s+"([^"]+)"', vdf_text):
        raw = match.group(1)
        path = raw.replace(r"\\", "\\")
        paths.append(os.path.normpath(path))
    return paths


def _library_contains_app(vdf_text: str, app_id: str) -> bool:
    return bool(re.search(rf'"{re.escape(app_id)}"\s+"\d+"', vdf_text))


def _read_manifest_install_dir(library_root: str, app_id: str) -> str:
    manifest_path = os.path.join(library_root, "steamapps", f"appmanifest_{app_id}.acf")
    if not os.path.isfile(manifest_path):
        return ""

    with open(manifest_path, "r", encoding="utf-8", errors="ignore") as f:
        text = f.read()

    match = re.search(r'"installdir"\s+"([^"]+)"', text)
    if not match:
        return ""
    return os.path.normpath(match.group(1).replace(r"\\", "\\").strip())


def _resolve_game_path_from_manifest(library_root: str, profile: GameProfile) -> str:
    install_dir = _read_manifest_install_dir(library_root, profile.steam_app_id)
    if not install_dir:
        return ""

    install_root = os.path.join(library_root, "steamapps", "common", install_dir)
    direct_exe = _exe_in_install_root(install_root, profile)
    if direct_exe:
        return direct_exe

    # Fallback for unexpected layouts: search the install folder for the configured exe name.
    target = profile.process_name_lower
    for root, _dirs, files in os.walk(install_root):
        for file_name in files:
            if file_name.lower() == target:
                return os.path.join(root, file_name)
    return ""


def find_game_install(steam_root: str, profile: GameProfile) -> SteamInstallInfo:
    """Find a game's install by checking known folder names, then appmanifest/libraryfolders.vdf."""
    steam_root = os.path.normpath(steam_root)
    app_id = profile.steam_app_id

    for default_path in _candidate_default_paths(steam_root, profile):
        if os.path.isfile(default_path):
            return SteamInstallInfo(steam_root=steam_root, library_path=steam_root, game_path=default_path)

    manifest_path = _resolve_game_path_from_manifest(steam_root, profile)
    if manifest_path:
        return SteamInstallInfo(steam_root=steam_root, library_path=steam_root, game_path=manifest_path)

    libraryfolders_path = os.path.join(steam_root, "steamapps", "libraryfolders.vdf")
    if not os.path.isfile(libraryfolders_path):
        raise SteamLocatorError(
            f"Could not find {profile.name} and libraryfolders.vdf is missing: {libraryfolders_path}"
        )

    with open(libraryfolders_path, "r", encoding="utf-8", errors="ignore") as f:
        vdf_text = f.read()

    for library in _extract_library_paths(vdf_text):
        for candidate in _candidate_default_paths(library, profile):
            if os.path.isfile(candidate):
                return SteamInstallInfo(steam_root=steam_root, library_path=library, game_path=candidate)

        manifest_candidate = _resolve_game_path_from_manifest(library, profile)
        if manifest_candidate:
            return SteamInstallInfo(steam_root=steam_root, library_path=library, game_path=manifest_candidate)

    # Fallback: if app id appears in VDF but executable path differs unexpectedly, report a clear error.
    if _library_contains_app(vdf_text, app_id):
        raise SteamLocatorError(
            f"{profile.name} app id {app_id} was found in Steam library metadata, but {profile.process_name} "
            "could not be resolved from known defaults or appmanifest installdir. "
            "Check process_name / exe_relative_path in the game profile."
        )

    raise SteamLocatorError(f"{profile.name} app id {app_id} was not found in any Steam library.")


def find_bitcraft_install(steam_root: str, app_id: str = BITCRAFT_APP_ID) -> SteamInstallInfo:
    """Backward-compatible wrapper that looks for BitCraft."""
    data = dict(BUILTIN_PROFILES[DEFAULT_PROFILE_KEY])
    data["steam_app_id"] = app_id
    return find_game_install(steam_root, profile_from_dict(DEFAULT_PROFILE_KEY, data))

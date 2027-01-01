from __future__ import annotations

import os
import re
import winreg
from dataclasses import dataclass

from game_preview.game_profile import GameProfile


class SteamLocatorError(RuntimeError):
    pass


@dataclass
class SteamInstallInfo:
    steam_root: str
    library_path: str
    game_path: str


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



# ---- Installed games -------------------------------------------------------

# Steam content that isn't a game a player would pick.
_NON_GAME_APP_IDS = {
    "228980",  # Steamworks Common Redistributables
    "1070560",  # Steam Linux Runtime
    "1391110",  # Steam Linux Runtime - Soldier
    "1628350",  # Steam Linux Runtime - Sniper
    "250820",  # SteamVR
}
_NON_GAME_NAME_WORDS = ("redistributable", "dedicated server", "steamvr", "proton ", "steam linux runtime", "sdk")

# Exe names that are never the game window itself.
_NON_GAME_EXE_WORDS = (
    "unins",
    "setup",
    "install",
    "redist",
    "vcredist",
    "dxsetup",
    "crash",
    "report",
    "easyanticheat",
    "battleye",
    "beservice",
    "launcherhelper",
    "cefprocess",
    "helper",
    "updater",
    "dotnet",
    "directx",
    "ue4prereq",
    "prereq",
)


@dataclass
class InstalledGame:
    app_id: str
    name: str
    install_dir: str  # absolute path of the game's folder

    @property
    def folder_name(self) -> str:
        return os.path.basename(os.path.normpath(self.install_dir))


def _read_text(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()
    except OSError:
        return ""


def _vdf_value(text: str, key: str) -> str:
    match = re.search(rf'"{re.escape(key)}"\s+"([^"]*)"', text, re.IGNORECASE)
    if not match:
        return ""
    return match.group(1).replace(r"\\", "\\").strip()


def steam_library_paths(steam_root: str) -> list[str]:
    """Every Steam library folder, Steam's own folder first, without duplicates."""
    steam_root = os.path.normpath(steam_root)
    paths = [steam_root]
    for vdf in (
        os.path.join(steam_root, "steamapps", "libraryfolders.vdf"),
        os.path.join(steam_root, "config", "libraryfolders.vdf"),
    ):
        paths.extend(_extract_library_paths(_read_text(vdf)))
    seen: set[str] = set()
    result: list[str] = []
    for path in paths:
        key = os.path.normcase(os.path.normpath(path))
        if key in seen:
            continue
        seen.add(key)
        result.append(os.path.normpath(path))
    return result


def is_probably_not_a_game(app_id: str, name: str) -> bool:
    lowered = (name or "").lower()
    return app_id in _NON_GAME_APP_IDS or any(word in lowered for word in _NON_GAME_NAME_WORDS)


def list_installed_games(steam_root: str, library_paths: list[str] | None = None) -> list[InstalledGame]:
    """Games installed in any Steam library, read from the appmanifest files, sorted by name."""
    games: dict[str, InstalledGame] = {}
    for library in library_paths if library_paths is not None else steam_library_paths(steam_root):
        steamapps = os.path.join(library, "steamapps")
        try:
            entries = os.listdir(steamapps)
        except OSError:
            continue
        for entry in entries:
            if not (entry.lower().startswith("appmanifest_") and entry.lower().endswith(".acf")):
                continue
            text = _read_text(os.path.join(steamapps, entry))
            app_id = _vdf_value(text, "appid")
            name = _vdf_value(text, "name")
            install_dir = _vdf_value(text, "installdir")
            if not app_id.isdigit() or not install_dir or app_id in games:
                continue
            if is_probably_not_a_game(app_id, name):
                continue
            games[app_id] = InstalledGame(
                app_id=app_id,
                name=name or install_dir,
                install_dir=os.path.join(library, "steamapps", "common", install_dir),
            )
    return sorted(games.values(), key=lambda game: game.name.lower())


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def find_game_exe_candidates(game: InstalledGame, max_depth: int = 4, limit: int = 8) -> list[str]:
    """Likely game exes in the install folder, best guess first, as paths relative to it.

    Unreal games start a small launcher exe and run the real game as
    ``*-Win64-Shipping.exe``; that one owns the game window, so it ranks first.
    """
    root = os.path.normpath(game.install_dir)
    if not os.path.isdir(root):
        return []
    wanted = {_normalize(game.name), _normalize(game.folder_name)}
    scored: list[tuple[int, int, str]] = []
    base_depth = root.count(os.sep)
    for current, dirs, files in os.walk(root):
        depth = current.count(os.sep) - base_depth
        if depth >= max_depth:
            dirs[:] = []
        # Don't wander into engine prerequisites or redistributable folders.
        dirs[:] = [d for d in dirs if not any(word in d.lower() for word in ("redist", "prereq", "_commonredist", "directx"))]
        for file_name in files:
            lowered = file_name.lower()
            if not lowered.endswith(".exe"):
                continue
            stem = lowered[:-4]
            if any(word in stem for word in _NON_GAME_EXE_WORDS):
                continue
            path = os.path.join(current, file_name)
            try:
                size = os.path.getsize(path)
            except OSError:
                size = 0
            score = 0
            if stem.endswith("-shipping"):
                score += 50
            norm = _normalize(stem.replace("-win64-shipping", "").replace("-shipping", ""))
            if norm and norm in wanted:
                score += 40
            elif norm and any(norm in w or w in norm for w in wanted if w):
                score += 20
            if "launcher" in stem:
                score -= 15
            score -= depth * 2
            scored.append((score, size, os.path.relpath(path, root)))
    scored.sort(key=lambda item: (-item[0], -item[1], item[2].lower()))
    return [rel for _score, _size, rel in scored[:limit]]

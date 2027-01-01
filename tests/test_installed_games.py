import os
import tempfile
import unittest

from game_preview.game_profile import profile_data_from_pick, profile_from_dict
from game_preview.native.steam_locator import (
    InstalledGame,
    find_game_exe_candidates,
    list_installed_games,
    steam_library_paths,
)


def _touch(path: str, size: int = 1) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"x" * size)


def _manifest(library: str, app_id: str, name: str, installdir: str) -> None:
    path = os.path.join(library, "steamapps", f"appmanifest_{app_id}.acf")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(f'"AppState"\n{{\n\t"appid"\t\t"{app_id}"\n\t"name"\t\t"{name}"\n\t"installdir"\t\t"{installdir}"\n}}\n')


class InstalledGamesTests(unittest.TestCase):
    def test_lists_games_across_libraries_and_skips_redistributables(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            steam = os.path.join(tmp, "Steam")
            other = os.path.join(tmp, "SteamLibrary")
            os.makedirs(os.path.join(steam, "steamapps"))
            escaped = other.replace("\\", "\\\\")
            with open(os.path.join(steam, "steamapps", "libraryfolders.vdf"), "w", encoding="utf-8") as f:
                f.write(f'"libraryfolders"\n{{\n\t"0"\n\t{{\n\t\t"path"\t\t"{escaped}"\n\t}}\n}}\n')
            _manifest(steam, "570", "Zed Idle", "Zed Idle")
            _manifest(other, "1234", "Alpha Quest", "AlphaQuest")
            _manifest(other, "228980", "Steamworks Common Redistributables", "Steamworks Shared")

            self.assertEqual(len(steam_library_paths(steam)), 2)
            games = list_installed_games(steam)

            self.assertEqual([g.name for g in games], ["Alpha Quest", "Zed Idle"])
            self.assertEqual(games[0].app_id, "1234")
            self.assertEqual(
                os.path.normpath(games[0].install_dir),
                os.path.normpath(os.path.join(other, "steamapps", "common", "AlphaQuest")),
            )

    def test_exe_finder_prefers_the_real_game_program(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "Alpha Quest")
            _touch(os.path.join(root, "AlphaQuest.exe"), 10)
            _touch(os.path.join(root, "AlphaQuest", "Binaries", "Win64", "AlphaQuest-Win64-Shipping.exe"), 100)
            _touch(os.path.join(root, "UnityCrashHandler64.exe"), 500)
            _touch(os.path.join(root, "unins000.exe"), 500)
            _touch(os.path.join(root, "_CommonRedist", "vc_redist.x64.exe"), 500)

            candidates = find_game_exe_candidates(InstalledGame("1234", "Alpha Quest", root))

            self.assertEqual(candidates[0].replace("\\", "/"), "AlphaQuest/Binaries/Win64/AlphaQuest-Win64-Shipping.exe")
            self.assertIn("AlphaQuest.exe", candidates)
            self.assertFalse(any("crash" in c.lower() or "unins" in c.lower() or "redist" in c.lower() for c in candidates))

    def test_missing_install_folder_gives_no_candidates(self) -> None:
        self.assertEqual(find_game_exe_candidates(InstalledGame("1", "Gone", "/does/not/exist")), [])

    def test_picked_game_becomes_a_valid_profile(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "AlphaQuest")
            data = profile_data_from_pick(
                name="Alpha Quest",
                app_id="1234",
                exe_path=os.path.join("Binaries", "Win64", "AlphaQuest-Win64-Shipping.exe"),
                install_dir=root,
            )
            profile = profile_from_dict("alpha-quest", data)
            self.assertEqual(profile.process_name, "AlphaQuest-Win64-Shipping.exe")
            self.assertEqual(profile.exe_relative_path.replace("\\", "/"), "Binaries/Win64/AlphaQuest-Win64-Shipping.exe")
            self.assertEqual(profile.install_dir_names, ("AlphaQuest",))

            browsed = profile_data_from_pick(
                name="", app_id="1234", exe_path=os.path.join(root, "AlphaQuest.exe"), install_dir=root
            )
            self.assertEqual(browsed["process_name"], "AlphaQuest.exe")
            self.assertEqual(browsed["exe_relative_path"], "")
            self.assertEqual(browsed["name"], "AlphaQuest")


if __name__ == "__main__":
    unittest.main()

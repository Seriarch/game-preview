import os
import tempfile
import unittest

from game_preview.game_profile import profile_from_dict
from game_preview.native.steam_locator import SteamLocatorError, find_game_install

_GAME = profile_from_dict(
    "test-game",
    {"name": "Test Game", "steam_app_id": "480", "process_name": "Game.exe", "install_dir_names": ["Test Game"]},
)


class SteamLocatorTests(unittest.TestCase):
    def test_find_install_from_default_folder_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            steam_root = os.path.join(tmp, "Steam")
            exe_path = os.path.join(steam_root, "steamapps", "common", "Test Game", "Game.exe")
            os.makedirs(os.path.dirname(exe_path), exist_ok=True)
            with open(exe_path, "wb") as f:
                f.write(b"x")

            info = find_game_install(steam_root, _GAME)
            self.assertEqual(info.library_path, steam_root)
            self.assertEqual(os.path.normpath(info.game_path), os.path.normpath(exe_path))

    def test_find_install_from_appmanifest_installdir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            steam_root = os.path.join(tmp, "Steam")
            library = os.path.join(tmp, "LibA")
            os.makedirs(os.path.join(steam_root, "steamapps"), exist_ok=True)
            os.makedirs(os.path.join(library, "steamapps", "common", "Test Game Online"), exist_ok=True)

            with open(os.path.join(steam_root, "steamapps", "libraryfolders.vdf"), "w", encoding="utf-8") as f:
                f.write(
                    '"libraryfolders"\n{\n'
                    '    "0"\n    {\n'
                    f'        "path"\t\t"{library.replace("\\", "\\\\")}"\n'
                    '        "apps"\n        {\n'
                    '            "480"\t\t"1234567890"\n'
                    '        }\n'
                    '    }\n'
                    '}\n'
                )

            manifest_path = os.path.join(library, "steamapps", "appmanifest_480.acf")
            with open(manifest_path, "w", encoding="utf-8") as f:
                f.write(
                    '"AppState"\n{\n'
                    '    "appid"\t\t"480"\n'
                    '    "installdir"\t\t"Test Game Online"\n'
                    '}\n'
                )

            exe_path = os.path.join(library, "steamapps", "common", "Test Game Online", "Game.exe")
            with open(exe_path, "wb") as f:
                f.write(b"x")

            info = find_game_install(steam_root, _GAME)
            self.assertEqual(os.path.normpath(info.library_path), os.path.normpath(library))
            self.assertEqual(os.path.normpath(info.game_path), os.path.normpath(exe_path))

    def test_reports_clear_error_when_app_in_library_but_missing_exe(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            steam_root = os.path.join(tmp, "Steam")
            library = os.path.join(tmp, "LibA")
            os.makedirs(os.path.join(steam_root, "steamapps"), exist_ok=True)
            os.makedirs(os.path.join(library, "steamapps"), exist_ok=True)

            with open(os.path.join(steam_root, "steamapps", "libraryfolders.vdf"), "w", encoding="utf-8") as f:
                f.write(
                    '"libraryfolders"\n{\n'
                    '    "0"\n    {\n'
                    f'        "path"\t\t"{library.replace("\\", "\\\\")}"\n'
                    '        "apps"\n        {\n'
                    '            "480"\t\t"1234567890"\n'
                    '        }\n'
                    '    }\n'
                    '}\n'
                )

            with self.assertRaises(SteamLocatorError) as ctx:
                find_game_install(steam_root, _GAME)

            self.assertIn("could not be resolved", str(ctx.exception))


    def test_find_other_game_from_manifest_with_nested_exe(self) -> None:
        profile = profile_from_dict(
            "other",
            {"name": "Other Game", "steam_app_id": "123450", "process_name": "OtherGame-Win64-Shipping.exe"},
        )
        with tempfile.TemporaryDirectory() as tmp:
            steam_root = os.path.join(tmp, "Steam")
            install_root = os.path.join(steam_root, "steamapps", "common", "Other Game")
            exe_path = os.path.join(install_root, "OtherGame", "Binaries", "Win64", "OtherGame-Win64-Shipping.exe")
            os.makedirs(os.path.dirname(exe_path), exist_ok=True)
            with open(exe_path, "wb") as f:
                f.write(b"x")
            with open(os.path.join(steam_root, "steamapps", "appmanifest_123450.acf"), "w", encoding="utf-8") as f:
                f.write('"AppState"\n{\n    "appid"\t\t"123450"\n    "installdir"\t\t"Other Game"\n}\n')

            info = find_game_install(steam_root, profile)

            self.assertEqual(os.path.normpath(info.game_path), os.path.normpath(exe_path))

    def test_find_other_game_uses_exe_relative_path(self) -> None:
        profile = profile_from_dict(
            "other",
            {
                "steam_app_id": "99",
                "process_name": "game.exe",
                "install_dir_names": ["My Game"],
                "exe_relative_path": "bin/game.exe",
            },
        )
        with tempfile.TemporaryDirectory() as tmp:
            steam_root = os.path.join(tmp, "Steam")
            exe_path = os.path.join(steam_root, "steamapps", "common", "My Game", "bin", "game.exe")
            os.makedirs(os.path.dirname(exe_path), exist_ok=True)
            with open(exe_path, "wb") as f:
                f.write(b"x")

            info = find_game_install(steam_root, profile)

            self.assertEqual(os.path.normpath(info.game_path), os.path.normpath(exe_path))

    def test_missing_other_game_names_it_in_error(self) -> None:
        profile = profile_from_dict("other", {"name": "Other Game", "steam_app_id": "99", "process_name": "g.exe"})
        with tempfile.TemporaryDirectory() as tmp:
            steam_root = os.path.join(tmp, "Steam")
            os.makedirs(os.path.join(steam_root, "steamapps"), exist_ok=True)
            with open(os.path.join(steam_root, "steamapps", "libraryfolders.vdf"), "w", encoding="utf-8") as f:
                f.write('"libraryfolders"\n{\n}\n')
            with self.assertRaises(SteamLocatorError) as ctx:
                find_game_install(steam_root, profile)
            self.assertIn("Other Game app id 99", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()

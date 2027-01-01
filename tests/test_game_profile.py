import unittest

from game_preview.game_profile import (
    GameProfileError,
    active_profile_from_config,
    list_profiles,
    make_profile_key,
    normalize_games_config,
    profile_from_dict,
    watched_process_names,
)
from game_preview.win32.title_parse import parse_sandbox_name


class GameProfileTests(unittest.TestCase):
    def test_no_game_is_built_in(self) -> None:
        self.assertIsNone(active_profile_from_config({}))
        self.assertEqual(list_profiles({}), [])
        self.assertEqual(watched_process_names(None), {"steam.exe"})

    def test_custom_active_profile(self) -> None:
        cfg = {
            "games": {
                "active": "other",
                "profiles": {
                    "other": {
                        "name": "Other",
                        "steam_app_id": "570",
                        "process_name": "other",
                        "launch_args": "-novid",
                        "window_title_excludes": ["Console"],
                    }
                },
            }
        }
        profile = active_profile_from_config(cfg)
        self.assertEqual(profile.name, "Other")
        self.assertEqual(profile.process_name, "other.exe")
        self.assertEqual(profile.watched_process_names, {"steam.exe", "other.exe"})
        self.assertEqual(profile.applaunch_args(), "-applaunch 570 -novid")
        self.assertFalse(profile.window_title_allowed("Other debug console"))
        self.assertTrue(profile.window_title_allowed("Other"))
        self.assertEqual({p.key for p in list_profiles(cfg)}, {"other"})

    def test_unknown_active_key_falls_back(self) -> None:
        games, changed = normalize_games_config({"active": "nope", "profiles": {}})
        self.assertTrue(changed)
        self.assertEqual(games["active"], "")
        one = {"name": "One", "steam_app_id": "1", "process_name": "one.exe"}
        games, changed = normalize_games_config({"active": "nope", "profiles": {"one": one}})
        self.assertTrue(changed)
        self.assertEqual(games["active"], "one")

    def test_normalize_is_stable(self) -> None:
        games, _ = normalize_games_config(None)
        again, changed = normalize_games_config(games)
        self.assertFalse(changed)
        self.assertEqual(games, again)

    def test_invalid_profiles_are_rejected(self) -> None:
        with self.assertRaises(GameProfileError):
            profile_from_dict("x", {"steam_app_id": "abc", "process_name": "x.exe"})
        with self.assertRaises(GameProfileError):
            profile_from_dict("x", {"steam_app_id": "10", "process_name": ""})

    def test_title_contains_filter(self) -> None:
        profile = profile_from_dict("x", {"steam_app_id": "10", "process_name": "x.exe", "window_title_contains": "Main"})
        self.assertTrue(profile.window_title_allowed("My Game - Main Window"))
        self.assertFalse(profile.window_title_allowed("Launcher"))

    def test_make_profile_key(self) -> None:
        self.assertEqual(make_profile_key("My Game!"), "my-game")
        self.assertEqual(make_profile_key("My Game", {"my-game"}), "my-game-2")
        self.assertEqual(make_profile_key(""), "game")

    def test_sandboxie_title_parsing_is_game_agnostic(self) -> None:
        self.assertEqual(parse_sandbox_name("[#] [Box1] Some Game [#]"), "Box1")
        self.assertEqual(parse_sandbox_name("[#] [Alt 2] Some Other Game [#]"), "Alt 2")
        self.assertIsNone(parse_sandbox_name("Some Other Game"))


if __name__ == "__main__":
    unittest.main()

import unittest

from game_preview.game_profile import (
    GameProfileError,
    active_profile_from_config,
    list_profiles,
    make_profile_key,
    normalize_games_config,
    all_game_process_names,
    instance_game_key,
    profile_for_key,
    profile_from_dict,
    watch_targets,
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


    def _two_game_config(self, mode: str = "native") -> dict:
        return {
            "mode": mode,
            "games": {
                "active": "idle",
                "profiles": {
                    "idle": {"name": "Idle Game", "steam_app_id": "1", "process_name": "Idle.exe"},
                    "rpg": {"name": "RPG", "steam_app_id": "2", "process_name": "rpg.exe"},
                },
            },
            "native_mode": {
                "instances": [
                    {"instance_id": "steam1", "local_username": "multibox1", "game_key": "idle"},
                    {"instance_id": "steam2", "local_username": "Multibox2", "game_key": "rpg"},
                    {"instance_id": "steam3", "local_username": "multibox3", "game_key": ""},
                    {"instance_id": "steam4", "local_username": "multibox4", "game_key": "deleted"},
                ]
            },
        }

    def test_each_account_watches_its_own_game(self) -> None:
        cfg = self._two_game_config()
        by_user, any_user = watch_targets(cfg)
        self.assertEqual({user: p.key for user, p in by_user.items()}, {"multibox1": "idle", "multibox2": "rpg"})
        self.assertIsNone(any_user)
        self.assertEqual(instance_game_key(cfg, "STEAM2"), "rpg")
        self.assertIsNone(profile_for_key(cfg, "deleted"))
        self.assertIsNone(profile_for_key(cfg, ""))
        self.assertEqual(all_game_process_names(cfg), {"idle.exe", "rpg.exe"})

    def test_sandboxie_mode_also_watches_the_chosen_game_for_everyone(self) -> None:
        _by_user, any_user = watch_targets(self._two_game_config(mode="sandboxie"))
        self.assertEqual(any_user.key, "idle")

    def test_window_matching_uses_the_owner_account(self) -> None:
        from game_preview.win32.window_discovery import match_window_profile

        by_user, any_user = watch_targets(self._two_game_config())
        self.assertEqual(match_window_profile("rpg.exe", lambda: "multibox2", by_user, any_user).key, "rpg")
        # Same game running under an account that was given another game: not previewed.
        self.assertIsNone(match_window_profile("rpg.exe", lambda: "multibox1", by_user, any_user))
        # Not a game at all: the owner is never looked up.
        self.assertIsNone(match_window_profile("notepad.exe", lambda: self.fail("looked up owner"), by_user, any_user))


if __name__ == "__main__":
    unittest.main()

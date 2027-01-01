import os
import tempfile
import unittest
from unittest.mock import patch

from game_preview import config
from game_preview.game_profile import profile_from_dict
from game_preview.native.setup_service import NativeSetupError, NativeSetupService, setup_disclaimer_text
from game_preview.native.state_manager import NativeModeStateManager
from game_preview.native.steam_locator import SteamInstallInfo

_GAME = profile_from_dict("test-game", {"name": "Test Game", "steam_app_id": "480", "process_name": "Game.exe"})


class _FakeUserManager:
    def __init__(self) -> None:
        self._created = set()
        self.deleted = []
        self.hardened = []
        self.repaired = []
        self.reset = []

    def ensure_user(self, username: str, password: str | None = None):
        if username in self._created:
            return False, password or ""
        self._created.add(username)
        return True, password or f"{username}-pw"

    def get_user_sid(self, username: str) -> str:
        return f"S-1-5-21-{username}"

    def harden_user(self, username: str) -> None:
        self.hardened.append(username)

    def reset_password(self, username: str, password: str) -> None:
        self.reset.append((username, password))

    def repair_user(self, username: str, password: str) -> None:
        self.repaired.append((username, password))

    def delete_user(self, username: str) -> None:
        self.deleted.append(username)


class NativeSetupServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp_dir = tempfile.TemporaryDirectory()
        self._old_config_path = config.config_file_path
        config.config_file_path = os.path.join(self._tmp_dir.name, "config.json")

        self._steam_root = os.path.join(self._tmp_dir.name, "SteamRoot")
        self._library = os.path.join(self._tmp_dir.name, "Library")
        self._base_root = os.path.join(self._tmp_dir.name, "SteamInstances")

        os.makedirs(self._steam_root, exist_ok=True)
        os.makedirs(os.path.join(self._library, "steamapps"), exist_ok=True)
        with open(os.path.join(self._steam_root, "steam.exe"), "wb") as f:
            f.write(b"steam")

    def tearDown(self) -> None:
        config.config_file_path = self._old_config_path
        self._tmp_dir.cleanup()

    def _state(self) -> NativeModeStateManager:
        manager = NativeModeStateManager()
        cfg = manager.load_config()
        cfg["native_mode"]["steam_instance_root"] = self._base_root
        cfg["native_mode"]["max_instances"] = 2
        cfg["native_mode"]["steam_library_path"] = self._library
        manager.save_config(cfg)
        return manager

    def test_reconcile_is_idempotent_and_reuses_users(self) -> None:
        manager = self._state()
        users = _FakeUserManager()
        service = NativeSetupService(state=manager, user_manager=users)

        install = SteamInstallInfo(
            steam_root=self._steam_root,
            library_path=self._library,
            game_path=os.path.join(self._library, "steamapps", "common", "Test Game", "Game.exe"),
        )

        with patch("game_preview.native.setup_service.is_admin", return_value=True), patch(
            "game_preview.native.setup_service.get_primary_steam_path", return_value=self._steam_root
        ), patch.object(
            NativeSetupService, "_ensure_steamapps_link", return_value="created"
        ), patch("game_preview.native.state_manager.protect_text", side_effect=lambda p, **_: f"ENC:{p}"), patch(
            "game_preview.native.state_manager.unprotect_text", side_effect=lambda c: c.replace("ENC:", "", 1)
        ):
            first = service.reconcile(2)

        self.assertEqual(first.users_created, 2)
        self.assertEqual(first.users_reused, 0)
        self.assertEqual(users.hardened, ["multibox1", "multibox2"])
        self.assertEqual(len(manager.list_instances()), 2)

        with patch("game_preview.native.setup_service.is_admin", return_value=True), patch(
            "game_preview.native.setup_service.get_primary_steam_path", return_value=self._steam_root
        ), patch.object(
            NativeSetupService, "_ensure_steamapps_link", return_value="reused"
        ), patch("game_preview.native.state_manager.protect_text", side_effect=lambda p, **_: f"ENC:{p}"), patch(
            "game_preview.native.state_manager.unprotect_text", side_effect=lambda c: c.replace("ENC:", "", 1)
        ):
            second = service.reconcile(2)

        self.assertEqual(second.users_created, 0)
        self.assertEqual(second.users_reused, 2)
        self.assertEqual(users.hardened, ["multibox1", "multibox2", "multibox1", "multibox2"])
        self.assertEqual(len(manager.list_instances()), 2)

    def _reconcile_with_fakes(self, service: NativeSetupService, install: SteamInstallInfo, count: int):
        with patch("game_preview.native.setup_service.is_admin", return_value=True), patch(
            "game_preview.native.setup_service.get_primary_steam_path", return_value=self._steam_root
        ), patch.object(
            NativeSetupService, "_ensure_steamapps_link", return_value="created"
        ), patch("game_preview.native.state_manager.protect_text", side_effect=lambda p, **_: f"ENC:{p}"), patch(
            "game_preview.native.state_manager.unprotect_text", side_effect=lambda c: c.replace("ENC:", "", 1)
        ):
            return service.reconcile(count)

    def test_reconcile_needs_no_game_and_links_steams_own_library(self) -> None:
        manager = self._state()
        cfg = manager.load_config()
        cfg["native_mode"]["steam_library_path"] = ""
        manager.save_config(cfg)
        os.makedirs(os.path.join(self._steam_root, "steamapps"), exist_ok=True)
        links = []
        service = NativeSetupService(state=manager, user_manager=_FakeUserManager())
        with patch("game_preview.native.setup_service.is_admin", return_value=True), patch(
            "game_preview.native.setup_service.get_primary_steam_path", return_value=self._steam_root
        ), patch.object(
            NativeSetupService, "_ensure_steamapps_link", side_effect=lambda link, target: links.append(target) or "created"
        ), patch("game_preview.native.state_manager.protect_text", side_effect=lambda p, **_: f"ENC:{p}"):
            service.reconcile(1)
        self.assertEqual(links, [os.path.join(os.path.normpath(self._steam_root), "steamapps")])

    def test_reconcile_uses_configured_user_prefix(self) -> None:
        manager = self._state()
        cfg = manager.load_config()
        cfg["native_mode"]["local_user_prefix"] = "Alt Acct!"
        manager.save_config(cfg)
        users = _FakeUserManager()
        service = NativeSetupService(state=manager, user_manager=users)
        install = SteamInstallInfo(steam_root=self._steam_root, library_path=self._library, game_path="x.exe")

        self._reconcile_with_fakes(service, install, 2)

        self.assertEqual(users.hardened, ["altacct1", "altacct2"])

    def test_reconcile_keeps_existing_account_names(self) -> None:
        manager = self._state()
        with patch("game_preview.native.state_manager.protect_text", side_effect=lambda p, **_: f"ENC:{p}"):
            manager.upsert_instance(
                instance_id="steam1",
                local_username="oldname1",
                plain_password="oldpw",
                status="ready",
            )
        users = _FakeUserManager()
        users._created.add("oldname1")
        service = NativeSetupService(state=manager, user_manager=users)
        install = SteamInstallInfo(steam_root=self._steam_root, library_path=self._library, game_path="x.exe")

        summary = self._reconcile_with_fakes(service, install, 2)

        self.assertEqual(users.hardened, ["oldname1", "multibox2"])
        self.assertEqual(summary.users_reused, 1)
        self.assertEqual(manager.get_instance("steam1").local_username, "oldname1")

    def test_repair_rotates_passwords_and_updates_state(self) -> None:
        manager = self._state()
        users = _FakeUserManager()
        service = NativeSetupService(state=manager, user_manager=users)

        with patch("game_preview.native.state_manager.protect_text", side_effect=lambda p, **_: f"ENC:{p}"), patch(
            "game_preview.native.state_manager.unprotect_text", side_effect=lambda c: c.replace("ENC:", "", 1)
        ):
            manager.upsert_instance(
                instance_id="steam1",
                local_username="multibox1",
                plain_password="oldpw",
                instance_root=os.path.join(self._base_root, "Steam1"),
                steam_exe_path=os.path.join(self._base_root, "Steam1", "steam.exe"),
            )

            with patch("game_preview.native.setup_service.is_admin", return_value=True), patch(
                "game_preview.native.setup_service.LocalUserManager.generate_password", return_value="newpw"
            ):
                summary = service.repair()

            self.assertEqual(summary.users_repaired, 1)
            self.assertEqual(summary.users_failed, 0)
            self.assertEqual(users.reset, [("multibox1", "newpw")])
            self.assertEqual(users.hardened, ["multibox1"])
            self.assertEqual(manager.get_plain_password("steam1"), "newpw")
            self.assertEqual(manager.get_instance("steam1").local_user_sid, "S-1-5-21-multibox1")

    def test_repair_persists_new_password_before_harden_failure(self) -> None:
        class _FailingHardenUserManager(_FakeUserManager):
            def harden_user(self, username: str) -> None:
                super().harden_user(username)
                raise RuntimeError("hardening failed")

        manager = self._state()
        users = _FailingHardenUserManager()
        service = NativeSetupService(state=manager, user_manager=users)

        with patch("game_preview.native.state_manager.protect_text", side_effect=lambda p, **_: f"ENC:{p}"), patch(
            "game_preview.native.state_manager.unprotect_text", side_effect=lambda c: c.replace("ENC:", "", 1)
        ):
            manager.upsert_instance(
                instance_id="steam1",
                local_username="multibox1",
                plain_password="oldpw",
                instance_root=os.path.join(self._base_root, "Steam1"),
                steam_exe_path=os.path.join(self._base_root, "Steam1", "steam.exe"),
            )

            with patch("game_preview.native.setup_service.is_admin", return_value=True), patch(
                "game_preview.native.setup_service.LocalUserManager.generate_password", return_value="newpw"
            ):
                with self.assertRaisesRegex(Exception, "hardening failed"):
                    service.repair()

            self.assertEqual(users.reset, [("multibox1", "newpw")])
            self.assertEqual(users.hardened, ["multibox1"])
            self.assertEqual(manager.get_plain_password("steam1"), "newpw")

    def test_cleanup_resets_native_state_and_deletes_managed_folders(self) -> None:
        manager = self._state()
        users = _FakeUserManager()
        service = NativeSetupService(state=manager, user_manager=users)

        instance_root = os.path.join(self._base_root, "Steam1")
        os.makedirs(instance_root, exist_ok=True)

        with patch("game_preview.native.state_manager.protect_text", return_value="ENC"):
            manager.upsert_instance(
                instance_id="steam1",
                local_username="multibox1",
                plain_password="pw",
                instance_root=instance_root,
                steam_exe_path=os.path.join(instance_root, "steam.exe"),
            )

        with patch("game_preview.native.setup_service.is_admin", return_value=True):
            summary = service.cleanup()
        cfg = manager.load_config()

        self.assertEqual(summary.users_deleted, 1)
        self.assertEqual(summary.users_failed, 0)
        self.assertFalse(os.path.exists(instance_root))
        self.assertEqual(cfg["mode"], "sandboxie")
        self.assertEqual(cfg["native_mode"]["instances"], [])

    def test_disclaimer_mentions_revert_cleanup(self) -> None:
        text = setup_disclaimer_text().lower()
        self.assertIn("windows user", text)
        self.assertIn("cleanup", text)
        self.assertIn("revert", text)


if __name__ == "__main__":
    unittest.main()

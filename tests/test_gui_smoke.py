"""Builds the main window off screen to catch wiring mistakes in the GUI.

Needs PySide6 (installed with the app); it runs in the Windows build workflow.
"""

import os
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from game_preview import config  # noqa: E402


class GuiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._old_path = config.config_file_path
        config.config_file_path = os.path.join(self._tmp.name, "config.json")
        cfg = config.load_config()
        cfg["games"] = {
            "active": "idle",
            "profiles": {
                "idle": {"name": "Idle Game", "steam_app_id": "1", "process_name": "Idle.exe"},
                "rpg": {"name": "RPG", "steam_app_id": "2", "process_name": "rpg.exe"},
            },
        }
        cfg["native_mode"]["instances"] = [
            {"instance_id": "steam1", "local_username": "multibox1", "game_key": "idle", "steam_exe_path": "x"},
            {"instance_id": "steam2", "local_username": "multibox2", "game_key": "", "steam_exe_path": "x"},
        ]
        config.save_config(cfg)

    def tearDown(self) -> None:
        config.config_file_path = self._old_path
        self._tmp.cleanup()

    def test_main_window_has_setup_accounts_and_settings_only(self) -> None:
        from game_preview.ui.shell.window import MainShellWindow

        with patch("game_preview.ui.shell.setup_panel.is_admin", return_value=False):
            window = MainShellWindow()
        nav_ids = [window.nav.item(i).data(0x0100) for i in range(window.nav.count())]
        self.assertEqual(nav_ids, ["setup", "accounts", "settings"])
        for panel_id in ("setup", "accounts", "settings"):
            window.show_panel(panel_id)
        window.close()

    def test_setup_panel_runs_bound_actions(self) -> None:
        from game_preview.ui.shell.setup_panel import SETUP_ACTIONS, SetupPanel

        called = []
        with patch("game_preview.ui.shell.setup_panel.is_admin", return_value=False):
            panel = SetupPanel()
            panel.bind_actions({name: (lambda n=name: called.append(n)) for name in SETUP_ACTIONS})
            # Install update stays disabled until a newer release is known.
            panel._buttons["install_update"].click()
            self.assertNotIn("install_update", called)
            panel.set_update_status("Version 9.9.9 is available.", update_ready=True)
            for name in SETUP_ACTIONS:
                panel._buttons[name].click()
        self.assertEqual(called, list(SETUP_ACTIONS))
        self.assertIn("2 Steam accounts are set up", panel.accounts_status.text())

    def test_picking_a_game_on_an_account_row_saves_it(self) -> None:
        from game_preview import game_profile
        from game_preview.ui.shell.panels import AccountsPanel

        panel = AccountsPanel()
        row = panel._row_widgets["steam2"]
        self.assertEqual(row.game_combo.currentData(), "")
        row.game_combo.setCurrentIndex(row.game_combo.findData("rpg"))
        self.assertEqual(game_profile.instance_game_key(config.load_config(), "steam2"), "rpg")
        self.assertEqual(panel._row_widgets["steam1"].game_combo.currentData(), "idle")


    def test_account_rows_have_no_sign_in_button(self) -> None:
        from PySide6.QtWidgets import QPushButton

        from game_preview.ui.shell.panels import AccountsPanel

        panel = AccountsPanel()
        texts = [b.text() for b in panel._row_widgets["steam1"].findChildren(QPushButton)]
        self.assertNotIn("Sign in", texts)

    def test_add_game_dialog_fills_in_a_picked_installed_game(self) -> None:
        import tempfile as _tempfile

        from game_preview.native.steam_locator import InstalledGame
        from game_preview.ui.shell.add_game_dialog import AddGameDialog

        with _tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "Alpha Quest")
            os.makedirs(root)
            with open(os.path.join(root, "AlphaQuest.exe"), "wb") as f:
                f.write(b"x")
            games = [InstalledGame("1234", "Alpha Quest", root), InstalledGame("1", "Idle Game", tmp)]
            dialog = AddGameDialog(installed_games=games)
            # Idle Game (app id 1) is already saved, so only Alpha Quest is offered.
            self.assertEqual(dialog.games_list.count(), 1)
            dialog.games_list.setCurrentRow(0)
            self.assertEqual(dialog.app_id_edit.text(), "1234")
            self.assertEqual(dialog.exe_combo.currentText(), "AlphaQuest.exe")
            dialog._on_accept()
            self.assertIsNotNone(dialog.profile)
            self.assertEqual(dialog.profile.steam_app_id, "1234")
            self.assertEqual(dialog.profile.process_name, "AlphaQuest.exe")


if __name__ == "__main__":
    unittest.main()

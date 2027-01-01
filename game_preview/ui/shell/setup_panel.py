"""Setup panel: everything the tray menu offers, in the main window.

The order follows how the app is meant to be used: set up the Steam accounts
first, sign each one in, then pick the games they play.
"""

from __future__ import annotations

import os
from typing import Callable

from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from game_preview import config
from game_preview.version import get_app_version
from game_preview.native.setup_service import is_admin
from game_preview.native.state_manager import NativeModeStateManager
from game_preview.ui.shell.widgets import CollapsibleSection

# Action names the app binds with SetupPanel.bind_actions().
SETUP_ACTIONS = (
    "setup",
    "repair",
    "cleanup",
    "launch_all",
    "kill_all",
    "open_config",
    "open_log",
    "relaunch_admin",
    "check_updates",
    "install_update",
)


def describe_accounts(usernames: list[str]) -> str:
    if not usernames:
        return "No Steam accounts are set up yet."
    shown = ", ".join(usernames[:4])
    if len(usernames) > 4:
        shown += f" and {len(usernames) - 4} more"
    noun = "account is" if len(usernames) == 1 else "accounts are"
    return f"{len(usernames)} Steam {noun} set up ({shown})."


def describe_library(path: str) -> str:
    path = (path or "").strip()
    if not path:
        return "Steam library: Steam's own folder"
    return f"Steam library: {path}"


class SetupPanel(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._actions: dict[str, Callable[[], None]] = {}
        self._buttons: dict[str, QPushButton] = {}
        self._update_ready = False
        self._build_ui()
        self.refresh()

    def bind_actions(self, actions: dict[str, Callable[[], None]]) -> None:
        self._actions = {name: fn for name, fn in actions.items() if name in SETUP_ACTIONS}
        for name, button in self._buttons.items():
            button.setEnabled(name in self._actions)
        self.refresh()

    def _button(self, name: str, text: str, tooltip: str = "") -> QPushButton:
        button = QPushButton(text, self)
        if tooltip:
            button.setToolTip(tooltip)
        button.setEnabled(False)
        button.clicked.connect(lambda _checked=False, action=name: self._run(action))
        self._buttons[name] = button
        return button

    def _run(self, name: str) -> None:
        action = self._actions.get(name)
        if action is None:
            return
        try:
            action()
        finally:
            self.refresh()

    @staticmethod
    def _muted(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("MutedText")
        label.setWordWrap(True)
        return label

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(12)

        title = QLabel("Setup")
        title.setObjectName("SectionTitle")
        root.addWidget(title)
        root.addWidget(self._muted("Set up your Steam accounts first, then pick the games they play."))

        # Step 1: Steam accounts
        accounts_content = QWidget(self)
        accounts_layout = QVBoxLayout(accounts_content)
        accounts_layout.setSpacing(8)
        self.accounts_status = QLabel("")
        self.accounts_status.setWordWrap(True)
        accounts_layout.addWidget(self.accounts_status)

        admin_row = QHBoxLayout()
        self.admin_status = self._muted("")
        admin_row.addWidget(self.admin_status, 1)
        self.relaunch_admin_button = self._button(
            "relaunch_admin",
            "Restart as administrator",
            "Setting up, repairing or removing accounts changes Windows user accounts, which needs administrator rights.",
        )
        admin_row.addWidget(self.relaunch_admin_button)
        accounts_layout.addLayout(admin_row)

        account_buttons = QHBoxLayout()
        account_buttons.addWidget(self._button("setup", "Set up accounts...", "Create or update one Windows user and Steam folder per account."))
        account_buttons.addWidget(self._button("repair", "Repair accounts...", "Reset the app-managed Windows passwords if an account can no longer sign in."))
        account_buttons.addWidget(self._button("cleanup", "Remove all accounts...", "Delete the app-managed Windows users and their Steam folders."))
        account_buttons.addStretch(1)
        accounts_layout.addLayout(account_buttons)

        library_row = QHBoxLayout()
        self.library_label = self._muted("")
        library_row.addWidget(self.library_label, 1)
        change_library = QPushButton("Change...", self)
        change_library.setToolTip("Pick the Steam library folder (the one holding steamapps) that every account uses.")
        change_library.clicked.connect(self._choose_library)
        library_row.addWidget(change_library)
        reset_library = QPushButton("Use Steam's own", self)
        reset_library.clicked.connect(lambda: self._set_library(""))
        library_row.addWidget(reset_library)
        accounts_layout.addLayout(library_row)
        accounts_layout.addWidget(
            self._muted(
                "Games in the chosen library show up in every account. After changing it, run Set up accounts again. "
                "Games in other library folders can be added inside each account's Steam (Settings > Storage)."
            )
        )

        # Step 2 and 3: sign in and pick games
        next_content = QWidget(self)
        next_layout = QVBoxLayout(next_content)
        next_layout.addWidget(
            self._muted(
                "2. Add your games in Settings > Games by picking them from the games installed in Steam.\n"
                "3. Pick each account's game in Accounts and start it. Steam asks each account to sign in "
                "the first time. Accounts can play different games; an account with no game only starts Steam."
            )
        )
        next_buttons = QHBoxLayout()
        open_accounts = QPushButton("Open Accounts", self)
        open_accounts.clicked.connect(lambda: self._show_panel("accounts"))
        next_buttons.addWidget(open_accounts)
        open_games = QPushButton("Open Games settings", self)
        open_games.clicked.connect(lambda: self._show_panel("settings"))
        next_buttons.addWidget(open_games)
        next_buttons.addStretch(1)
        next_layout.addLayout(next_buttons)

        # All accounts
        all_content = QWidget(self)
        all_layout = QHBoxLayout(all_content)
        all_layout.addWidget(self._button("launch_all", "Launch all (not running)"))
        all_layout.addWidget(self._button("kill_all", "Close all accounts...", "Force-close Steam and the games for every account."))
        all_layout.addStretch(1)

        # Updates
        updates_content = QWidget(self)
        updates_layout = QVBoxLayout(updates_content)
        self.update_status = self._muted("")
        updates_layout.addWidget(self.update_status)
        update_buttons = QHBoxLayout()
        update_buttons.addWidget(self._button("check_updates", "Check for updates"))
        update_buttons.addWidget(
            self._button("install_update", "Install update", "Download the new version and restart Game Preview with it.")
        )
        update_buttons.addStretch(1)
        updates_layout.addLayout(update_buttons)

        # Files
        files_content = QWidget(self)
        files_layout = QHBoxLayout(files_content)
        files_layout.addWidget(self._button("open_config", "Open config file"))
        files_layout.addWidget(self._button("open_log", "Open log folder"))
        files_layout.addStretch(1)

        root.addWidget(CollapsibleSection("1. Steam accounts", accounts_content, collapsed=False, parent=self))
        root.addWidget(CollapsibleSection("Next steps", next_content, collapsed=False, parent=self))
        root.addWidget(CollapsibleSection("All accounts", all_content, collapsed=False, parent=self))
        root.addWidget(CollapsibleSection("Updates", updates_content, collapsed=False, parent=self))
        root.addWidget(CollapsibleSection("Files", files_content, collapsed=True, parent=self))
        root.addStretch(1)

    def set_update_status(self, text: str, *, update_ready: bool = False) -> None:
        self.update_status.setText(text)
        self._update_ready = update_ready
        install = self._buttons.get("install_update")
        if install is not None:
            install.setEnabled(update_ready and "install_update" in self._actions)

    def _show_panel(self, panel_id: str) -> None:
        shell = self.window()
        if hasattr(shell, "show_panel"):
            shell.show_panel(panel_id)

    def _choose_library(self) -> None:
        start = str(config.load_config().get("native_mode", {}).get("steam_library_path", "") or "")
        folder = QFileDialog.getExistingDirectory(self, "Pick a Steam library folder", start)
        if not folder:
            return
        if not os.path.isdir(os.path.join(folder, "steamapps")):
            QMessageBox.warning(
                self,
                "Steam library",
                "That folder has no steamapps folder inside it. Pick the library folder itself, "
                "for example D:\\SteamLibrary.",
            )
            return
        self._set_library(os.path.normpath(folder))

    def _set_library(self, path: str) -> None:
        cfg = config.load_config()
        cfg.setdefault("native_mode", {})["steam_library_path"] = path
        config.save_config(cfg)
        self.refresh()

    def refresh(self) -> None:
        try:
            instances = NativeModeStateManager().list_instances()
        except Exception:
            instances = []
        self.accounts_status.setText(describe_accounts([inst.local_username for inst in instances if inst.local_username]))

        admin = is_admin()
        if admin:
            self.admin_status.setText("Running as administrator, so account setup is available.")
        else:
            self.admin_status.setText("Setting up, repairing or removing accounts needs administrator rights.")
        self.relaunch_admin_button.setVisible(not admin)

        native = config.load_config().get("native_mode", {})
        self.library_label.setText(describe_library(str(native.get("steam_library_path", "") or "")))

        if not self.update_status.text():
            self.update_status.setText(f"You have version {get_app_version()}.")
        install = self._buttons.get("install_update")
        if install is not None:
            install.setEnabled(self._update_ready and "install_update" in self._actions)

        has_accounts = bool(instances)
        for name in ("repair", "cleanup", "launch_all", "kill_all"):
            button = self._buttons.get(name)
            if button is not None:
                button.setEnabled(has_accounts and name in self._actions)

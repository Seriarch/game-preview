"""Dialog for adding a game by picking it from the games installed in Steam."""

from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from game_preview import config, game_profile
from game_preview.native.steam_locator import (
    InstalledGame,
    SteamLocatorError,
    find_game_exe_candidates,
    get_primary_steam_path,
    list_installed_games,
)


class AddGameDialog(QDialog):
    """Pick an installed Steam game; the app id and exe are filled in for you."""

    def __init__(self, parent: QWidget | None = None, installed_games: list[InstalledGame] | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add game")
        self.resize(560, 560)
        self.profile: game_profile.GameProfile | None = None
        self._selected: InstalledGame | None = None

        root = QVBoxLayout(self)

        intro = QLabel("Pick a game you have installed in Steam.")
        intro.setWordWrap(True)
        root.addWidget(intro)

        self.search_edit = QLineEdit(self)
        self.search_edit.setPlaceholderText("Search installed games")
        self.search_edit.textChanged.connect(self._apply_filter)
        root.addWidget(self.search_edit)

        self.games_list = QListWidget(self)
        self.games_list.currentItemChanged.connect(self._on_game_selected)
        root.addWidget(self.games_list, 1)

        self.status_label = QLabel("")
        self.status_label.setObjectName("MutedText")
        self.status_label.setWordWrap(True)
        root.addWidget(self.status_label)

        form = QFormLayout()
        self.name_edit = QLineEdit(self)
        self.name_edit.setPlaceholderText("Name shown in Game Preview")
        form.addRow("Name", self.name_edit)

        exe_row = QHBoxLayout()
        self.exe_combo = QComboBox(self)
        self.exe_combo.setEditable(True)
        self.exe_combo.setToolTip(
            "The program that opens the game window. The best guess is picked for you; "
            "if the previews stay empty, pick another one or browse to it."
        )
        exe_row.addWidget(self.exe_combo, 1)
        browse = QPushButton("Browse...", self)
        browse.clicked.connect(self._browse_exe)
        exe_row.addWidget(browse)
        form.addRow("Game program", exe_row)
        root.addLayout(form)

        self.advanced_box = QGroupBox("More options", self)
        self.advanced_box.setCheckable(True)
        self.advanced_box.setChecked(False)
        advanced = QFormLayout(self.advanced_box)
        self.app_id_edit = QLineEdit(self.advanced_box)
        self.app_id_edit.setPlaceholderText("Filled in when you pick a game")
        self.args_edit = QLineEdit(self.advanced_box)
        self.args_edit.setPlaceholderText("Optional extra launch arguments")
        self.title_edit = QLineEdit(self.advanced_box)
        self.title_edit.setPlaceholderText("Optional text the game window title must contain")
        advanced.addRow("Steam app id", self.app_id_edit)
        advanced.addRow("Launch arguments", self.args_edit)
        advanced.addRow("Window title contains", self.title_edit)
        self.advanced_box.toggled.connect(self._set_advanced_visible)
        self._set_advanced_visible(False)
        root.addWidget(self.advanced_box)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self)
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

        self._games: list[InstalledGame] = []
        self._load_games(installed_games)

    def _set_advanced_visible(self, visible: bool) -> None:
        for widget in (self.app_id_edit, self.args_edit, self.title_edit):
            widget.setVisible(visible)
            label = self.advanced_box.layout().labelForField(widget)
            if label is not None:
                label.setVisible(visible)

    def _load_games(self, installed_games: list[InstalledGame] | None) -> None:
        if installed_games is None:
            try:
                installed_games = list_installed_games(get_primary_steam_path())
            except SteamLocatorError as e:
                installed_games = []
                self.status_label.setText(f"Couldn't find Steam on this PC ({e}). You can still fill in the game under More options.")
                self.advanced_box.setChecked(True)
        existing_ids = {p.steam_app_id for p in game_profile.list_profiles(config.load_config())}
        self._games = [game for game in installed_games if game.app_id not in existing_ids]
        if installed_games and not self._games:
            self.status_label.setText("Every installed game is already added.")
        elif installed_games:
            self.status_label.setText(f"{len(self._games)} installed games found.")
        elif not self.status_label.text():
            self.status_label.setText("No installed Steam games found. You can fill in the game under More options.")
            self.advanced_box.setChecked(True)
        self._apply_filter()

    def _apply_filter(self) -> None:
        needle = self.search_edit.text().strip().lower()
        self.games_list.clear()
        for game in self._games:
            if needle and needle not in game.name.lower():
                continue
            item = QListWidgetItem(game.name)
            item.setData(Qt.ItemDataRole.UserRole, game.app_id)
            item.setToolTip(game.install_dir)
            self.games_list.addItem(item)

    def _on_game_selected(self, current: QListWidgetItem | None, _previous: QListWidgetItem | None) -> None:
        if current is None:
            return
        app_id = str(current.data(Qt.ItemDataRole.UserRole) or "")
        game = next((g for g in self._games if g.app_id == app_id), None)
        if game is None:
            return
        self._selected = game
        self.name_edit.setText(game.name)
        self.app_id_edit.setText(game.app_id)
        self.exe_combo.clear()
        candidates = find_game_exe_candidates(game)
        for rel in candidates:
            self.exe_combo.addItem(rel)
        if not candidates:
            self.exe_combo.setEditText("")
            self.status_label.setText(f"Couldn't find the game program for {game.name}. Press Browse to pick it.")
        elif len(candidates) > 1:
            self.status_label.setText(f"Picked the most likely game program for {game.name}. You can choose another one.")
        else:
            self.status_label.setText(f"Found the game program for {game.name}.")

    def _browse_exe(self) -> None:
        start = self._selected.install_dir if self._selected and os.path.isdir(self._selected.install_dir) else ""
        path, _ = QFileDialog.getOpenFileName(self, "Pick the game program", start, "Programs (*.exe)")
        if path:
            self.exe_combo.setEditText(os.path.normpath(path))

    def _on_accept(self) -> None:
        existing = {p.key for p in game_profile.list_profiles(config.load_config())}
        data = game_profile.profile_data_from_pick(
            name=self.name_edit.text(),
            app_id=self.app_id_edit.text(),
            exe_path=self.exe_combo.currentText(),
            install_dir=self._selected.install_dir if self._selected else "",
            launch_args=self.args_edit.text(),
            window_title_contains=self.title_edit.text(),
        )
        if not data["steam_app_id"]:
            QMessageBox.warning(self, "Add game", "Pick a game from the list, or fill in its Steam app id under More options.")
            return
        if not data["process_name"]:
            QMessageBox.warning(self, "Add game", "Pick the game program, or press Browse to find it.")
            return
        try:
            self.profile = game_profile.profile_from_dict(game_profile.make_profile_key(data["name"], existing), data)
        except game_profile.GameProfileError as e:
            QMessageBox.warning(self, "Add game", str(e))
            return
        self.accept()

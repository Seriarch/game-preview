# Game Preview

<img src="preview.gif" alt="Preview" width="50%" loop="infinite" />

Game Preview is a Windows-only utility for running several copies of a Steam game on one PC, each signed in to its own Steam account. It shows live previews of every game window as small overlay tiles, and you click a tile (or press a hotkey) to switch to that window.

It works with any Steam game: you add the game once by its Steam app id and exe name, and the app launches, finds and previews that game's windows.

Based on [BitCraft Preview](https://github.com/KaiEKum/bitcraft-preview) by KaiEKum, used under the MIT license. The original copyright notice is kept in `LICENSE`.

The project supports two modes:

- Native Mode: run multiple game instances without Sandboxie. The app creates and manages a local Windows account and a Steam folder for each instance.
- Sandboxie Mode: for users who already run the game through Sandboxie Plus and only want the live preview overlay.

## Overview

Game Preview uses the Windows Desktop Window Manager thumbnail API instead of full screen capture, which keeps previews fast and relatively low overhead.

Native Mode is the main setup. Each configured instance maps to its own local Windows user such as `multibox1` and its own Steam launcher copy under `C:\GamePreview\SteamInstances`. The tray and the GUI are the control surface for launching and managing those instances.

Sandboxie Mode still works if you already run the game through Sandboxie Plus, but it is the secondary path and mainly meant for preview-only use.

## Features

- Works with any Steam game through game profiles.
- Multiboxing without Sandboxie through the app's native account and launch management.
- Graphical user interface to manage accounts, games and settings.
- Update notifier for new releases.
- Live DWM preview overlays for each game window.
- Click-to-focus switching.
- Optional hotkey-based switching between game windows.
- Optional hiding of the active window's overlay.
- Per-instance labels via `overlay_nickname`.

## Fair use and game rules

Game Preview only starts Steam and the game for each account, shows previews of the game windows, and brings a window to the front when you click its tile or press the switch hotkey. It reads no game memory and sends no gameplay input: it never plays, clicks or types inside a game for you. To bring a window to the front, Windows sometimes refuses a plain focus request, and then the app briefly taps the Alt key once, which is a standard way to let a program switch the active window.

Whether running several accounts is allowed is up to each game's rules, and it's your responsibility to follow them. Some games allow multiboxing as long as every action on every account is done by you by hand, and forbid scripting or automating account actions. Others forbid more than one client. Check the game's terms before you use this tool with it.

## Modes

### Native Mode

Native Mode is the primary supported workflow.

It provides:

- Multiboxing without Sandboxie.
- App-managed local Windows users.
- Per-instance Steam launcher roots.
- One-click setup from the system tray.
- Easy cleanup and removal from the system tray.
- Overlay labels that map to native instance config rather than window-title parsing.

### Sandboxie Mode

Sandboxie Mode remains available for users who already run the game inside Sandboxie Plus.

It provides:

- Discovery of the game's windows from Sandboxie sessions.
- Sandbox-name labels parsed from window titles.
- Overlay previews for those windows.

It does not provision accounts, manage Steam roots, or act as the primary launch path.

## Installation

1. Open the repository's **Actions** tab and pick the latest green **Build GamePreview.exe** run on `main`.
2. Under **Artifacts**, download `GamePreview-windows` (you need to be signed in to GitHub with access to the repo).
3. Extract the zip to a folder.
4. Run `GamePreview.exe`. For Native Setup, right-click it and choose **Run as administrator**.

Artifacts are kept for 30 days; run the workflow again from the Actions tab (**Run workflow**) to get a fresh build.

## Quick Start

### Recommended Setup: Native Mode

Native setup requires **Administrator privileges** because it provisions and manages local Windows user accounts. Normal use does not require those privileges.

1. Launch Game Preview.

2. Add your game in Settings > Game (see [Adding a game](#adding-a-game)).

3. Open the tray icon and run native setup.

4. Use the `Native Accounts` menu or the Accounts panel for daily use.

5. For each configured instance, the first action adapts automatically:

- `Launch` when neither `steam.exe` nor the game's exe is running for that native user.
- `Restart` when the instance is already running.

6. If needed, use `Open Account Chooser` from the tray for a specific native instance to sign that copy of Steam in to its account.

### Optional Setup: Sandboxie Mode

If you run clients under Sandboxie Plus, add your game in Settings > Game, then launch Game Preview and let it discover the windows. In that mode, it serves as a preview overlay rather than a managed launcher.

## Adding a game

No game is built in. Until you add one, the app finds no windows and native setup asks you to add a game first.

**From the GUI:** open Settings, then the **Game** section. Press **Add game...** and fill in:

- **Steam app id**: the number in the game's store address, `store.steampowered.com/app/<id>`.
- **Process name**: the exe that owns the game window, as Task Manager shows it (for example `MyGame-Win64-Shipping.exe`).
- Optional: the exe's path inside the install folder, extra launch arguments, and text the window title must contain.

You can add several games and switch between them in **Active game**.

**From `config.json`:**

```json
"games": {
    "active": "my-game",
    "profiles": {
        "my-game": {
            "name": "My Game",
            "steam_app_id": "123456",
            "process_name": "MyGame.exe",
            "install_dir_names": ["My Game"],
            "exe_relative_path": "",
            "launch_args": "",
            "window_title_contains": "",
            "window_title_excludes": []
        }
    }
}
```

`window_title_excludes` skips extra windows the game's exe opens, such as a mod loader console.

Notes:

- Native accounts (local Windows users and Steam folders) are not tied to a game. If the new game lives in a different Steam library folder than the last one, run **Native Setup** again as Administrator so each account's `steamapps` link points at that library.
- New native accounts are named from `native_mode.local_user_prefix` (default `multibox`, giving `multibox1`, `multibox2`, ...). Accounts that already exist keep their names.
- Some games can't be multiboxed this way: games whose anti-cheat blocks multiple clients, games that use their own launcher instead of starting straight from Steam, and games that refuse a second copy on the same PC.

## Tray Menu

The tray icon is the main control surface. (the GUI covers most of it too)

- `Native Accounts`: per-instance launch or restart, account chooser, kill, entity ID, and overlay label management.
- `Launch All (Not Running)`: launches all configured native instances that are not already running.
- `Kill All Instances`: force-kills Steam and the game across all configured native users.
- `Native Setup...` and `Native Cleanup...`: setup or remove app-managed native artifacts. (Requires running as admin)

To exit, right-click the tray icon and choose `Quit`.

## Configuration

Game Preview creates `config.json` automatically.

Packaged builds store config here:

- `%LOCALAPPDATA%\GamePreview\config.json`

Development runs store config here:

- repository root `config.json`

This keeps native configuration, encrypted windows passwords, and user settings persistent across rebuilds and updates.

Example:

```json
{
      "mode": "native",
      "UserSettings": {
            "inline_label": true,
            "preview_opacity": 0.8,
            "hover_zoom_enabled": true,
            "hover_zoom_percent": 200,
            "hide_active_window_overlay": false,
            "switch_window_enabled": true,
            "switch_window_hotkey": "MOUSE5",
            "preview_tile_width": 300,
            "preview_tile_height": 200
      },
      "native_mode": {
            "enabled": true,
            "setup_completed": true,
            "max_instances": 3,
            "steam_instance_root": "C:\\GamePreview\\SteamInstances",
            "instances": []
      },
      "sandboxie_mode": {
            "enabled": true,
            "instances": []
      }
}
```

### Native Labels

Native instances display either `overlay_nickname` or `instance_id`.

Example:

```json
{
   "native_mode": {
      "instances": [
         {
            "instance_id": "steam1",
            "local_username": "multibox1",
            "overlay_nickname": "Main"
         },
         {
            "instance_id": "steam2",
            "local_username": "multibox2",
            "overlay_nickname": "Alt"
         }
      ]
   }
}
```

These labels can also be changed directly from the tray menu.

## Troubleshooting

- No windows found: check that a game is selected in Settings > Game and that its process name matches the exe Task Manager shows for the game window.
- Blank or black thumbnails: DWM thumbnails can fail in some fullscreen or overlay-heavy configurations. Borderless or windowed mode is usually more reliable.
- Native restart still leaves stale profile folders: check `%LOCALAPPDATA%\GamePreview\game_preview.log` for profile-unload wait warnings.
- Native launch fails with `[WinError 1327] Account restrictions are preventing this user from signing in`: run `Native Repair...` from the tray tools menu as Administrator. Repair resets app-managed `multibox1`, `multibox2`, ... passwords, marks them as non-expiring, and updates encrypted config. This usually means the local Windows password policy expired the managed account passwords.
- Tray shows `Restart` instead of `Launch`: Game Preview detected `steam.exe` or the game's exe already running for that native account.
- Migrating from older builds: if you previously had a `config.json` next to the executable, move it to `%LOCALAPPDATA%\GamePreview\config.json`.

## Uninstall

If you want to remove the native setup cleanly, use the tray's native cleanup action before deleting the app files.

After cleanup, also check `C:\Users` for leftover native user profile folders such as `multibox1`, `multibox2`, or suffixed folders like `multibox1.PCNAME`. Windows sometimes keeps those behind even after account cleanup, so they may need to be deleted manually.

## Local Development

1. Clone the repository:

```powershell
git clone https://github.com/Seriarch/game-preview.git
cd game-preview
```

2. Create a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\activate
```

3. Install in editable mode:

```powershell
pip install -e .
```

## Packaging

PyInstaller is used for packaged Windows builds.

The `Build GamePreview.exe` GitHub Actions workflow (`.github/workflows/build-exe.yml`) builds it on every push to `main` and every pull request. To build locally with the same options:

```powershell
pip install "pyinstaller>=6,<7"
pyinstaller game_preview/__main__.py --name GamePreview --windowed --noconfirm --icon game_preview/assets/icon.ico --add-data "game_preview/assets;assets" --add-data "pyproject.toml;."
```

The packaged output is written to `dist\GamePreview\`.

## Versioning

App release version uses `pyproject.toml` as the single source of truth.

- Bump version only in `pyproject.toml` under `[project].version`.
- Do not add or edit a separate hardcoded app `__version__` constant.

## Credits

- Icons created by XATE Media ([xate.eu](https://xate.eu))

## License

See `LICENSE`.

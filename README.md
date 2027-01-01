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
- Everything in one window: Setup, Accounts and Settings panels.
- Each account can play a different game, or run Steam only.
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
4. Run `GamePreview.exe`. When Setup needs administrator rights, press **Restart as administrator** there, or right-click the exe and choose **Run as administrator**.

Artifacts are kept for 30 days; run the workflow again from the Actions tab (**Run workflow**) to get a fresh build.

## Quick Start

### Recommended Setup: Native Mode

Everything is done from the main window; the tray icon is only a shortcut. Setting up, repairing or removing accounts needs **Administrator rights**, because it creates local Windows users. Normal use does not.

1. Start Game Preview. With no accounts yet, it opens on the **Setup** panel.
2. If Setup says it needs administrator rights, press **Restart as administrator**.
3. Press **Set up accounts...** and choose how many Steam accounts you want to run at once. Each gets its own Windows user (`multibox1`, `multibox2`, ...) and Steam folder.
4. Add your games in **Settings > Games** by picking them from the games installed in Steam (see [Adding a game](#adding-a-game)).
5. In **Accounts**, pick the game each account plays. Accounts can play different games, for example two idle games at once. An account with no game only starts Steam.
6. Press the start button on an account, or **Launch all** in Setup. The first time, Steam asks each account to sign in to its own Steam account. To switch an account to another Steam login later, right-click it and choose **Open Steam account chooser**.
7. Preview tiles show each account's game window, and click or hotkey switching moves between them.

### Optional Setup: Sandboxie Mode

If you run clients under Sandboxie Plus, add your game in Settings > Games and choose it there. Game Preview then previews that game's windows from any user. In that mode it is a preview overlay rather than a launcher.

## Adding a game

No game is built in. Steam accounts come first, and games are added afterwards.

**From the GUI:** open **Settings**, then **Games**, and press **Add game...**. The dialog lists the games installed in Steam, across all your Steam library folders. Pick one and Game Preview fills in its Steam app id and finds the program that opens the game window (for Unreal games, the `*-Win64-Shipping.exe`). If the previews stay empty, choose another program from the list or press **Browse...**. **More options** lets you type the Steam app id yourself, add launch arguments, or require text in the window title.

Then pick each account's game in **Accounts**, or press **Use this game for all accounts**. **Remove** deletes a saved game; accounts that used it go back to Steam only.

**From `config.json`:** games are saved under `games.profiles`, and each account's game is the `game_key` on its entry in `native_mode.instances` (`""` for Steam only).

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

`games.active` is the game watched in Sandboxie mode. `window_title_excludes` skips extra windows the game's exe opens, such as a mod loader console.

Notes:

- Accounts are set up before any game, so each account's `steamapps` folder links to one Steam library: Steam's own folder, or the one chosen under **Setup > Steam library**. Games in that library show up in every account. For games in another library folder, either change the Setup library and run **Set up accounts** again, or add that folder inside each account's Steam (Settings > Storage).
- New native accounts are named from `native_mode.local_user_prefix` (default `multibox`). Accounts that already exist keep their names.
- Changing an account's game takes effect the next time that account is started.
- Some games can't be multiboxed this way: games whose anti-cheat blocks multiple clients, games that use their own launcher instead of starting straight from Steam, and games that refuse a second copy on the same PC.

## Updates

Packaged builds update themselves from this repository's GitHub Releases. Game Preview checks at start and every 30 minutes; when a newer release exists, a banner offers **Update now**, and **Setup > Updates** has **Check for updates** and **Install update**. The update downloads `GamePreview-windows.zip` from the release, checks its published SHA-256 checksum, waits for Game Preview to close, copies the new files over the old ones and starts the new version. Settings and accounts live in `%LOCALAPPDATA%\GamePreview`, so they are kept.

To publish a release: bump `version` in `pyproject.toml` and merge. Then on GitHub open **Releases > Draft a new release**, create a tag matching that version (for example `v0.5.0`) and press **Publish release**. The **Release GamePreview.exe** workflow builds the app and attaches `GamePreview-windows.zip` to the release within a few minutes; the app only offers the update once that file is there.

The app can only see releases of a public repository. `SystemSettings.update_repo` in `config.json` sets which `owner/repo` it checks.

## Tray Menu

The tray icon is a shortcut. Everything in it is also in the main window (Setup and Accounts panels). Double-click the tray icon to open the window.

- `Open GUI`, `Open Setup`, `Open Settings`: open the main window.
- `Native Accounts`: per-account launch or restart, account chooser, kill, and overlay label.
- `Tools`: set up, repair or remove accounts, open the config file or log folder.

To exit, right-click the tray icon and choose `Quit`, or use the exit button in the main window.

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

These labels can also be changed in Accounts (right-click an account, then Edit) or from the tray menu.

## Troubleshooting

- No windows found: check that a game is selected in Settings > Game and that its process name matches the exe Task Manager shows for the game window.
- Blank or black thumbnails: DWM thumbnails can fail in some fullscreen or overlay-heavy configurations. Borderless or windowed mode is usually more reliable.
- Native restart still leaves stale profile folders: check `%LOCALAPPDATA%\GamePreview\game_preview.log` for profile-unload wait warnings.
- Native launch fails with `[WinError 1327] Account restrictions are preventing this user from signing in`: press **Repair accounts...** in Setup (as administrator). Repair resets app-managed `multibox1`, `multibox2`, ... passwords, marks them as non-expiring, and updates encrypted config. This usually means the local Windows password policy expired the managed account passwords.
- Tray shows `Restart` instead of `Launch`: Game Preview detected `steam.exe` or the game's exe already running for that native account.
- Migrating from older builds: if you previously had a `config.json` next to the executable, move it to `%LOCALAPPDATA%\GamePreview\config.json`.

## Uninstall

If you want to remove the native setup cleanly, press **Remove all accounts...** in Setup (as administrator) before deleting the app files.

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

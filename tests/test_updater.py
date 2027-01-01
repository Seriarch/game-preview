import os
import tempfile
import unittest
import zipfile

from game_preview import updater


class UpdaterTests(unittest.TestCase):
    def test_versions(self) -> None:
        self.assertTrue(updater.is_newer("0.5.1", "0.5.0"))
        self.assertTrue(updater.is_newer("v1.0.0", "0.9.9"))
        self.assertFalse(updater.is_newer("0.5.0", "0.5.0"))
        self.assertFalse(updater.is_newer("nightly", "0.5.0"))

    def test_update_repo_comes_from_config_and_is_validated(self) -> None:
        self.assertEqual(updater.get_update_repo({"SystemSettings": {"update_repo": "someone/tool"}}), "someone/tool")
        self.assertEqual(updater.get_update_repo({"SystemSettings": {"update_repo": "bad repo/../x"}}), updater.DEFAULT_UPDATE_REPO)
        self.assertEqual(updater.get_update_repo({}), updater.DEFAULT_UPDATE_REPO)

    def test_picks_the_windows_zip_and_its_checksum(self) -> None:
        release = {
            "tag_name": "v0.5.0",
            "assets": [
                {"name": "notes.txt"},
                {"name": updater.ASSET_NAME, "digest": "sha256:ABC123", "browser_download_url": "https://github.com/x"},
            ],
        }
        asset = updater.select_asset(release)
        self.assertEqual(asset["name"], updater.ASSET_NAME)
        self.assertEqual(updater.expected_sha256(asset), "abc123")
        self.assertIsNone(updater.select_asset({"assets": []}))

    def test_only_downloads_from_github(self) -> None:
        updater._check_download_url("https://github.com/Seriarch/game-preview/releases/download/v0.5.0/x.zip")
        with self.assertRaises(updater.UpdateError):
            updater._check_download_url("https://example.com/x.zip")
        with self.assertRaises(updater.UpdateError):
            updater._check_download_url("http://github.com/x.zip")

    def test_extract_finds_the_exe_and_refuses_unsafe_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            good = os.path.join(tmp, "good.zip")
            with zipfile.ZipFile(good, "w") as z:
                z.writestr(updater.EXE_NAME, b"exe")
                z.writestr("_internal/assets/icon.ico", b"ico")
            folder = updater.extract_update(good, os.path.join(tmp, "out"))
            self.assertTrue(os.path.isfile(os.path.join(folder, updater.EXE_NAME)))

            bad = os.path.join(tmp, "bad.zip")
            with zipfile.ZipFile(bad, "w") as z:
                z.writestr("../evil.exe", b"x")
            with self.assertRaises(updater.UpdateError):
                updater.extract_update(bad, os.path.join(tmp, "out2"))

    def test_helper_script_waits_copies_and_restarts(self) -> None:
        script = updater.build_updater_script(4242, r"C:\Temp\new", r"C:\Games\GamePreview")
        self.assertIn('PID eq 4242', script)
        self.assertIn(r'robocopy "C:\Temp\new" "C:\Games\GamePreview" /E', script)
        self.assertIn("GamePreview.exe", script)
        with self.assertRaises(updater.UpdateError):
            updater.build_updater_script(1, 'C:\\a" & evil', r"C:\b")


if __name__ == "__main__":
    unittest.main()

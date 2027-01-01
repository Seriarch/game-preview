import unittest
from unittest.mock import patch

from game_preview.native import process_launcher
from game_preview.native.process_launcher import ProcessLaunchError, ProcessLauncher


class _FakeAdvapiOk:
    def __init__(self, pid: int = 1234) -> None:
        self.pid = pid

    def CreateProcessWithLogonW(self, username, domain, password, logon_flags, app_name, cmd_line, creation_flags, env, cwd, startup_info, proc_info):
        # proc_info is a byref(PROCESS_INFORMATION), write into the underlying object.
        proc = proc_info._obj
        proc.dwProcessId = self.pid
        proc.hThread = 111
        proc.hProcess = 222
        return 1


class _FakeAdvapiFail:
    def CreateProcessWithLogonW(self, *args, **kwargs):
        return 0


class _FakeKernel32:
    def __init__(self) -> None:
        self.closed = []

    def CloseHandle(self, handle):
        self.closed.append(handle)
        return 1


class ProcessLauncherTests(unittest.TestCase):
    def test_launch_silent_returns_pid_and_closes_handles(self) -> None:
        launcher = ProcessLauncher()
        fake_advapi = _FakeAdvapiOk(pid=7777)
        fake_kernel = _FakeKernel32()

        with patch.object(process_launcher, "advapi32", fake_advapi), patch.object(process_launcher, "kernel32", fake_kernel):
            pid = launcher.launch_silent(
                username="multibox1",
                password="pw",
                exe_path=r"C:\GamePreview\SteamInstances\Steam1\steam.exe",
                args="-silent",
            )

        self.assertEqual(pid, 7777)
        self.assertIn(111, fake_kernel.closed)
        self.assertIn(222, fake_kernel.closed)

    def test_launch_foreground_failure_raises(self) -> None:
        launcher = ProcessLauncher()
        fake_advapi = _FakeAdvapiFail()
        fake_kernel = _FakeKernel32()

        with patch.object(process_launcher, "advapi32", fake_advapi), patch.object(process_launcher, "kernel32", fake_kernel):
            with self.assertRaises(ProcessLaunchError):
                launcher.launch_foreground(
                    username="multibox1",
                    password="badpw",
                    exe_path=r"C:\GamePreview\SteamInstances\Steam1\steam.exe",
                    args="",
                )

    def test_taskkill_for_user_targets_steam_and_game_only(self) -> None:
        launcher = ProcessLauncher()

        captured = {}

        def _fake_create_process(**kwargs):
            captured.update(kwargs)
            return 1

        with patch.object(launcher, "_create_process", side_effect=_fake_create_process):
            launcher.taskkill_for_user(username="multibox1", password="pw", game_process_name="Game.exe")

        command_line = captured["command_line"]
        self.assertIn('USERNAME eq multibox1', command_line)
        self.assertIn('/IM steam.exe', command_line)
        self.assertIn('/IM Game.exe', command_line)
        self.assertIn('/T', command_line)


    def test_taskkill_for_user_uses_given_game_process(self) -> None:
        launcher = ProcessLauncher()
        captured = {}

        def _fake_create_process(**kwargs):
            captured.update(kwargs)
            return 1

        with patch.object(launcher, "_create_process", side_effect=_fake_create_process):
            launcher.taskkill_for_user(username="multibox1", password="pw", game_process_name="OtherGame.exe")

        self.assertIn("/IM OtherGame.exe", captured["command_line"])
        self.assertNotIn("/IM Game.exe", captured["command_line"])


    def test_taskkill_without_a_game_only_targets_steam(self) -> None:
        launcher = ProcessLauncher()
        captured = {}

        def _fake_create_process(**kwargs):
            captured.update(kwargs)
            return 1

        with patch.object(launcher, "_create_process", side_effect=_fake_create_process), patch(
            "game_preview.game_profile.get_active_profile", return_value=None
        ):
            launcher.taskkill_for_user(username="multibox1", password="pw")

        self.assertTrue(captured["command_line"].endswith("/IM steam.exe"))


if __name__ == "__main__":
    unittest.main()

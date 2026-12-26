"""Foreground guard tests without needing a live desktop."""

import ctypes
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lightroom-classic/scripts"))
import foreground


class ForegroundTest(unittest.TestCase):
    def test_windows_guard(self):
        for mode in ["ok", "different_app", "window_changed", "stale", "denied"]:
            with self.subTest(mode=mode):
                self.exercise(mode)

    def exercise(self, mode):
        user, kernel = Mock(), Mock()
        title = "Test catalog É - Lightroom Classic"
        user.GetForegroundWindow.side_effect = [452, 453 if mode == "window_changed" else 452]

        def process_id(hwnd, pid):
            pid._obj.value = 542
            return 1

        def image_name(handle, flags, path, length):
            path.value = "C:\\Apps\\" + (
                "other.exe" if mode == "different_app" else "Lightroom.exe"
            )
            return 1

        def window_text(hwnd, buf, length):
            buf.value = title
            return len(title)

        user.GetWindowThreadProcessId.side_effect = process_id
        user.GetWindowTextW.side_effect = window_text
        kernel.OpenProcess.return_value = None if mode == "denied" else 5
        kernel.QueryFullProcessImageNameW.side_effect = image_name
        with (
            patch.object(ctypes, "WinDLL", create=True, side_effect=[user, kernel]),
            patch.object(sys, "platform", "win32"),
        ):
            if mode == "ok":
                self.assertEqual(foreground.probe(title), {"pid": 542, "title": title})
            else:
                with self.assertRaises(RuntimeError):
                    foreground.probe("Different" if mode == "stale" else title)
        if mode == "denied":
            kernel.CloseHandle.assert_not_called()
        else:
            kernel.CloseHandle.assert_called_once_with(5)

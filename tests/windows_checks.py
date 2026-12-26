"""Windows integration tests. No user input, foreground changes or external windows."""

import ctypes as C
import importlib.util
import json
import os
import subprocess
import sys
import unittest
from ctypes import wintypes as W
from pathlib import Path, PureWindowsPath
from unittest.mock import patch

from evaluate import Job, expect, snapshot


def window_probe(skill):
    spec = importlib.util.spec_from_file_location("guard", skill / "scripts/foreground.py")
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    title = "Synthetic É 東京 - Lightroom Classic"
    user = C.WinDLL("user32", use_last_error=True)
    create = guard.bind(
        user,
        "CreateWindowExW",
        W.HWND,
        W.DWORD,
        W.LPCWSTR,
        W.LPCWSTR,
        W.DWORD,
        C.c_int,
        C.c_int,
        C.c_int,
        C.c_int,
        W.HWND,
        W.HMENU,
        W.HINSTANCE,
        C.c_void_p,
    )
    # An invisible STATIC window belongs only to this process. CI need not have focus.
    hwnd = create(0, "STATIC", title, 0, 0, 0, 0, 0, None, None, None, None)
    if not hwnd:
        raise C.WinError(C.get_last_error())
    real_bind = guard.bind

    def bind(lib, name, *args):
        fn = real_bind(lib, name, *args)
        return (lambda: hwnd) if name == "GetForegroundWindow" else fn

    def simulated_name(image):
        # QueryFullProcessImageNameW must have returned this interpreter's real path.
        # Windows venv launchers can redirect to the base Python executable.
        interpreters = (sys.executable, getattr(sys, "_base_executable", sys.executable))
        expect(any(Path(image).samefile(p) for p in interpreters), "unexpected process image")
        return PureWindowsPath("Lightroom.exe")

    case = unittest.TestCase()
    try:
        with patch.object(guard, "bind", bind):
            with case.assertRaisesRegex(RuntimeError, "Expected Lightroom"):
                guard.probe(title)
            # Only the positive path substitutes the basename as well as the foreground HWND.
            with patch.object(guard, "PureWindowsPath", simulated_name):
                case.assertEqual(guard.probe(title), {"pid": os.getpid(), "title": title})
                with case.assertRaisesRegex(RuntimeError, "Window title changed"):
                    guard.probe("Stale title")
    finally:
        real_bind(user, "DestroyWindow", W.BOOL, W.HWND)(hwnd)


def file_lock(root, skill):
    work = root / "PowerShell É 東京"
    work.mkdir()
    job = Job(work, skill)
    job.prepare()
    job.render()
    original = snapshot(work)
    # Open the middle file with FileShare.None in a different process. The other
    # two should still verify, and a retry after Dispose must need no new files.
    command = """
    $ErrorActionPreference = 'Stop'
    $lock = [IO.File]::Open($env:TEST_TIFF, 'Open', 'Read', 'None')
    try {
        & $env:TEST_PYTHON -B $env:TEST_CLI verify $env:TEST_RUN
        $code = $LASTEXITCODE
    } finally {
        $lock.Dispose()
    }
    exit $code
    """
    result = subprocess.run(
        ["pwsh", "-NoProfile", "-NonInteractive", "-Command", command],
        env=dict(
            os.environ,
            TEST_PYTHON=sys.executable,
            TEST_CLI=str(job.cli),
            TEST_RUN=job.run.as_posix(),
            TEST_TIFF=str(job.out / "mid.tif"),
        ),
        cwd=work,
        capture_output=True,
        text=True,
        timeout=30,
    )
    expect(result.returncode == 1 and result.stdout.strip(), result.stderr)
    audit = json.loads(result.stdout)
    expect(set(audit["invalid"]) == {"mid.tif"}, "locked file was not isolated")
    expect({f["id"] for f in audit["files"]} == {"shade", "sun"}, "lost valid siblings")
    job.valid()
    expect(snapshot(work) == original, "file lock or retry changed the batch")

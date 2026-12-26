"""Read the Lightroom Classic foreground window. Never activate, type, or request permissions."""

import argparse
import ctypes as C
import json
import subprocess
import sys
from pathlib import PureWindowsPath


def guard(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def bind(lib, name, result, *args):
    f = getattr(lib, name)
    f.restype, f.argtypes = result, list(args)
    return f


def mac():
    js = """ObjC.import('AppKit')
    const app = $.NSWorkspace.sharedWorkspace.frontmostApplication
    JSON.stringify([ObjC.unwrap(app.bundleIdentifier),app.processIdentifier])"""

    def current():
        return json.loads(
            subprocess.check_output(
                ["/usr/bin/osascript", "-l", "JavaScript", "-e", js], text=True, timeout=5
            )
        )

    bundle, pid = current()
    guard(
        bundle == "com.adobe.LightroomClassicCC7",
        "Lightroom Classic is not frontmost or bundle differs",
    )
    ax = C.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
    cf = C.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    ptr = C.c_void_p
    guard(
        bind(ax, "AXIsProcessTrusted", C.c_bool)(), "Accessibility unavailable, use app inspection"
    )
    release = bind(cf, "CFRelease", None, ptr)
    create = bind(cf, "CFStringCreateWithCString", ptr, ptr, C.c_char_p, C.c_uint32)
    get = bind(ax, "AXUIElementCopyAttributeValue", C.c_int, ptr, ptr, C.POINTER(ptr))
    owned = []

    def track(value):
        guard(value, "Unavailable Accessibility object")
        owned.append(value)
        return value

    def attr(obj, key):
        k = track(create(None, key, 0x08000100))
        v = ptr()
        guard(get(obj, k, C.byref(v)) == 0, "Unavailable Accessibility attribute")
        return track(v.value)

    try:
        app = track(bind(ax, "AXUIElementCreateApplication", ptr, C.c_int)(pid))
        window = attr(app, b"AXFocusedWindow")
        title = attr(window, b"AXTitle")
        guard(
            bind(cf, "CFGetTypeID", C.c_ulong, ptr)(title)
            == bind(cf, "CFStringGetTypeID", C.c_ulong)(),
            "Title is not text",
        )
        buf = C.create_string_buffer(8192)
        guard(
            bind(cf, "CFStringGetCString", C.c_bool, ptr, C.c_char_p, C.c_long, C.c_uint32)(
                title, buf, len(buf), 0x08000100
            ),
            "Could not read title",
        )
        guard(current() == [bundle, pid], "Foreground changed")
        return pid, buf.value.decode("utf-8")
    finally:
        for value in reversed(owned):
            release(value)


def windows():
    from ctypes import wintypes as W

    user = C.WinDLL("user32", use_last_error=True)
    kernel = C.WinDLL("kernel32", use_last_error=True)
    active = bind(user, "GetForegroundWindow", W.HWND)
    hwnd = active()
    guard(hwnd, "No foreground window")
    pid = W.DWORD()
    guard(
        bind(user, "GetWindowThreadProcessId", W.DWORD, W.HWND, C.POINTER(W.DWORD))(
            hwnd, C.byref(pid)
        ),
        "Missing process",
    )
    handle = bind(kernel, "OpenProcess", W.HANDLE, W.DWORD, W.BOOL, W.DWORD)(
        0x1000, False, pid.value
    )
    guard(handle, "Cannot query foreground process")
    try:
        image = C.create_unicode_buffer(32768)
        n = W.DWORD(len(image))
        guard(
            bind(
                kernel,
                "QueryFullProcessImageNameW",
                W.BOOL,
                W.HANDLE,
                W.DWORD,
                W.LPWSTR,
                C.POINTER(W.DWORD),
            )(handle, 0, image, C.byref(n)),
            "Cannot read image name",
        )
        guard(
            PureWindowsPath(image.value).name.casefold() == "lightroom.exe",
            "Expected Lightroom.exe in the foreground",
        )
        title = C.create_unicode_buffer(4096)
        length = bind(user, "GetWindowTextW", C.c_int, W.HWND, W.LPWSTR, C.c_int)(
            hwnd, title, len(title)
        )
        guard(
            0 < length < len(title) - 1 and active() == hwnd, "Title unavailable or focus changed"
        )
        return pid.value, title.value
    finally:
        bind(kernel, "CloseHandle", W.BOOL, W.HANDLE)(handle)


def probe(expected=None):
    guard(sys.platform in ("win32", "darwin"), "Use macOS or Windows")
    pid, title = (windows if sys.platform == "win32" else mac)()
    guard(title.strip(), "No title")
    guard(expected is None or expected == title, "Window title changed")
    return {"pid": pid, "title": title}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--expect", help="exact full window title observed previously")
    try:
        print(json.dumps(probe(p.parse_args().expect)))
    except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as e:
        sys.exit("Stopped: " + str(e))

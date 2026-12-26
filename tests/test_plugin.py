"""Run the actual Lua menu commands in isolated Lua 5.1 interpreters."""

import unittest
from pathlib import Path

from lupa.lua51 import LuaRuntime

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parent / "lightroom-classic/assets/VerifiedExport.lrplugin"
FIXTURE = (HERE / "sdk_fixture.lua").read_text(encoding="utf-8")


class PluginTest(unittest.TestCase):
    def test_menu_entries(self):
        info = LuaRuntime().execute((PLUGIN / "Info.lua").read_text(encoding="utf-8"))
        files = {item.file for item in info.LrLibraryMenuItems.values()}
        self.assertEqual(files, {"Inspect.lua", "Export.lua"})

    def test_menu_commands(self):
        cases = (
            "ok inspect none virtual catalog wronglook wrongtable unreported "
            "cancel missing extra exists drift switch partial"
        )
        for windows in [False, True]:
            for case in cases.split():
                with self.subTest(windows=windows, case=case):
                    lua = LuaRuntime()
                    state = lua.globals()
                    state.windows, state.test = windows, case
                    lua.execute(FIXTURE)
                    command = "Inspect.lua" if case == "inspect" else "Export.lua"
                    lua.execute((PLUGIN / command).read_text(encoding="utf-8"))
                    if case == "inspect":
                        self.assertIn("Look UUID   ABC", state.last)
                        self.assertFalse(state.created)
                    elif case in ("ok", "unreported"):
                        self.assertTrue(state.exported)
                        self.assertTrue(state.last.startswith("Exports found"), state.last)
                    elif case == "partial":
                        self.assertTrue(state.exported)
                        self.assertIn("Missing export", state.last)
                    elif case == "cancel":
                        self.assertFalse(state.created)
                        self.assertIsNone(state.last)
                    else:
                        self.assertFalse(state.created)
                        self.assertTrue(state.last.startswith("Export stopped"), state.last)

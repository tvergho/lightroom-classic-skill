# Desktop control

Prefer Lightroom's native panels, menus and the selected-photo SDK diagnostic where appropriate. Keep the active app, window, catalog, module and selection in view. The app can render dialogs in a separate window. Classic and cloud Lightroom can both be installed. Do not rely on a generic title substring.

## Guard the foreground

Run `python -B scripts/foreground.py` from the skill directory in a background shell. It returns only the PID and title when the expected desktop process is frontmost. Compare those with the intended catalog and module using a current screenshot or accessible controls. For repeated actions in the same window pass `--expect "exact previous title"` and check the PID also stayed the same. Refresh after any legitimate module or window change. Never send a global shortcut if the focus is uncertain. The helper checks an instant in time and cannot guarantee focus afterward.

- **macOS.** The probe uses NSWorkspace and an existing Accessibility grant to read the focused window of Lightroom Classic. The known bundle is com.adobe.LightroomClassicCC7. An unknown bundle, unavailable attribute or missing authorization stops the probe. Use a visible app inspection instead when available. System Events and Accessibility can reveal menu items and panel controls. Scope any automation to the verified process and window. A successful AXFocused setter or a visible value does not prove text entry focus. Re-read the focused element and its role before typing. Avoid guessed clicks when only a surrounding scroll area is exposed.
- **Windows.** The probe uses the foreground window handle, process image Lightroom.exe and title via Win32. Run the local desktop session at normal user privilege. Match the actual Classic UI and catalog independently. Use Windows UI Automation or the available desktop tool to inspect the foreground application. Prefer the named menu, Invoke or SelectionItem pattern over coordinates. Adobe custom controls can lack these patterns. If the desktop is locked, a session disconnects, the app is elevated or a security dialog appears, stop rather than sending keystrokes. Reinspect after changing monitors or display scaling.

With approval for desktop use, a read-only Windows PowerShell check can inspect the **focused control** immediately after the guard. Set `$expectedLightroomPid` to the process ID returned by the guard. This works only where the application exposes a UI Automation element.

```powershell
Add-Type -AssemblyName UIAutomationClient
$focused = [System.Windows.Automation.AutomationElement]::FocusedElement
if ($null -eq $focused -or $focused.Current.ProcessId -ne $expectedLightroomPid) {
    throw "Unexpected keyboard focus"
}
$focused.Current | Select-Object Name, AutomationId, ControlType, HasKeyboardFocus, IsEnabled
```

## Operate narrowly

Immediately before entering a value, refresh the view and check the same window, target and keyboard focus again. A modal can take focus while the app PID stays the same. Leave an unexpected dialog alone. If other photos are selected with Auto Sync on, isolate the requested target only when authorized and confirm the selection again before editing.

- **Inspect.** Library Grid shows the selected count. Check the active photo's folder, filename, virtual copy name and current Develop settings. A source path alone cannot identify a virtual copy. A matching file stem can occur in multiple folders. If installed, **Inspect selected photo** reports catalog and photo leaf names, virtual status, base, process, WB, exposure and look identifiers without changing settings.
- **Edit.** For an experiment use an isolated virtual copy or the [staging route](batch.md). For requested edits to existing photos capture initial values and identify the intended undo step. Ensure only intended photos are selected. Check Auto Sync explicitly before any multi-photo action. Confirm no text field, search box, mask or crop tool intercepted the shortcut. Use Library Grid and Develop menus if G or D is unsafe. In localized UI locate the corresponding visible labels.
- **Apply a look.** Distinguish the base camera profile, a creative look with an amount, and a preset that changes several controls. Expand Profile → Browse, verify the visible group and tile, apply to the intended copy, exit hover preview, and re-read settings. If a field cannot be verified, avoid typing into it. A staged XMP can be safer for repeatable values on new copies.
- **Export.** Use the visible Export dialog or the [scoped batch command](batch.md). Stop on unexpected import choices, replacement prompts, backup prompts or catalog upgrades. Recheck counts after any interruption. Keep foreground ownership exclusive for UI automation. Never infer that an unresponsive app needs a second click.
- **Finish.** Check for accidental changes to other photos, selections and sync state. Restore temporary preferences and the prior catalog only within scope. Do not discard work or dismiss a backup prompt to force restoration.

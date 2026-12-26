---
name: lightroom-classic
description: Operate Adobe Lightroom Classic on macOS or Windows through computer use, Camera Raw XMP sidecars and an optional Lua SDK plug-in. Use for catalog inspection, controlled Develop edits, RAW variants, batch rendering, diagnosing missed profiles, or verifying Lightroom exports. Excludes cloud-only Lightroom and mobile workflows.
---

# Lightroom Classic

Choose the smallest route that delivers the requested result. Lightroom Classic must render native results. Offline preparation and existing-export checks work without opening Lightroom.

- **Inspect or edit in the app.** Read [desktop controls](references/desktop.md). Match the catalog, folder, filename and copy. Check selection count, Auto Sync and current focus immediately before an edit. Read back the changed controls.
- **Repeated adjustments, profile comparisons or reproducible renders.** Read [batch workflow](references/batch.md). Use the Python helper to prepare new RAW copies and settings, then use the optional plug-in or native export. Prefer a dedicated unsynced catalog for experiments.
- **Verify, compare or recover an interrupted export.** Read [evidence and recovery](references/verify.md). Run `scripts/lr.py verify RUN` once for a staged batch. It checks inputs too. A failed audit can still identify valid TIFFs and gaps. Separate embedded settings from a measured pixel change.

Resolve bundled paths relative to this file. Use Python 3.10+ for the helpers. Only TIFF verification and comparison require Pillow with LittleCMS. Run `python -B scripts/selftest.py` for an offline installation check. On Windows use `py -3` in place of `python` if appropriate.

Keep the work within the requested selection and purpose. The skill itself grants no permission to install plug-ins, change security or sync settings, overwrite originals, publish or upload photos. Honor existing authorization. Keep job files and metadata local unless asked to share. Never write catalog tables directly.

For a new machine, renderer, profile format or automation route, try a small representative control first. If a modal, selection mismatch or unexplained result appears, inspect current state before continuing. Do not blindly repeat import or export. Restore temporary UI choices you changed once safe. Report what actually ran, any remaining changes and what is still unverified. A staged job is not a completed render.

![Lightroom Classic. Illustration of a single lake scene at −1, 0 and +1 EV.](docs/cover.svg)

[![Offline checks](https://github.com/tvergho/lightroom-classic-skill/actions/workflows/checks.yml/badge.svg)](https://github.com/tvergho/lightroom-classic-skill/actions/workflows/checks.yml)
[**Install**](#install) · [Download main](https://github.com/tvergho/lightroom-classic-skill/archive/refs/heads/main.zip) · [Batch guide](lightroom-classic/references/batch.md) · [Desktop controls](lightroom-classic/references/desktop.md) · [Verification](lightroom-classic/references/verify.md)

# Lightroom Classic for Codex, Claude Code and Antigravity

Give your agent one RAW file and ask for three exposures. The skill stages separate copies with XMP edits, guides the export through Adobe Lightroom Classic, then checks the TIFFs against the settings you requested.

> Use the Lightroom Classic skill to make −1, 0 and +1 EV versions of sample.RAF in my test catalog. Leave the original alone. Export sRGB TIFFs and flag any two that have identical pixels.

A profile can show the right name in Develop and still produce an unexpected render. The verifier checks both the embedded settings and the decoded pixels. It can flag a missing look, an exposure mismatch or two variants that came out identical.

## Install

### Project setup

[Download and extract the repository ZIP](https://github.com/tvergho/lightroom-classic-skill/archive/refs/heads/main.zip) or use a checkout of `main`. Copy the entire [`lightroom-classic` folder](lightroom-classic) into the project you open with your agent. Create the parent directories as needed. Codex and Antigravity can share one copy.

| Client | Installed file from the project root | Invoke in chat |
| --- | --- | --- |
| [Claude Code](https://code.claude.com/docs/en/skills) | `.claude/skills/lightroom-classic/SKILL.md` | `/lightroom-classic` |
| [Antigravity CLI](https://antigravity.google/docs/skills/) | `.agents/skills/lightroom-classic/SKILL.md` | `/lightroom-classic` |
| [Codex](https://developers.openai.com/codex/skills/) | `.agents/skills/lightroom-classic/SKILL.md` | `$lightroom-classic` |

Start a fresh session at the project root. In an existing Antigravity CLI session you can run `/skills reload`. Try this prompt to check which copy your agent found.

> Use the Lightroom Classic skill. Show me which SKILL.md you loaded, then run its offline self-test. Tell me whether the TIFF checks ran. Do not open Lightroom.

If the skill doesn't appear, ask your agent to read the exact path in the table. Check that `scripts/`, `assets/`, `references/` and `agents/` sit beside `SKILL.md`.

### Other ways to install

**Codex installer.** Ask Codex to install directly from this repository.

```text
Use $skill-installer to install https://github.com/tvergho/lightroom-classic-skill/tree/main/lightroom-classic
```

**Tagged release.** The [latest release ZIP](https://github.com/tvergho/lightroom-classic-skill/releases/latest/download/lightroom-classic.zip) contains the `lightroom-classic` folder ready to extract into a skills directory. Releases can lag behind the commands documented here. Use `main` for the current workflow.

To make the skill available in all Codex projects, extract the release ZIP into your user skills directory.

| Platform | Expected file after extraction |
| --- | --- |
| macOS | `~/.agents/skills/lightroom-classic/SKILL.md` |
| Windows | `%USERPROFILE%\.agents\skills\lightroom-classic\SKILL.md` |

### Try it without Lightroom

Use Python 3.10+ in the same environment your agent uses. TIFF checks require Pillow with LittleCMS support. From the installed `lightroom-classic` folder, run the following commands. On Windows, replace `python` with `py -3` if needed.

```sh
python -m pip install Pillow
python -B scripts/selftest.py
```

The self-test uses synthetic files in a temporary directory. Look for `TIFF checks passed`. If it says `TIFF tests skipped`, check Pillow and LittleCMS in that Python environment.

**For live exports**, the agent needs permission and tools to control Lightroom Classic on your desktop. You can also handle import and export yourself. The [optional Lua plug-in](lightroom-classic/references/batch.md#import-and-render) is installed separately through Lightroom's Plug-in Manager.

## From one RAW to three TIFFs

1. **Stage.** Save [bracket.json](examples/bracket.json) beside your own `sample.RAF`, outside this repo. Edit the filename for your camera. Create a separate, unsynced test catalog in Classic. From the skill folder, run the following with your paths.

   ```sh
   python scripts/lr.py stage /work/bracket.json /work/trial --catalog /work/Test.lrcat
   ```

   Review the count and copy size. Run the same command with `--write` to create the batch. Every variant gets its own RAW and XMP file. The example starts with Adobe Standard and As Shot white balance. It ignores any existing catalog edits.

   With known export dimensions, pass `--render-size WIDTH HEIGHT` in pixels on both calls to include the RGB8 payload in the disk estimate. Allow extra space for metadata and previews.

2. **Render.** Use **Add** in Classic to import only `trial/inputs`. Confirm that the three exposures are visible. Select the batch and use the [native export settings or optional plug-in](lightroom-classic/references/batch.md#import-and-render) to create `trial/renders`. Keep the original stems and export RGB 8-bit sRGB TIFFs with metadata.

3. **Verify.** Check the whole batch, then compare two aligned, single-frame TIFFs.

   ```sh
   python scripts/lr.py verify /work/trial
   python scripts/lr.py compare /work/trial/renders/base.tif /work/trial/renders/plus1.tif
   ```

   Require a successful exit, `verified_metadata: 3` and an empty `identical_pixels_different_settings` list in the JSON report. A difference proves that the pixels changed. To judge whether a look matches a particular camera, you still need a reference image.

For repeated jobs in a batch, review the [pixel warnings](lightroom-classic/references/verify.md#pixel-warnings) even after a successful exit. They flag changed pixels for matching staged inputs and identify incompatible output sizes or ICC profiles. They cannot confirm the complete edit history or identify what caused a change.

An interrupted export can return a nonzero exit with a partial audit on stdout. Check `missing`, `invalid` and `unexpected`. When only files are missing, [recover into a separate folder](lightroom-classic/references/verify.md#recovery) and use `verify RUN --supplement FOLDER` to check the union without copying or replacing any TIFFs.

## What runs where

| Component | Role |
| --- | --- |
| [Agent skill](lightroom-classic/SKILL.md) | Guides inspection, editing and batch comparisons in Codex, Claude Code and Antigravity. |
| [Python helpers](lightroom-classic/scripts) | Stage copies, check hashes, read the foreground window and compare exports locally. |
| [Verified Export](lightroom-classic/assets/VerifiedExport.lrplugin) | Adds two manual Library commands to inspect a photo or export a staged selection. Checks the catalog, selection and core settings before export. |
| Adobe Lightroom Classic | Imports photos and renders the final images on the desktop. Cloud Lightroom and mobile are outside the scope of this skill. |

**Test coverage.** In separate live tests with Lightroom Classic 16.1 on macOS, Codex, Claude Code and Antigravity each exported and verified three TIFFs from one test RAW using the bundled plug-in. The original verifier was also checked against 162 existing Lightroom Classic TIFFs.

**Windows CI** tests project installation, file locking, parts of the foreground guard and simulated Lightroom exports on a Windows runner. Live Windows testing remains open. Start with the [two-copy smoke test](lightroom-classic/references/batch.md#first-live-run-on-a-new-computer).

**Privacy.** The bundled scripts and plug-in run locally. The export includes metadata, and the selection plan contains the catalog path. Keep these files out of public issues and repositories. For a bug report, share the OS, Lightroom version, failing step and a redacted error.

<details>
<summary>Run the repository tests</summary>

From the repository root in a Python virtual environment, run

```sh
python -m pip install -r tests/requirements.txt
python -B lightroom-classic/scripts/selftest.py
python -B -m unittest discover -s tests -v
python -B tests/evaluate.py --split dev
```

The suite runs the sample job, exercises both Lua menu commands with macOS and Windows paths and checks failures including focus changes, partial exports and catalog mismatches. No Adobe account or source photos are needed.

The optional [evaluation runner](tests/evaluate.py) creates throwaway jobs and checks actual files, metadata and pixels. Pass `--skill /path/to/lightroom-classic` to compare another version with the same driver. Use `--split held` for separate scenario families or `--split all` for both. The JSON records each contract, timing and failure. A missed contract exits 1. Use `--batch` separately to time preparation and verification of 32 synthetic copies. The timings exclude the simulated renderer.

To reproduce the [installed package checks](tests/installed.py), run `python -B tests/installed.py` in a Git checkout with the test dependencies above. This archives the skill from `HEAD` and tests temporary copies in both project layouts. The bundled Lua commands run against a simulated SDK that writes synthetic TIFFs. The suite checks cancellation, overwrite refusal, a missing export, recovery and pixel comparisons, then runs both evaluation splits.

Windows also requires PowerShell 7 (`pwsh`). It holds one TIFF open exclusively during verification. A separate test uses a real hidden Win32 window and substitutes its handle for foreground selection. The positive path also substitutes the executable name. These checks leave your desktop focus alone. Agent discovery, Adobe rendering and interaction with the actual Windows Lightroom UI are outside CI.

</details>

---

Independent project. Adobe and Lightroom are trademarks of Adobe. The cover is an illustration.

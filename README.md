![Lightroom Classic for Codex. Illustration of a single lake scene at −1, 0 and +1 EV.](docs/cover.svg)

[![Offline checks](https://github.com/tvergho/lightroom-classic-skill/actions/workflows/checks.yml/badge.svg)](https://github.com/tvergho/lightroom-classic-skill/actions/workflows/checks.yml)
[**Download the skill**](https://github.com/tvergho/lightroom-classic-skill/releases/latest/download/lightroom-classic.zip) · [Batch guide](lightroom-classic/references/batch.md) · [Desktop controls](lightroom-classic/references/desktop.md) · [Verification](lightroom-classic/references/verify.md)

# Lightroom Classic for Codex

Give Codex one RAW file and ask for three exposures. The skill stages separate copies with XMP edits, guides the export through Adobe Lightroom Classic, then checks the TIFFs against the settings you requested.

> Use $lightroom-classic to make −1, 0 and +1 EV versions of sample.RAF in my test catalog. Leave the original alone. Export sRGB TIFFs and flag any two that have identical pixels.

A profile can show the right name in Develop and still produce an unexpected render. The verifier checks both the embedded settings and the decoded pixels. It can flag a missing look, an exposure mismatch or two variants that came out identical.

## Install

**With Codex** — ask it to install the skill from this repository.

```text
Use $skill-installer to install https://github.com/tvergho/lightroom-classic-skill/tree/main/lightroom-classic
```

**By hand** — unpack [lightroom-classic.zip](https://github.com/tvergho/lightroom-classic-skill/releases/latest/download/lightroom-classic.zip) into your [Codex skills directory](https://developers.openai.com/codex/skills/). The archive already includes the `lightroom-classic` folder.

| Platform | Expected file after extraction |
| --- | --- |
| macOS | `~/.agents/skills/lightroom-classic/SKILL.md` |
| Windows | `%USERPROFILE%\.agents\skills\lightroom-classic\SKILL.md` |

If the skill doesn't appear, restart Codex. Use Python 3.10+ for the command-line helpers. Install Pillow with LittleCMS support for TIFF checks. The optional Lua plug-in is a separate install.

### Try it without Lightroom

From the installed `lightroom-classic` folder, run the offline self-test. On Windows, replace `python` with `py -3` if needed.

```sh
python -m pip install Pillow
python -B scripts/selftest.py
```

The test uses synthetic data in a temporary directory. It checks that a dry run writes nothing, staged copies stay isolated, an altered file is detected and the TIFF comparison gives the expected result.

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
| [Codex skill](lightroom-classic/SKILL.md) | Chooses a workflow for inspection, editing or batch comparisons. Desktop interaction requires a computer-use tool with access to the app. |
| [Python helpers](lightroom-classic/scripts) | Stage copies, check hashes, read the foreground window and compare exports locally. |
| [Verified Export](lightroom-classic/assets/VerifiedExport.lrplugin) | Adds two manual Library commands to inspect a photo or export a staged selection. Checks the catalog, selection and core settings before export. |
| Adobe Lightroom Classic | Imports photos and renders the final images on the desktop. Cloud Lightroom and mobile are outside the scope of this skill. |

**Test coverage.** The original verifier was checked against 162 existing Lightroom Classic TIFFs. The public suite uses synthetic files, a simulated Lua SDK and mocked macOS and Win32 calls. New checks still need native verification. Start with the [two-copy smoke test](lightroom-classic/references/batch.md#first-live-run-on-a-new-computer).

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

</details>

---

Independent project. Adobe and Lightroom are trademarks of Adobe. The cover is an illustration.

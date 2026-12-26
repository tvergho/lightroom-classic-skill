# Portable RAW workflow

Use a private local folder outside watched folders and sync roots. Choose an existing test catalog or create a dedicated one within the authorized task. Record its exact path, the prior catalog and module, import options and version. A new catalog can still inherit app-wide preferences. Check sync status, auto-write and export destinations.

## Prepare

Start with one ordinary, well-exposed RAW supported by the installed version. Use the same source twice to test the effect. Example `jobs.json` beside `sample.RAF` follows.

```json
[
  {"id":"base","raw":"sample.RAF"},
  {"id":"brighter","raw":"sample.RAF","exposure":0.5,"sliders":{"Highlights2012":-15}}
]
```

- Resolve input names relative to the JSON, including Windows paths written with forward slashes. Use unique portable IDs with letters, digits, underscores or hyphens. Each job gets its own physical copy. If you know the output dimensions, add `--render-size 6000 4000` (replace with width and height in pixels) to **both** stage commands. This adds 3 bytes per pixel per job to the free-space check. Reserve extra room for metadata, previews and working files. Without dimensions only the inputs count. The option estimates space and never resizes an image.
- Omitted `xmp` starts from [Adobe Standard](../assets/AdobeStandard.xmp), As Shot and zero exposure, based on Camera Raw 19.1 and process 15.4. It ignores edits beside the source and in its catalog. Check the installed renderer supports that process and base for this camera. Use a settings sample from the target version when necessary.
- For a look or existing edit give `"xmp":"my-settings.xmp"`. Use a trusted self-contained develop sidecar from a matching source. Check the result is appropriate for the same sensor, crop and optical corrections. Avoid transplanting masks, history, location data, camera-specific corrections or document identifiers between photos. Never use the helper to transfer licensed vendor files into another product. Install a purchased preset/profile through Lightroom only when authorized and use the native UI if it requires installed assets.
- Do not supply a standalone preset/profile as a photo sidecar. The helper reads checked scalar settings as attributes. For element-form or conflicting values, use native controls or a fresh full settings sample. A look can require a UUID, amount, parameters and an embedded table. For split XMP/ACR files, masks, DNG, JPEG, TIFF, PSD and virtual copies use native workflows on isolated copies to preserve dependencies. See [Adobe's sidecar guidance](https://helpx.adobe.com/lightroom-classic/desktop/organize-photos-in-lightroom-classic/metadata-basics-actions.html).
- `exposure` is absolute EV in hundredths from −5 to +5. Optional `sliders` values are absolute integers from −100 to +100 for Contrast2012, Highlights2012, Shadows2012, Whites2012, Blacks2012, Vibrance, Saturation, Texture, Clarity2012 and Dehaze. Optional `camera` and `iso` add exact EXIF checks. Change only requested values. For a controlled comparison keep non-test settings fixed.

Run from the skill directory with paths replaced by actual local paths. Use a fresh run name. Catalog and run paths refer to this host, so regenerate the run when changing machines.

```sh
python -B scripts/lr.py stage "/work/jobs.json" "/work/trial" --catalog "/work/Test/Test.lrcat"
python -B scripts/lr.py stage "/work/jobs.json" "/work/trial" --catalog "/work/Test/Test.lrcat" --write
python -B scripts/lr.py check "/work/trial"
```

Windows PowerShell example, after reviewing a dry run without `--write` follows.

```powershell
py -3 -B scripts/lr.py stage "D:/work/jobs.json" "D:/work/trial" --catalog "D:/work/Test/Test.lrcat" --write
py -3 -B scripts/lr.py check "D:/work/trial"
```

`manifest.json` pins the staged hashes. `selection.tsv` binds the plug-in to the catalog, expected names and settings. Neither file authenticates untrusted jobs. Use only a run just staged or independently verified. Keep run inputs unchanged. A partially written run must be examined before starting a fresh one.

## Import and render

1. In the intended catalog import **only** the run's `inputs` folder with **Add**, no extra develop or metadata preset, no moves or renames. Check the preview thumbnails and count. If duplicate detection hides variants, record its setting, temporarily turn it off for the isolated import and restore it afterward. Confirm one file per ID and that the expected sidecar settings took effect. If they did not, stop before reading metadata over existing edits.
2. Select only the new batch in Library Grid, with no hidden selection. Run `check` again. Confirm the destination is new and disk space sufficient. The following two export routes are alternatives.
3. **Optional SDK route.** When installation is authorized, use File → Plug-in Manager → Add and pick the entire [VerifiedExport.lrplugin](../assets/VerifiedExport.lrplugin) directory in a stable local location. It targets the [Lightroom Classic Lua SDK](https://developer.adobe.com/lightroom-classic) 13+. Confirm loaded status. From Library → Plug-in Extras, use **Inspect selected photo** on one photo. Then select the batch and run **Export staged TIFF batch**. Review catalog, count and directory before confirming. This command checks the staged paths, core settings and look twice and runs a native export. It does not import, apply edits, watch folders or install profiles. The Python verifier separately checks more sliders, hashes and output metadata. If a command is missing, verify bundle name, loading errors and menu registration before considering another install.
4. **Native route.** Use File → Export to a fresh `renders` subfolder directly inside the run. Use original stems and lowercase .tif, RGB 8-bit TIFF, sRGB, no watermark, no output sharpening, no postprocessing or reimport. Keep all metadata for private verification, excluding location and face tags when possible. Use full size unless the task specifies a fixed comparison size. For repeats recheck the actual dialog first. Export with Previous can reuse a stale destination.
5. Follow [verification](verify.md). Export completion, visible previews and plug-in success each give partial evidence. TIFFs with full metadata are private working files. Produce any requested delivery files separately with appropriate metadata choices.

## First live run on a new computer

Run the offline self-test. Check the foreground guard in a different app and in Lightroom, then try the two-row sample on a disposable catalog. Inspect both values, cancel the plug-in once and confirm no output directory was created. Export once, verify the exact two TIFFs and compare their pixels. Confirm a second invocation refuses an existing destination. Test one real profile and a repeat control before scaling. Record OS, Lightroom build, installed profiles, any UI localization and observed failures. Desktop interaction and SDK behavior still need live confirmation on Windows.

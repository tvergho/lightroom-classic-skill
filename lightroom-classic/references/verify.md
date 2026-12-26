# Evidence and recovery

For a staged run from [batch.md](batch.md), run from the skill directory:

```sh
python -B scripts/lr.py verify "/work/trial"
python -B scripts/lr.py compare "/work/trial/renders/base.tif" "/work/trial/renders/brighter.tif"
```

On Windows use `py -3` and native paths. Capture stdout and exit status separately. `verify` includes `check`. Use the latter alone before export or if Pillow with LittleCMS is unavailable. Without the imaging dependencies report only what was staged or checked.

- **check** requires the exact staged input set, unchanged SHA-256 hashes and matching selection plan. It cannot observe Lightroom's live selection, the catalog contents or the original photo after staging.
- **verify** adds exact output names, TIFF decoding, RGB8, sRGB profile description, orientation, Lightroom Classic software tag, source filename and optional camera and ISO. It compares process version, WB mode, exposure, camera profile, look UUID, amount and RGB table ID where reported, plus selected numeric XMP properties present on input. See `NUMERIC` in [lr.py](../scripts/lr.py). It returns dimensions, file hashes and decoded pixel hashes. Check requested dimensions and any additional settings separately. It does not certify the artist's intent, exact crops, masks, every develop control or color accuracy.
- **compare** requires two aligned, same-size, upright, single-frame RGB8 TIFFs with identical ICC bytes. It refuses a multi-page file on either side. It measures channel-code RMS and maximum absolute difference without registering images, matching exposures or computing perceptual color error.

## Pixel warnings

Check these even after a successful exit. Only individually verified files participate, including in a partial audit or a combined run with a supplement.

- `same_settings_different_pixels` lists pairs of job IDs with different decoded RGB hashes. “Same settings” here means the staged RAW bytes and full staged XMP match apart from the job-specific source filename. This cannot establish that Lightroom applied identical edits or explain a difference.
- `incomparable_repeats` flags different dimensions or ICC bytes. Each compatible group uses its first verified member as reference. A new group's first member is listed against the initial reference. Check export options before comparing across groups.
- `identical_pixels_different_settings` flags identical RGB codes despite differences in checked settings. For an altered look inspect an affected region, the base profile, amount, table and clipping. A matching look UUID alone cannot establish a visible change.

An empty warning list alone does not establish repeatability. Even a harmless staged XMP difference can split a group. For repeats across separate runs, check matching inputs and use `compare` directly. Export timestamps can change file hashes without changing pixels. Measure repeat variation before attributing a small change to an edit.

For comparisons across cameras use matched targets and independent test captures. Record renderer, process, white balance, exposure, lens corrections, resizing, sharpening and color space. Check geometry before patch comparisons. Separate one-scene ISO sweeps from independent scenes. For measured color use registered, unclipped patch interiors and a common color-managed Lab conversion before ΔE00. State which reference is a native JPEG and which is a software approximation.

## Recovery

A nonzero exit means the batch is unverified. If JSON is present, `files` holds the individually verified records and decoded RGB hashes. Read `missing`, `invalid` (filename to reason) and `unexpected` before retrying. If the input check or dependencies failed, address that first. An ICC description is a label check, never proof of color accuracy.

1. Confirm the first export has stopped. Preserve the run, resolve the interruption and recheck the catalog, selection and settings. Never replace an existing file.
2. When **only files are missing**, select just those staged originals by folder and stem. Use the native Export dialog with the same settings into a fresh separate folder. The plug-in requires the entire original selection and an unused destination.
3. Run `python -B scripts/lr.py verify "/work/trial" --supplement "/work/retry"`. The verifier reads both folders in place. The second folder must contain exactly the missing names. Require a successful exit and check pixel warnings before reporting completion.

For invalid files, a missing table, unexpected extras or uncertain identity, inspect the cause. If another export is warranted, keep the failed batch and use a fresh run. File count and progress bars cannot verify an export.

When requested to audit a catalog, prefer supported SDK reads. If the task genuinely requires database inspection, use a consistent offline copy in read-only mode, inspect that version's schema and compare current history IDs before and after. Never assume a fixed catalog row count, resolve by basename alone or manipulate a live database, lock, journal or backup.

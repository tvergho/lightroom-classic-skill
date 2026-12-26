# Evidence and recovery

For a staged run from [batch.md](batch.md), run from the skill directory:

```sh
python -B scripts/lr.py check "/work/trial"
python -B scripts/lr.py verify "/work/trial"
python -B scripts/lr.py compare "/work/trial/renders/base.tif" "/work/trial/renders/brighter.tif"
```

On Windows use the same script with `py -3` and native paths. The CLI writes JSON to stdout. Inspect the exit code before interpreting a result. For optional TIFF dependencies use a local Python environment with Pillow and LittleCMS. No Lightroom installation is needed for offline checks.

- **check** requires the exact staged input set, unchanged SHA-256 hashes and matching selection plan. It cannot observe Lightroom's live selection, the catalog contents or the original photo after staging.
- **verify** adds exact output names, TIFF decoding, RGB8, sRGB profile description, orientation, Lightroom Classic software tag, source filename and optional camera and ISO. It compares process version, WB mode, exposure, camera profile, look UUID, amount and RGB table ID where reported, plus selected numeric XMP properties present on input. See `NUMERIC` in [lr.py](../scripts/lr.py). It returns dimensions, file hashes and decoded pixel hashes. Check requested dimensions and any additional settings separately. It does not certify the artist's intent, exact crops, masks, every develop control or color accuracy.
- **compare** measures channel-code RMS and maximum absolute difference between aligned, same-size, upright 8-bit RGB TIFFs with identical ICC bytes. Use it for repeats or variants from one source. It does not register images, match exposures or compute perceptual color error.

For a fresh workflow export a baseline twice in separate runs. Compare decoded pixels first. Metadata timestamps alone can change file hashes. If repeats differ, measure that variation before attributing a small change to an edit. For an altered look check that a known affected region actually changes. An SDK report with the right name, UUID or amount alone has failed to predict rendered output in practice. Treat identical pixels across different treatments as a diagnostic warning. Inspect the base, amount, table, clipping and subject before deciding the cause.

For comparisons across cameras use matched targets and independent test captures. Record renderer, process, white balance, exposure, lens corrections, resizing, sharpening and color space. Check geometry before patch comparisons. Separate one-scene ISO sweeps from independent scenes. For measured color use registered, unclipped patch interiors and a common color-managed Lab conversion before ΔE00. State which reference is a native JPEG and which is a software approximation.

## Recovery

If metadata is stripped, the app reports the wrong photo or a table disappears, mark the result unverified. Inspect export settings and the staged sidecar. Keep partial outputs intact, resolve the cause, and use a fresh destination for a retry. Do not infer success from file count, elapsed time, catalog history labels or progress bars alone.

When requested to audit a catalog, prefer supported SDK reads. If the task genuinely requires database inspection, use a consistent offline copy in read-only mode, inspect that version's schema and compare current history IDs before and after. Never assume a fixed catalog row count, resolve by basename alone or manipulate a live database, lock, journal or backup.

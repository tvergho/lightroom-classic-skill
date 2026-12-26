"""Local, app-free installation check using synthetic bytes and a temporary test directory."""

import json
import tempfile
from argparse import Namespace
from pathlib import Path

import lr


def reject(action, message):
    try:
        action()
    except ValueError as exc:
        if message in str(exc):
            return
        raise
    raise RuntimeError("Missed guard: " + message)


def main():
    with tempfile.TemporaryDirectory(prefix="LR smoke É ") as folder:
        root = Path(folder)
        spec = root / "test.json"
        src = root / "dummy.RAF"
        cat = root / "Empty.lrcat"
        src.write_bytes(b"synthetic source, never import")
        cat.touch()
        rows = [
            {"id": "Base", "raw": src.name},
            {"id": "Trial", "raw": src.name, "exposure": 0.5, "sliders": {"Highlights2012": -15}},
        ]

        def save(jobs):
            spec.write_text(json.dumps(jobs), encoding="utf-8")

        run = root / "test"
        args = Namespace(spec=spec, run=run, catalog=cat, write=False)
        save([rows[0], dict(rows[1], id="base")])
        reject(lambda: lr.stage(args), "duplicate")
        save([dict(rows[0], id="con")])
        reject(lambda: lr.stage(args), "portable")
        save([dict(rows[0], sliders={"Exposure2012": 10})])
        reject(lambda: lr.stage(args), "unsupported")
        save(rows)
        lr.require(lr.stage(args)["photos"] == 2 and not run.exists(), "dry run wrote files")
        args.write = True
        lr.stage(args)
        reject(lambda: lr.stage(args), "new run")
        records = lr.preflight(run)
        trial = records[1][1]
        lr.require(
            trial["Exposure2012"] == 0.5 and trial["Highlights2012"] == "-15", "sidecar mismatch"
        )
        (run / "inputs" / "Trial.RAF").write_bytes(b"test change")
        reject(lambda: lr.preflight(run), "changed")
        lr.require(src.read_bytes() == b"synthetic source, never import", "source changed")
        try:
            from PIL import Image, ImageCms
        except ImportError:
            print("Staging passed. TIFF tests skipped, install Pillow for verification.")
            return
        icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        a, b = root / "base.tif", root / "trial.tif"
        for path, value in [(a, 5), (b, 7)]:
            Image.new("RGB", (9, 8), (value,) * 3).save(path, icc_profile=icc)
        lr.require(
            lr.compare(a, a)["identical"] and lr.compare(a, b)["rms_code"] == 2, "unexpected pixels"
        )
        reject(lambda: lr.inspect_tiff(a, records[0][0], records[0][1]), "renderer")
        print(
            "Staging, copy isolation, tamper detection and TIFF checks passed. Lightroom was not run."
        )


if __name__ == "__main__":
    main()

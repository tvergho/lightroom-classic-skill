"""Offline Lightroom Classic staging, export checks and pixel comparison. Python 3.10+."""

import argparse
import hashlib
import io
import json
import math
import os
import re
import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

CRS = "{http://ns.adobe.com/camera-raw-settings/1.0/}"
RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
for prefix, ns in (("crs", CRS), ("rdf", RDF), ("x", "{adobe:ns:meta/}")):
    ET.register_namespace(prefix, ns[1:-1])
EXT = {".arw", ".raf", ".nef", ".nrw", ".cr2", ".cr3", ".rw2", ".orf", ".pef", ".srw"}
DEFAULT = Path(__file__).resolve().parents[1] / "assets" / "AdobeStandard.xmp"
CONTROLS = ("ProcessVersion", "CameraProfile", "WhiteBalance", "Exposure2012")
NUMERIC = (
    "Temperature",
    "Tint",
    "Contrast2012",
    "Highlights2012",
    "Shadows2012",
    "Whites2012",
    "Blacks2012",
    "Vibrance",
    "Saturation",
    "LensProfileEnable",
    "Texture",
    "Clarity2012",
    "Dehaze",
    "GrainAmount",
    "Sharpness",
)


SLIDERS = {
    "Contrast2012",
    "Highlights2012",
    "Shadows2012",
    "Whites2012",
    "Blacks2012",
    "Vibrance",
    "Saturation",
    "Texture",
    "Clarity2012",
    "Dehaze",
}


def require(value, why):
    if not value:
        raise ValueError(why)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def ident(name):
    require(
        isinstance(name, str)
        and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", name)
        and not re.fullmatch(r"(?i)con|aux|prn|nul|com[0-9]|lpt[0-9]", name),
        "use a portable, non-reserved job id",
    )
    return name


def attributes_only(node, keys):
    # A child may supply a second, conflicting value or be ignored by .get().
    for child in node:
        if child.tag.startswith(CRS):
            key = child.tag[len(CRS) :]
            require(key not in keys, "unsupported element-form XMP property: " + key)


def settings(xml):
    require(b"<!DOCTYPE" not in xml.upper(), "DTD not accepted")
    root = ET.fromstring(xml)
    nodes = [
        d
        for d in root.findall(".//" + RDF + "RDF/" + RDF + "Description")
        if d.get(CRS + "ProcessVersion")
    ]
    require(len(nodes) == 1, "expected one top-level Camera Raw settings description")
    d = nodes[0]
    attributes_only(d, CONTROLS + NUMERIC + ("RawFileName", "AlreadyApplied", "PresetType"))
    require(
        CRS + "PresetType" not in d.attrib and all(d.get(CRS + k) for k in CONTROLS),
        "need full develop settings, not a preset or a partial sidecar",
    )
    a = {k: d.get(CRS + k) for k in CONTROLS + NUMERIC if d.get(CRS + k) is not None}
    a["Exposure2012"] = float(a["Exposure2012"])
    require(math.isfinite(a["Exposure2012"]), "invalid exposure")
    for key in NUMERIC:
        if key in a:
            require(math.isfinite(float(a[key])), "invalid " + key)
    look = d.find(CRS + "Look")
    a.update(uuid="-", amount="-", table="-")
    if look is not None:
        child = look.find(RDF + "Description")
        require(child is not None and child.get(CRS + "UUID"), "unsupported look encoding")
        attributes_only(child, ("UUID", "Amount"))
        a["uuid"] = child.get(CRS + "UUID").upper()
        a["amount"] = float(child.get(CRS + "Amount", "1"))
        require(math.isfinite(a["amount"]), "invalid amount")
        params = child.find(CRS + "Parameters/" + RDF + "Description")
        if params is not None:
            attributes_only(params, ("RGBTable",))
            a["table"] = params.get(CRS + "RGBTable", "-").upper()
    return root, d, a


def sidecar(row, folder, filename):
    source = (folder / row["xmp"]).resolve(strict=True) if "xmp" in row else DEFAULT
    require(
        source.is_file()
        and source.suffix.lower() == ".xmp"
        and source.stat().st_size <= 32 * 1024**2,
        "expected a self-contained XMP up to 32 MiB",
    )
    require(
        not any(source.with_suffix(ext).exists() for ext in (".acr", ".ACR")),
        "companion ACR present, use the native Lightroom workflow",
    )
    root, d, a = settings(source.read_bytes())
    require(d.get(CRS + "AlreadyApplied", "False").lower() != "true", "already rendered")
    if a["table"] != "-":
        require(d.get(CRS + "Table_" + a["table"]), "missing embedded RGB table")
    changes = row.get("sliders", {})
    require(isinstance(changes, dict) and changes.keys() <= SLIDERS, "unsupported slider")
    for key, value in changes.items():
        require(
            type(value) is int and -100 <= value <= 100, key + " requires an integer in [-100,100]"
        )
        d.set(CRS + key, str(value))
    if "exposure" in row:
        require(type(row["exposure"]) in (float, int), "exposure must be a number")
        ev = float(row["exposure"])
        require(-5 <= ev <= 5 and round(ev, 2) == ev, "exposure needs hundredths in [-5,5]")
        d.set(CRS + "Exposure2012", f"{ev:.2f}")
    if CRS + "RawFileName" in d.attrib:
        d.set(CRS + "RawFileName", filename)
    return ET.tostring(root, encoding="utf-8")


def plan(spec, catalog, out, frame_bytes=0):
    rows = json.loads(spec.read_text(encoding="utf-8-sig"))
    require(isinstance(rows, list) and rows, "expected a nonempty JSON array")
    require(
        catalog.is_file() and catalog.suffix.lower() == ".lrcat", "specify an existing test catalog"
    )
    require(
        not os.path.lexists(out) and out.parent.is_dir(), "need a new run under an existing folder"
    )
    require(not any(ch in str(catalog) + str(out) for ch in "\r\n\t"), "invalid path")
    seen, jobs, size = set(), [], 0
    for row in rows:
        require(
            isinstance(row, dict)
            and {"id", "raw"} <= row.keys()
            and not row.keys() - {"id", "raw", "xmp", "exposure", "camera", "iso", "sliders"},
            "invalid job keys",
        )
        if "iso" in row:
            require(type(row["iso"]) is int and row["iso"] > 0, "ISO must be a positive integer")
        if "camera" in row:
            require(isinstance(row["camera"], str) and row["camera"].strip(), "invalid camera")
        name = ident(row["id"])
        require(name.lower() not in seen, "duplicate id ignoring case")
        seen.add(name.lower())
        src = (spec.parent / row["raw"]).resolve(strict=True)
        require(
            src.is_file() and src.suffix.lower() in EXT and src.stat().st_size,
            "need a proprietary RAW",
        )
        filename = name + src.suffix
        xmp = sidecar(row, spec.parent, filename)
        size += src.stat().st_size + len(xmp)
        jobs.append((row, src, filename, settings(xmp)[2]))
    require(
        shutil.disk_usage(out.parent).free > size + frame_bytes * len(jobs),
        "insufficient space for input copies" + (" and renders" if frame_bytes else ""),
    )
    return jobs, size


def selection(catalog, jobs):
    lines = ["LRCLASSIC1", str(catalog), str(len(jobs))]
    for name, a in jobs:
        fields = [name] + [str(a[k]) for k in CONTROLS + ("uuid", "amount", "table")]
        require(all(s and not any(c in s for c in "\r\n\t") for s in fields), "invalid batch field")
        lines.append("\t".join(fields))
    return ("\n".join(lines) + "\n").encode("utf-8")


def stage(args):
    spec = args.spec.resolve(strict=True)
    catalog = args.catalog.resolve(strict=True)
    out = args.run.absolute()
    dims = getattr(args, "render_size", None)
    require(
        dims is None
        or (
            isinstance(dims, (list, tuple))
            and len(dims) == 2
            and all(type(n) is int and n > 0 for n in dims)
        ),
        "render size needs positive integer WIDTH HEIGHT",
    )
    frame_bytes = 3 * math.prod(dims) if dims else 0
    jobs, size = plan(spec, catalog, out, frame_bytes)
    report = {"photos": len(jobs), "input_bytes": size}
    if dims:
        report["render_bytes"] = frame_bytes * len(jobs)
    control = selection(catalog, [(file, a) for _, _, file, a in jobs])
    if not args.write:
        return {"mode": "dry-run", **report, "output_space_excluded": not dims}
    out.mkdir(mode=0o700)
    folder = out / "inputs"
    folder.mkdir()
    records, known = [], {}
    for row, src, filename, a in jobs:
        dest = folder / filename
        xmp = dest.with_suffix(".xmp")
        if src not in known:
            known[src] = digest(src)
        with src.open("rb") as f, dest.open("xb") as g:
            shutil.copyfileobj(f, g, 1024 * 1024)
        require(digest(dest) == known[src], "RAW copy mismatch")
        data = sidecar(row, spec.parent, filename)
        require(settings(data)[2] == a, "sidecar changed during staging")
        with xmp.open("xb") as f:
            f.write(data)
        records.append(
            {
                "file": filename,
                "raw_hash": known[src],
                "xmp_hash": digest(xmp),
                "camera": row.get("camera"),
                "iso": row.get("iso"),
            }
        )
    with (out / "manifest.json").open("x", encoding="utf-8") as f:
        json.dump({"catalog": str(catalog), "jobs": records}, f, indent=2, allow_nan=False)
    with (out / "selection.tsv").open("xb") as f:
        f.write(control)
    return {"mode": "staged", **report}


def preflight(run):
    require(not run.is_symlink(), "linked run directory")
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    folder = run / "inputs"
    require(folder.is_dir() and not folder.is_symlink(), "invalid input directory")
    expected, records = set(), []
    for item in manifest["jobs"]:
        name = item["file"]
        raw = folder / name
        require(
            raw.suffix.lower() in EXT and name == ident(raw.stem) + raw.suffix,
            "invalid staged name",
        )
        xmp = raw.with_suffix(".xmp")
        require(name not in expected and xmp.name not in expected, "duplicate input")
        expected.update((name, xmp.name))
        for file, key in ((raw, "raw_hash"), (xmp, "xmp_hash")):
            require(
                file.is_file() and not file.is_symlink() and digest(file) == item[key],
                f"staged file changed: {file.name}",
            )
        root, d, a = settings(xmp.read_bytes())
        # Retain the entire sidecar, including crops and masks. Ignore only stage's filename.
        repeat_hash = item["xmp_hash"]
        if d.get(CRS + "RawFileName") == name:
            del d.attrib[CRS + "RawFileName"]
            repeat_hash = hashlib.sha256(ET.tostring(root, encoding="utf-8")).hexdigest()
        records.append(({**item, "repeat_hash": repeat_hash}, a))
    require(records and {p.name for p in folder.iterdir()} == expected, "unexpected inputs")
    require(
        selection(manifest["catalog"], [(i["file"], a) for i, a in records])
        == (run / "selection.tsv").read_bytes(),
        "selection differs from staging",
    )
    return records


def inspect_tiff(path, item, a):
    from PIL import Image, ImageCms

    def check(ok, why):
        require(ok, f"{path.name}: {why}")

    check(path.is_file() and not path.is_symlink(), "missing or linked TIFF")
    with Image.open(path) as im:
        check(
            im.format == "TIFF"
            and im.mode == "RGB"
            and im.n_frames == 1
            and tuple(im.tag_v2.get(258, ())) == (8, 8, 8),
            "expected single RGB 8-bit TIFF",
        )
        check(im.info.get("icc_profile"), "missing ICC profile")
        icc = ImageCms.ImageCmsProfile(io.BytesIO(im.info["icc_profile"]))
        label = ImageCms.getProfileDescription(icc).strip()
        check(
            icc.profile.xcolor_space.strip() == "RGB"
            and re.match(r"^s\s*rgb(?:$|[\s_-])", label, re.I),
            "expected sRGB",
        )
        exif = im.getexif()
        check("lightroom classic" in str(exif.get(305, "")).lower(), "renderer unverified")
        check(exif.get(274, 1) == 1, "unexpected orientation")
        if item.get("camera") is not None:
            check(exif.get(272) == item["camera"], "camera mismatch")
        if item.get("iso") is not None:
            check(exif.get_ifd(34665).get(34855) == item["iso"], "ISO mismatch")
        check(700 in im.tag_v2, "missing XMP, include all metadata")
        _, d, b = settings(im.tag_v2[700])
        check(d.get(CRS + "RawFileName") == item["file"], "wrong source")
        for key, value in a.items():
            if key in NUMERIC:
                check(key in b and abs(float(value) - float(b[key])) < 1e-5, key + " mismatch")
            else:
                check(b.get(key) == value, key + " mismatch")
        h = hashlib.sha256()
        for y in range(0, im.height, 128):
            h.update(im.crop((0, y, im.width, min(y + 128, im.height))).tobytes())
        return {
            "id": path.stem,
            "size": im.size,
            "rgb": h.hexdigest(),
            "sha256": digest(path),
            "icc_sha256": hashlib.sha256(im.info["icc_profile"]).hexdigest(),
        }


class IncompleteExport(ValueError):
    def __init__(self, report):
        self.report = report
        detail = next(iter(report["invalid"].values()), "")
        super().__init__("missing, invalid or unexpected exports. " + detail)


def verify(run, records, supplement=None):
    from PIL import Image, ImageCms

    names = {Path(i["file"]).stem + ".tif" for i, _ in records}
    folder = run / "renders"
    require(folder.is_dir() and not folder.is_symlink(), "missing or linked renders directory")
    paths = {file.name: file for file in folder.iterdir()}
    if supplement is not None:
        require(supplement.is_dir() and not supplement.is_symlink(), "invalid supplement")
        additions = {file.name: file for file in supplement.iterdir()}
        require(
            additions and additions.keys() == names - paths.keys(),
            "supplement must contain exactly the missing exports",
        )
        paths.update(additions)
    invalid = {}
    result, seen, warnings = [], {}, []
    repeats, differing, incomparable = {}, [], []
    for i, a in records:
        name = Path(i["file"]).stem + ".tif"
        if name not in paths:
            continue
        try:
            row = inspect_tiff(paths[name], i, a)
        except (
            OSError,
            ValueError,
            TypeError,
            ET.ParseError,
            ImageCms.PyCMSError,
            Image.DecompressionBombError,
            SyntaxError,
        ) as exc:
            invalid[name] = str(exc)
            continue
        key = (i["raw_hash"], row["size"], row["rgb"])
        if key in seen and a != seen[key][1]:
            warnings.append([seen[key][0], row["id"]])
        seen[key] = row["id"], a
        # One reference per compatible output group, even when an earlier file differs.
        group = repeats.setdefault((i["raw_hash"], i.get("repeat_hash", i["xmp_hash"])), {})
        layout = row["size"], row.pop("icc_sha256")
        if group and layout not in group:
            first = next(iter(group.values()))
            reason = "icc" if first["size"] == row["size"] else "dimensions"
            incomparable.append({"ids": [first["id"], row["id"]], "reason": reason})
        reference = group.setdefault(layout, row)
        if reference["rgb"] != row["rgb"]:
            differing.append([reference["id"], row["id"]])
        result.append(row)
    report = {
        "verified_metadata": len(result),
        "identical_pixels_different_settings": warnings,
        "same_settings_different_pixels": differing,
        "incomparable_repeats": incomparable,
        "files": result,
        "missing": sorted(names - paths.keys()),
        "unexpected": sorted(paths.keys() - names),
        "invalid": invalid,
    }
    if differing or incomparable:
        report["repeatability_note"] = (
            "Repeats match staged RAW and XMP inputs. Live edits and the cause of any "
            "pixel differences remain unverified."
        )
    if invalid or report["missing"] or report["unexpected"]:
        raise IncompleteExport(report)
    return report


def compare(first, second):
    from PIL import Image, ImageChops

    with Image.open(first) as a, Image.open(second) as b:
        require(
            a.size == b.size
            and a.mode == b.mode == "RGB"
            and a.info.get("icc_profile")
            and a.info.get("icc_profile") == b.info.get("icc_profile"),
            "need equal geometry and ICC",
        )
        require(
            all(
                im.format == "TIFF"
                and tuple(im.tag_v2.get(258, ())) == (8, 8, 8)
                and im.getexif().get(274, 1) == 1
                for im in (a, b)
            ),
            "need upright RGB8 TIFFs",
        )
        # Pillow checks for a second TIFF directory without decoding the later image.
        require(not (a.is_animated or b.is_animated), "need single-frame TIFFs")
        hist = [0] * 256
        for y in range(0, a.height, 128):
            rect = (0, y, a.width, min(a.height, y + 128))
            for k, n in enumerate(ImageChops.difference(a.crop(rect), b.crop(rect)).histogram()):
                hist[k % 256] += n
        return {
            "identical": hist[0] == sum(hist),
            "max_abs": max(i for i, n in enumerate(hist) if n),
            "rms_code": math.sqrt(sum(n * i * i for i, n in enumerate(hist)) / sum(hist)),
        }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="command", required=True)
    s = commands.add_parser("stage", help="dry run unless --write")
    s.add_argument("spec", type=Path)
    s.add_argument("run", type=Path)
    s.add_argument("--catalog", type=Path, required=True)
    s.add_argument("--write", action="store_true")
    s.add_argument(
        "--render-size",
        type=int,
        nargs=2,
        metavar=("WIDTH", "HEIGHT"),
        help="full export pixels per photo, adds RGB8 render bytes to the space check",
    )
    commands.add_parser("check").add_argument("run", type=Path)
    v = commands.add_parser("verify", help="audit every export, including interrupted runs")
    v.add_argument("run", type=Path)
    v.add_argument("--supplement", type=Path, help="separate folder with only missing TIFFs")
    c = commands.add_parser("compare")
    c.add_argument("first", type=Path)
    c.add_argument("second", type=Path)
    args = p.parse_args()
    if args.command == "stage":
        result = stage(args)
    elif args.command == "compare":
        result = compare(args.first, args.second)
    else:
        records = preflight(args.run)
        result = (
            verify(args.run, records, args.supplement)
            if args.command == "verify"
            else {"checked": len(records)}
        )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    try:
        main()
    except IncompleteExport as exc:
        print(json.dumps(exc.report, indent=2))
        sys.exit("Stopped: " + str(exc))
    except (OSError, ValueError, TypeError, KeyError, ET.ParseError, ImportError) as exc:
        sys.exit("Stopped: " + str(exc))

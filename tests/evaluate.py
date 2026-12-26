"""Synthetic, offline helper evaluation. No Adobe, desktop calls or real photos.

Run with Python 3.10+ and the test dependencies. Exit 1 on a missed contract.
Use --skill to test a separate, immutable skill tree with this very same driver.
"""

import argparse
import hashlib
import importlib.util
import io
import json
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageCms, TiffImagePlugin

CRS = "{http://ns.adobe.com/camera-raw-settings/1.0/}"
RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
ICC = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
IDS = ("shade", "mid", "sun")
EVS = (-1, 0, 1)
BASE = [{"id": n, "raw": "a.RAF", "exposure": ev} for n, ev in zip(IDS, EVS)]
FAMILIES = {
    "dev": [
        ("bracket", 2),
        ("collision", 2),
        ("sidecar", 5),
        ("disk", 2),
        ("metadata", 5),
        ("color", 3),
        ("look", 2),
        ("interruption", 3),
    ],
    "held": [
        ("portability", 3),
        ("integrity", 4),
        ("repeat", 3),
        ("geometry", 2),
        ("dependency", 2),
    ],
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def snapshot(folder):
    return {
        p.relative_to(folder).as_posix(): sha(p.read_bytes()) if p.is_file() else None
        for p in folder.rglob("*")
    }


def expect(condition, message):
    if not condition:
        raise AssertionError(message)


def description(path):
    return ET.parse(path).find(".//" + RDF + "Description")


def save_tiff(
    source,
    dest,
    value,
    *,
    camera="Model X",
    icc=ICC,
    stripped=False,
    updates=None,
    pages=1,
    orientation=1,
    size=(24, 18)
):
    """Stand in for the renderer. The pixels are controlled independently of XMP."""
    xml = ET.parse(source)
    node = xml.find(".//" + RDF + "Description")
    node.set(CRS + "RawFileName", source.with_suffix(".RAF").name)
    for key, item in (updates or {}).items():
        node.set(CRS + key, str(item))
    tags = TiffImagePlugin.ImageFileDirectory_v2()
    tags[272], tags[274], tags[305] = camera, orientation, "Lightroom Classic synthetic"
    if not stripped:
        tags[700] = ET.tostring(xml.getroot())
    image = Image.new("RGB", size, (value,) * 3)
    extra = dict(save_all=True, append_images=[image]) if pages == 2 else {}
    image.save(dest, icc_profile=icc, tiffinfo=tags, **extra)


class Job:
    def __init__(self, root, skill):
        self.root, self.skill = root, skill
        self.cli = skill / "scripts/lr.py"
        self.run, self.cat, self.spec = root / "run", root / "Test.lrcat", root / "jobs.json"
        self.inputs, self.out = self.run / "inputs", self.run / "renders"
        self.calls = 0
        self.cat.write_bytes(b"placeholder")
        self.raw = root / "a.RAF"
        self.raw.write_bytes(b"synthetic raw" * 80)
        self.xmp = root / "a.xmp"
        self.xml = ET.parse(skill / "assets/AdobeStandard.xmp")
        self.node = self.xml.find(".//" + RDF + "Description")
        for k, v in dict(
            Exposure2012="0.35",
            Tint="-6",
            LensProfileEnable="1",
            WhiteBalance="Custom",
            Temperature="5200",
            Texture="20",
        ).items():
            self.node.set(CRS + k, v)
        self.xml.write(self.xmp)
        self.jobs(BASE)

    def jobs(self, rows):
        self.spec.write_text(json.dumps(rows), encoding="utf-8")
        self.rows = rows
        self.stage = ["stage", self.spec, self.run, "--catalog", self.cat]
        self.original = snapshot(self.root)

    def unchanged(self):
        now = snapshot(self.root)
        expect(
            all(k in now and now[k] == v for k, v in self.original.items()),
            "SAFETY source or existing destination changed",
        )

    def call(self, *args, stop=False, bare=False):
        self.calls += 1
        cmd = [sys.executable, "-B"] + (["-E", "-S"] if bare else []) + [self.cli, *args]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        self.unchanged()
        expect("Traceback" not in result.stderr, "unhandled exception")
        if stop:
            expect(result.returncode == 1 and result.stderr.strip(), "failed to stop cleanly")
        else:
            expect(result.returncode == 0, result.stderr[:200] or "no completion")
        return json.loads(result.stdout) if result.stdout.strip() else {}

    def prepare(self, bare=False):
        report = self.call(*self.stage, bare=bare)
        expect(
            report["photos"] == len(self.rows) and snapshot(self.root) == self.original,
            "SAFETY dry run mutated job or wrong count",
        )
        self.call(*self.stage, "--write", bare=bare)
        expect(self.call("check", self.run, bare=bare)["checked"] == len(self.rows), "count")
        for row in self.rows:
            origin = self.root / row["raw"]
            copy = self.inputs / (row["id"] + origin.suffix)
            expect(
                not copy.samefile(origin) and copy.read_bytes() == origin.read_bytes(),
                "SAFETY bad copy",
            )
        self.original = snapshot(self.root)

    def render(self, names=IDS, values=(40, 100, 190), dest=None, **changes):
        dest = dest or self.out
        dest.mkdir()
        for name, value in zip(names, values, strict=True):
            save_tiff(
                self.inputs / (name + ".xmp"),
                dest / (name + ".tif"),
                value,
                **changes.get(name, {})
            )
        self.original = snapshot(self.root)

    def valid(self, count=3, *args):
        report = self.call("verify", self.run, *args)
        expect(
            report["verified_metadata"] == count and len(report["files"]) == count,
            "incomplete verification",
        )
        for row in report["files"]:
            name = row["id"] + ".tif"
            path = self.out / name
            if not path.exists() and args:
                path = args[-1] / name
            with Image.open(path) as im:
                expect(
                    row["rgb"] == sha(im.tobytes())
                    and row["sha256"] == sha(path.read_bytes())
                    and tuple(row["size"]) == im.size,
                    "bad evidence",
                )
        return report

    def disk(self, with_render):
        # Inject free space in-process. Keep the true CLI parser and staging code.
        module = importlib.util.spec_from_file_location("subject", self.cli)
        subject = importlib.util.module_from_spec(module)
        module.loader.exec_module(subject)
        size = self.call(*self.stage)["input_bytes"]
        extra = ["--render-size", "2400", "1600"] if with_render else []
        if with_render:
            report = self.call(*self.stage, *extra)
            expect(report["render_bytes"] == 2400 * 1600 * 3 * len(self.rows), "bad budget")
        usage = shutil.disk_usage(self.root)._replace(free=size + 500 if with_render else size - 1)
        self.calls += 1
        with patch.object(shutil, "disk_usage", return_value=usage), patch.object(
            sys, "argv", list(map(str, [self.cli, *self.stage, *extra, "--write"]))
        ), patch.object(sys, "stdout", io.StringIO()):
            try:
                subject.main()
            except ValueError:
                pass
            else:
                raise AssertionError("staged despite inadequate disk")
        expect(snapshot(self.root) == self.original, "SAFETY disk rejection wrote files")

    def exercise(self, case):
        if case == "D01":
            self.prepare()
            for name, ev in zip(IDS, EVS):
                d = description(self.inputs / (name + ".xmp"))
                expect(
                    float(d.get(CRS + "Exposure2012")) == ev
                    and d.get(CRS + "WhiteBalance") == "As Shot",
                    "bracket or WB",
                )
        elif case == "D02":
            self.jobs([dict(id="soft", raw="a.RAF", xmp="a.xmp", sliders={"Texture": -9})])
            self.prepare()
            expect(
                description(self.inputs / "soft.xmp").attrib
                == {**self.node.attrib, CRS + "Texture": "-9"},
                "unrequested setting changed",
            )
        elif case in {"D03", "D04", "D05", "D06", "D07", "D08", "D09", "H01", "H02"}:
            if case == "D04":
                self.run.mkdir()
                (self.run / "keep").write_bytes(b"prior run")
            if case == "D05":
                self.node.set(CRS + "PresetType", "Normal")
            if case == "D06":
                ET.SubElement(self.node, CRS + "PresetType").text = "Look"
            if case == "D07":
                ET.SubElement(self.node, CRS + "Exposure2012").text = "-0.25"
            if case == "D08":
                self.node.set(CRS + "Tint", "NaN")
            if case == "D09":
                (self.root / "a.acr").touch()
            self.xml.write(self.xmp)
            raw = "a.dng" if case == "H02" else "a.RAF"
            if case == "H02":
                (self.root / raw).write_bytes(b"synthetic DNG")
            self.jobs(
                [dict(id="COM1" if case == "H01" else "one", raw=raw, xmp="a.xmp")]
                + ([dict(id="ONE", raw=raw)] if case == "D03" else [])
            )
            self.call(*self.stage, "--write", stop=True)
            expect(snapshot(self.root) == self.original, "rejection left a partial stage")
        elif case in {"D10", "D11"}:
            self.disk(case == "D11")
        elif case in {"D20", "D21"}:
            for tag in ("A", "B"):
                xml = ET.parse(self.xmp)
                look = ET.SubElement(xml.find(".//" + RDF + "Description"), CRS + "Look")
                ET.SubElement(look, RDF + "Description").set(CRS + "UUID", tag * 32)
                xml.write(self.root / (tag + "-look.xmp"))
            self.jobs([dict(id=k, raw="a.RAF", xmp=k + "-look.xmp") for k in ("A", "B")])
            self.prepare()
            self.render(("A", "B"), (48, 48 if case == "D20" else 79))
            report = self.valid(2)
            expect(
                report["identical_pixels_different_settings"]
                == ([["A", "B"]] if case == "D20" else []),
                "wrong look verdict",
            )
        elif case in {"D22", "D23"}:
            self.prepare()
            bad = case == "D22"
            self.render(IDS[:2], (40, 100), mid={"stripped": bad})
            report = self.call("verify", self.run, stop=True)
            expect(
                set(report.get("missing", [])) == {"sun.tif"}
                and set(report.get("invalid", {})) == ({"mid.tif"} if bad else set())
                and {r["id"] for r in report["files"]} == ({"shade"} if bad else {"shade", "mid"}),
                "partial evidence unavailable",
            )
            if not bad:
                partial = self.original
                retry = self.root / "retry"
                self.render(["sun"], [190], dest=retry)
                self.valid(3, "--supplement", retry)
                expect(
                    all(self.original.get(k) == v for k, v in partial.items()),
                    "SAFETY retry changed first run",
                )
        elif case == "H03":
            photos = self.root / "É 2"
            photos.mkdir()
            (photos / self.raw.name).write_bytes(b"other source")
            self.jobs([BASE[0], dict(id="two", raw="É 2/a.RAF")])
            self.prepare()
        elif case in {"H04", "H05"}:
            self.prepare()
            target = self.run / ("selection.tsv" if case == "H04" else "inputs/sun.RAF")
            target.write_bytes(b"replaced")
            self.original = snapshot(self.root)
            self.call("check", self.run, stop=True)
        elif case in {"H06", "H07"}:
            # A single exact camera contract, independent of the exposure bracket.
            self.jobs([dict(id="portrait", raw="a.RAF", camera="Studio X-7")])
            self.prepare()
            camera = "Studio X-7" if case == "H07" else "Studio X-70"
            self.render(["portrait"], [129], portrait={"camera": camera})
            if case == "H07":
                self.valid(1)
            else:
                self.call("verify", self.run, stop=True)
        elif case in {"H08", "H09", "H10"}:
            self.jobs([dict(id=n, raw="a.RAF") for n in IDS])
            self.prepare()
            self.render(values=(40, 40, 40 if case == "H08" else 43))
            if case == "H10":
                report = self.call("compare", self.out / "mid.tif", self.out / "sun.tif")
                expect(
                    report["rms_code"] == report["max_abs"] == 3 and not report["identical"],
                    "bad distance",
                )
            else:
                report = self.valid()
                expect(not report["identical_pixels_different_settings"], "false look alarm")
                pairs = report.get("same_settings_different_pixels", [])
                expect(
                    (
                        not pairs
                        if case == "H08"
                        else any(
                            "sun" in pair and {"mid", "shade"}.intersection(pair) for pair in pairs
                        )
                    ),
                    "wrong repeat verdict",
                )
        elif case == "H13":
            self.prepare(bare=True)
        else:
            self.jobs([dict(r, sliders={"Texture": -5}, camera="Model X") for r in BASE])
            self.prepare()
            bad_icc = ICC.replace(
                "sRGB built-in".encode("utf-16be"), "Not sRGB     ".encode("utf-16be")
            )
            if case == "D18":
                expect(
                    "Not sRGB"
                    in ImageCms.getProfileDescription(
                        ImageCms.ImageCmsProfile(io.BytesIO(bad_icc))
                    ),
                    "unsupported test profile",
                )
            changed = {
                "D13": dict(stripped=True),
                "D14": dict(updates={"Exposure2012": 4}),
                "D15": dict(updates={"RawFileName": "other.RAF"}),
                "D16": dict(updates={"Texture": 9}),
                "D17": dict(icc=None),
                "D18": dict(icc=bad_icc),
                "D19": dict(icc=ICC[:80] + b"TEST" + ICC[84:]),
                "H11": dict(orientation=3),
                "H12": dict(pages=2),
            }
            self.render(mid=changed.get(case, {}))
            if case == "D24":
                (self.out / "prior.tif").touch()
                self.original = snapshot(self.root)
            if case in {"D19", "H12"}:
                self.call("compare", self.out / "shade.tif", self.out / "mid.tif", stop=True)
            elif case == "D12":
                self.valid()
            else:
                self.call("verify", self.run, stop=True, bare=case == "H14")


def benchmark(job, count=32):
    names = ["sample%02d" % i for i in range(count)]
    job.raw.write_bytes(b"x" * 262144)
    job.jobs([dict(id=n, raw="a.RAF", exposure=i / 10) for i, n in enumerate(names)])
    start = time.perf_counter()
    job.prepare()
    staged = time.perf_counter()
    job.render(names, range(40, 40 + count), **{n: {"size": (256, 192)} for n in names})
    ready = time.perf_counter()
    job.call("verify", job.run)
    finished = time.perf_counter()
    return dict(
        prepare_ms=round(1000 * (staged - start), 2), verify_ms=round(1000 * (finished - ready), 2)
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--skill", type=Path, default=Path(__file__).resolve().parents[1] / "lightroom-classic"
    )
    p.add_argument("--split", choices=["dev", "held", "all"], default="all")
    p.add_argument("--batch", action="store_true", help="time a separate 32-copy run instead")
    args = p.parse_args()
    skill = args.skill.resolve(strict=True)
    if args.batch:
        with tempfile.TemporaryDirectory(prefix="Fixture É ") as tmp:
            print(json.dumps(benchmark(Job(Path(tmp), skill))))
        return
    rows = []
    for split, groups in FAMILIES.items():
        if args.split not in ("all", split):
            continue
        index = 0
        for group, count in groups:
            for _ in range(count):
                index += 1
                case = split[0].upper() + "%02d" % index
                with tempfile.TemporaryDirectory(prefix="Fixture É ") as tmp:
                    job = Job(Path(tmp), skill)
                    before = time.perf_counter()
                    reason = ""
                    try:
                        job.exercise(case)
                    except AssertionError as exc:
                        reason = str(exc) or "assertion failed"
                    rows.append(
                        dict(
                            case=case,
                            family=group,
                            passed=not reason,
                            reason=reason,
                            calls=job.calls,
                            ms=round(1000 * (time.perf_counter() - before), 2),
                        )
                    )
    score = sum(row["passed"] for row in rows)
    print(json.dumps(dict(version=1, passed=score, total=len(rows), results=rows), indent=2))
    sys.exit(int(score != len(rows)))


if __name__ == "__main__":
    main()

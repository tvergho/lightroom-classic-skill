"""Exercise a whole offline batch with synthetic data and rendered TIFF fixtures."""

import json
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image, ImageCms, TiffImagePlugin

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "lightroom-classic/scripts/lr.py"
CRS = "{http://ns.adobe.com/camera-raw-settings/1.0/}"


class BatchTest(unittest.TestCase):
    def cli(self, *args, error=None):
        result = subprocess.run(
            [sys.executable, "-B", CLI, *args], capture_output=True, text=True, check=False
        )
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="Bracket É ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.run_dir = self.root / "job"
        catalog = self.root / "Test.lrcat"
        catalog.touch()
        self.source = self.root / "sample.RAF"
        self.source.write_bytes(b"synthetic payload, no camera data")
        spec = self.root / "bracket.json"
        spec.write_bytes((ROOT / "examples/bracket.json").read_bytes())
        self.stage = ["stage", spec, self.run_dir, "--catalog", catalog]
        self.assertEqual(self.cli(*self.stage)["photos"], 3)
        self.assertFalse(self.run_dir.exists())
        self.cli(*self.stage, "--write")
        self.out = self.run_dir / "renders"
        self.out.mkdir()
        self.icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()

    def render(self, name, code, source=None, exposure=None):
        xml = ET.parse(self.run_dir / "inputs" / (name + ".xmp"))
        settings = xml.find(".//{*}Description")
        settings.set(CRS + "RawFileName", (source or name) + ".RAF")
        if exposure is not None:
            settings.set(CRS + "Exposure2012", str(exposure))
        tags = TiffImagePlugin.ImageFileDirectory_v2()
        tags[305] = "Lightroom Classic test fixture"
        tags[700] = ET.tostring(xml.getroot())
        Image.new("RGB", (18, 16), (code,) * 3).save(
            self.out / (name + ".tif"), icc_profile=self.icc, tiffinfo=tags
        )

    def test_compare_and_verify(self):
        for name, value in zip(("minus1", "base", "plus1"), (50, 100, 200)):
            self.render(name, value)
        report = self.cli("verify", self.run_dir)
        self.assertEqual(report["verified_metadata"], 3)
        self.assertFalse(report["identical_pixels_different_settings"])
        self.assertEqual(
            self.cli("compare", self.out / "minus1.tif", self.out / "base.tif")["rms_code"], 50
        )
        self.render("plus1", 100)
        self.assertEqual(
            self.cli("verify", self.run_dir)["identical_pixels_different_settings"],
            [["base", "plus1"]],
        )

    def test_incomplete_misnamed_and_wrong_exposure(self):
        self.render("base", 120)
        self.cli("verify", self.run_dir, error="missing")
        self.render("minus1", 40)
        self.render("plus1", 240, source="base")
        self.cli("verify", self.run_dir, error="wrong source")
        self.render("plus1", 240, exposure=0)
        self.cli("verify", self.run_dir, error="Exposure2012 mismatch")

    def test_refuse_reuse_and_detect_changed_plan(self):
        self.cli(*self.stage, "--write", error="new run")
        (self.run_dir / "selection.tsv").write_bytes(b"changed")
        self.cli("check", self.run_dir, error="selection differs")
        self.assertEqual(self.source.read_bytes(), b"synthetic payload, no camera data")

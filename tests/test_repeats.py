"""Synthetic repeat controls and single-image comparison, independent of a live host."""

import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from evaluate import CRS, ICC, RDF, Job, save_tiff, snapshot

SKILL = Path(__file__).resolve().parents[1] / "lightroom-classic"
DRIFT = "same_settings_different_pixels"
SKIPPED = "incomparable_repeats"


class RepeatTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="Repeats ")
        self.addCleanup(temp.cleanup)
        self.job = Job(Path(temp.name), SKILL)
        self.job.node.set(CRS + "RawFileName", "a.RAF")
        self.job.xml.write(self.job.xmp)

    def pair(self, left=1, right=1, value=25):
        a, b = self.job.root / "one.tif", self.job.root / "two.tif"
        save_tiff(self.job.xmp, a, 25, pages=left)
        save_tiff(self.job.xmp, b, value, pages=right)
        self.job.original = snapshot(self.job.root)
        return self.job.call("compare", a, b, stop=left != 1 or right != 1)

    def test_single_frames(self):
        self.assertEqual(self.pair(), dict(identical=True, max_abs=0, rms_code=0))
        self.assertEqual(self.pair(value=42), dict(identical=False, max_abs=17, rms_code=17))

    def test_left_extra_page(self):
        self.assertEqual(self.pair(left=2), {})

    def test_right_extra_page(self):
        self.assertEqual(self.pair(right=2), {})

    def stage(self, names="ab", **changes):
        self.job.jobs(
            [dict({"id": n, "raw": "a.RAF", "xmp": "a.xmp"}, **changes.get(n, {})) for n in names]
        )
        self.job.prepare()

    def test_metadata_only(self):
        self.stage()
        self.job.render("ab", [42, 42], b={"camera": "Different file tag"})
        report = self.job.valid(2)
        a, b = report["files"]
        self.assertNotEqual(a["sha256"], b["sha256"])
        self.assertEqual(a["rgb"], b["rgb"])
        self.assertFalse(report.get(DRIFT))
        self.assertFalse(report.get(SKIPPED))

    def test_four_with_outlier(self):
        self.stage("abcd")
        self.job.render("abcd", [45, 52, 45, 45])
        report = self.job.valid(4)
        self.assertFalse(report.get(SKIPPED))
        self.assertTrue(report.get(DRIFT))
        for pair in report[DRIFT]:
            self.assertIn("b", pair)
            self.assertEqual(len(set(pair)), 2)

    def changed_sidecar(self):
        self.job.xml.write(self.job.root / "other.xmp")
        self.stage(b={"xmp": "other.xmp"})
        self.job.render("ab", [8, 9])
        report = self.job.valid(2)
        self.assertFalse(report.get(DRIFT))
        self.assertFalse(report.get(SKIPPED))

    def test_different_crop(self):
        self.job.node.set(CRS + "HasCrop", "True")
        self.job.node.set(CRS + "CropLeft", "0.10")
        self.job.xml.write(self.job.xmp)
        self.job.node.set(CRS + "CropLeft", "0.25")
        self.changed_sidecar()

    def test_different_mask(self):
        masks = ET.SubElement(self.job.node, CRS + "MaskGroupBasedCorrections")
        mask = ET.SubElement(ET.SubElement(masks, RDF + "Seq"), RDF + "li")
        mask.set(CRS + "LocalExposure2012", "0.2")
        self.job.xml.write(self.job.xmp)
        mask.set(CRS + "LocalExposure2012", "0.4")
        self.changed_sidecar()

    def test_controls_and_existing_warning(self):
        (self.job.root / "other.RAF").write_bytes(b"another source")
        self.stage("abcd", b={"raw": "other.RAF"}, c={"exposure": 1}, d={"exposure": 2})
        self.job.render("abcd", [25, 60, 91, 25])
        report = self.job.valid(4)
        self.assertFalse(report.get(DRIFT))
        self.assertFalse(report.get(SKIPPED))
        self.assertEqual(report["identical_pixels_different_settings"], [["a", "d"]])

    def test_different_size(self):
        self.stage()
        self.job.render("ab", [15, 20], b={"size": (18, 24)})
        report = self.job.valid(2)
        self.assertFalse(report.get(DRIFT))
        self.assertEqual(report.get(SKIPPED), [{"ids": ["a", "b"], "reason": "dimensions"}])

    def test_icc_subgroup(self):
        self.stage("abc")
        other = ICC[:80] + b"TEST" + ICC[84:]
        self.job.render("abc", [21, 42, 63], b={"icc": other}, c={"icc": other})
        report = self.job.valid(3)
        self.assertEqual(report.get(DRIFT), [["b", "c"]])
        self.assertEqual(report.get(SKIPPED), [{"ids": ["a", "b"], "reason": "icc"}])

    def test_invalid_sibling(self):
        self.stage("abc")
        self.job.render("abc", [30, 31, 32], b={"stripped": True})
        report = self.job.call("verify", self.job.run, stop=True)
        self.assertEqual(set(report["invalid"]), {"b.tif"})
        self.assertEqual(report["verified_metadata"], 2)
        self.assertEqual(report.get(DRIFT), [["a", "c"]])

    def test_missing_then_supplement(self):
        self.stage("abc")
        self.job.render("ab", [50, 50])
        report = self.job.call("verify", self.job.run, stop=True)
        self.assertEqual(report["missing"], ["c.tif"])
        self.assertFalse(report.get(DRIFT))
        first = snapshot(self.job.run)
        retry = self.job.root / "retry"
        self.job.render("c", [51], dest=retry)
        combined = self.job.valid(3, "--supplement", retry)
        self.assertEqual(snapshot(self.job.run), first)
        self.assertEqual(combined.get(DRIFT), [["a", "c"]])

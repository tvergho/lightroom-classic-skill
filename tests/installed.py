"""Run the packaged skill outside its checkout. No Adobe software or accounts needed."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from evaluate import expect, snapshot
from sdk_roundtrip import exercise

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
NAME = "lightroom-classic"


def passed(message):
    print("PASS", message, flush=True)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(f"- Passed: {message}\n")


def install(root):
    archive = root / "package.zip"
    subprocess.run(
        ["git", "archive", "--format=zip", "-o", archive, "HEAD", NAME],
        cwd=REPO,
        check=True,
    )
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(root / "unpacked")
    source = root / "unpacked" / NAME
    expected = snapshot(source)
    for item in (
        "SKILL.md",
        "agents/openai.yaml",
        "references/batch.md",
        "references/desktop.md",
        "references/verify.md",
        "scripts/foreground.py",
        "assets/VerifiedExport.lrplugin/Info.lua",
    ):
        expect(expected.get(item) is not None, "missing package file: " + item)
    for client in (".claude", ".agents"):
        skill = root / "Photo project É 東京" / client / "skills" / NAME
        shutil.copytree(source, skill)
        for flags, result in [(["-E", "-S"], "TIFF tests skipped"), ([], "TIFF checks passed")]:
            output = subprocess.check_output(
                [sys.executable, "-B", *flags, "scripts/selftest.py"],
                cwd=skill,
                text=True,
                timeout=30,
            )
            expect(result in output, output)
        expect(snapshot(skill) == expected, "project copy differs from the ZIP")
        passed(f"{client}/skills: ZIP install and self-test without and with Pillow")
    return skill


def regressions(root, skill):
    result = subprocess.run(
        [sys.executable, "-B", HERE / "evaluate.py", "--skill", skill, "--split", "all"],
        cwd=root,
        stdout=subprocess.PIPE,
        text=True,
        timeout=240,
    )
    report = json.loads(result.stdout)
    for row in report["results"]:
        if not row["passed"]:
            print(row["case"], row["family"], row["reason"], flush=True)
    result.check_returncode()
    expect(report["passed"] == report["total"] >= 38, "incomplete or failing regression suite")
    passed(f'{report["passed"]}/{report["total"]} synthetic CLI regression cases')


def main():
    with tempfile.TemporaryDirectory(prefix="LR CI ") as tmp:
        root = Path(tmp).resolve()
        skill = install(root)
        before = snapshot(skill)
        job = root / "Trial É 東京"
        job.mkdir()
        exercise(job, skill)
        passed(
            "Packaged Lua commands with simulated SDK, partial TIFF recovery and pixel checks"
        )
        if sys.platform == "win32":
            from windows_checks import file_lock, window_probe

            window_probe(skill)
            passed("Win32 PID, process image and Unicode title on a hidden test window")
            file_lock(root, skill)
            passed("PowerShell: locked TIFF, partial audit, release and clean retry")
        else:
            print("SKIP native Windows checks on", sys.platform)
        regressions(root, skill)
        expect(snapshot(skill) == before, "installed skill was modified")
        passed("Installed files unchanged. No Adobe renderer or agent session was used.")


if __name__ == "__main__":
    main()

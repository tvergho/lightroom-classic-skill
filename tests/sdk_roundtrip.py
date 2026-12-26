"""Bundled CLI and menu commands against a small fake SDK with real local files.

Everything here is synthetic. It does not show how Lightroom itself behaves.
"""

import os
from pathlib import Path

from evaluate import CRS, Job, description, expect, save_tiff, snapshot
from lupa.lua51 import LuaRuntime

NAMES = ("base", "repeat", "brighter")
OFF = "export_useSubfolder reimportExportedPhoto renamingTokensOn size_doConstrain"
OFF += " outputSharpeningOn useWatermark minimizeEmbeddedMetadata"
OPTIONS = dict.fromkeys(OFF.split(), False) | dict(
    export_destinationType="specificFolder",
    collisionHandling="rename",
    extensionCase="lowercase",
    format="TIFF",
    export_colorSpace="sRGB",
    export_bitDepth=8,
    tiff_compressionMethod="compressionMethod_None",
    removeLocationMetadata=True,
    metadata_exportMode="all",
    export_postProcessing="doNothing",
)


def develop(raw):
    """Read the fake catalog's settings from the staged sidecar independently of the plan."""
    node = description(raw.with_suffix(".xmp"))
    expect(node.find(CRS + "Look") is None, "fixture does not model looks")
    settings = {
        k: node.get(CRS + k) for k in ("ProcessVersion", "CameraProfile", "WhiteBalance")
    }
    return settings | {"Exposure2012": float(node.get(CRS + "Exposure2012"))}


def tone(raw):
    return round(80 * 2 ** develop(raw)["Exposure2012"])


def menu(job, command, names=NAMES, answer="ok", missing=None):
    """Run one menu command. Return its message, prompts and newly created names."""
    lua = LuaRuntime()
    messages, prompts = [], []

    def api(**members):
        return lua.table_from(members)

    def local(path):
        expect(Path(path).resolve().is_relative_to(job.root), "SAFETY path outside the job")
        return Path(path)

    def exists(path):
        path = local(path)
        return "directory" if path.is_dir() else "file" if path.is_file() else False

    def photo(raw):
        return api(
            getRawMetadata=lambda self, key: {"path": str(raw), "isVirtualCopy": False}[key],
            getDevelopSettings=lambda self: lua.table_from(develop(raw)),
        )

    def confirm(*text):
        prompts.append("\n".join(text))
        return answer

    def export(request):
        got = dict(request.exportSettings.items())
        wrong = {k: got.get("LR_" + k) for k, v in OPTIONS.items() if got.get("LR_" + k) != v}
        expect(not wrong, f"unexpected export options {wrong}")
        out = local(got["LR_export_destinationPathPrefix"])
        raws = [Path(p.getRawMetadata(p, "path")) for p in request.photosToExport.values()]
        expect(out == job.out and [r.stem for r in raws] == list(names), "wrong export request")

        def render(self):
            for raw in raws:
                if raw.stem != missing:
                    save_tiff(raw.with_suffix(".xmp"), out / (raw.stem + ".tif"), tone(raw))

        return api(doExportOnCurrentTask=render)

    photos = lua.table_from([photo(job.inputs / (name + ".RAF")) for name in names])
    catalog = api(
        getPath=lambda self: str(job.cat),
        getTargetPhoto=lambda self: photos[1],
        getTargetPhotos=lambda self: photos,
    )
    sdk = dict(
        LrApplication=api(activeCatalog=lambda: catalog),
        LrDialogs=api(confirm=confirm, message=lambda *text: messages.append(" | ".join(text))),
        LrExportSession=export,
        LrFileUtils=api(
            exists=exists,
            createDirectory=lambda path: local(path).mkdir(),
            readFile=lambda path: local(path).read_bytes().decode("utf-8"),
        ),
        LrPathUtils=api(leafName=os.path.basename, parent=os.path.dirname, child=os.path.join),
        LrTasks=lua.execute("return {pcall=pcall, startAsyncTask=function(f) f() end}"),
    )
    state = lua.globals()
    state["import"] = lambda name: sdk[name]
    state.io = state.os = state.python = None
    before = snapshot(job.root)
    source = job.skill / "assets/VerifiedExport.lrplugin" / command
    lua.execute(source.read_text(encoding="utf-8"))
    after = job.original = snapshot(job.root)
    expect(before.items() <= after.items(), "SAFETY menu command changed existing files")
    return "\n".join(messages), prompts, {Path(p).name for p in after.keys() - before.keys()}


def roundtrip(job, missing=None):
    rows = [dict(id=name, raw="a.RAF") for name in NAMES]
    rows[2]["exposure"] = 0.5
    job.jobs(rows)
    job.prepare()
    for name, ev in zip(NAMES, ("0", "0", "0.5")):
        message, prompts, created = menu(job, "Inspect.lua", [name])
        expect({f"Photo   {name}.RAF", f"Exposure   {ev}"} <= set(message.split("\n")), message)
        expect(not prompts and not created, "inspection had effects")

    message, prompts, created = menu(job, "Export.lua", answer="cancel")
    expect(len(prompts) == 1 and not message and not created, "cancel had effects")
    expect(str(job.cat) in prompts[0] and str(job.out) in prompts[0], "unclear confirmation")

    message, prompts, created = menu(job, "Export.lua", missing=missing)
    expect(
        (f"Missing export {missing}.tif" if missing else "Exports found") in message, message
    )
    tiffs = {name + ".tif" for name in NAMES if name != missing}
    expect(len(prompts) == 1 and created == {"renders"} | tiffs, "wrong export files")
    message, prompts, created = menu(job, "Export.lua")
    expect("Output exists" in message and not prompts and not created, "clobber not refused")

    paths, extra = {name: job.out / (name + ".tif") for name in NAMES}, []
    if missing:
        report = job.call("verify", job.run, stop=True)
        expect(
            report["missing"] == [missing + ".tif"] and not report["invalid"], "wrong report"
        )
        expect({row["id"] + ".tif" for row in report["files"]} == tiffs, "lost good outputs")
        retry = job.root / "retry"
        partial = snapshot(job.run)
        job.render([missing], [tone(job.inputs / (missing + ".RAF"))], dest=retry)
        expect(snapshot(job.run) == partial, "recovery changed the first batch")
        paths[missing], extra = retry / (missing + ".tif"), ["--supplement", retry]
    report = job.valid(3, *extra)
    flags = ("identical_pixels_different_settings", "same_settings_different_pixels")
    expect(not any(report[k] for k in flags + ("incomparable_repeats",)), "false pixel warning")
    same = job.call("compare", paths["base"], paths["repeat"])
    expect(same["identical"] and same["max_abs"] == 0, "repeat pixels differ")
    lift = job.call("compare", paths["base"], paths["brighter"])
    expect(lift["max_abs"] == lift["rms_code"] == 33, "wrong +0.50 EV difference")


def exercise(root: Path, skill: Path) -> None:
    """Run a complete and an interrupted batch under an empty temporary root."""
    # Resolve Windows short names and the macOS /var link, as the CLI does.
    root, skill = root.resolve(strict=True), skill.resolve(strict=True)
    for folder, missing in (("complete", None), ("interrupted É", "brighter")):
        (root / folder).mkdir()
        roundtrip(Job(root / folder, skill), missing)

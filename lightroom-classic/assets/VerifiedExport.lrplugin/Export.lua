-- Manually invoked. No listener, settings writes, import, reimport or external process.
local App = import "LrApplication"
local Dialogs = import "LrDialogs"
local Export = import "LrExportSession"
local Files = import "LrFileUtils"
local Path = import "LrPathUtils"
local Tasks = import "LrTasks"

local function plan(root, catalog)
    local text = assert(Files.readFile(Path.child(root, "selection.tsv")), "Missing selection.tsv")
    local lines = {}
    for line in text:gmatch("[^\r\n]+") do lines[#lines+1] = line end
    assert(lines[1] == "LRCLASSIC1" and lines[2] == catalog:getPath(), "Wrong catalog or plan")
    assert(#lines > 3 and tonumber(lines[3]) == #lines-3, "Invalid batch size")
    local jobs = {}
    for i=4,#lines do
        local row = {}
        for field in lines[i]:gmatch("[^\t]+") do row[#row+1] = field end
        local name = row[1]
        assert(#row == 8 and name:match("^[%w_-]+%.[%w]+$") and not jobs[name], "Invalid row")
        jobs[name] = row
    end
    return jobs, #lines-3, text
end

local function guard(catalog, inputs, rows, count)
    assert(App.activeCatalog():getPath() == catalog:getPath(), "Catalog changed")
    assert(catalog:getTargetPhoto(), "No active selection")
    local photos = catalog:getTargetPhotos()
    assert(#photos == count, "Select exactly the staged batch")
    local seen = {}
    for _,photo in ipairs(photos) do
        local file = photo:getRawMetadata("path")
        local name = Path.leafName(file)
        local row = rows[name]
        assert(row and not seen[name] and Path.parent(file) == inputs, "Unexpected photo")
        seen[name] = true
        assert(not photo:getRawMetadata("isVirtualCopy"), "Unexpected virtual copy")
        local sidecar = file:gsub("%.[^.]+$", ".xmp")
        assert(Files.exists(file) == "file" and Files.exists(sidecar) == "file",
               "Missing RAW or sidecar")
        local d = photo:getDevelopSettings()
        assert(tostring(d.ProcessVersion) == row[2] and d.CameraProfile == row[3] and
               d.WhiteBalance == row[4] and tonumber(d.Exposure2012) == tonumber(row[5]),
               name .. " has unexpected develop settings")
        local look = d.Look or {}
        assert(string.upper(look.UUID or "-") == row[6], name .. " has a different look")
        if row[6] ~= "-" then
            assert(tonumber(look.Amount or 1) == tonumber(row[7]), name .. " amount mismatch")
            local rgb = (look.Parameters or {}).RGBTable
            -- Some SDK versions omit this ID. Inspect exported XMP independently.
            assert(not rgb or string.upper(rgb) == row[8], name .. " table mismatch")
        else
            assert(not look.Name or look.Name == "", name .. " has an unidentified look")
        end
    end
    return photos
end

Tasks.startAsyncTask(function()
    local ok, err = Tasks.pcall(function()
        local c = App.activeCatalog()
        local target = assert(c:getTargetPhoto(), "Select a staged batch first")
        local inputs = Path.parent(target:getRawMetadata("path"))
        assert(Path.leafName(inputs) == "inputs", "Select the staged inputs folder")
        local root = Path.parent(inputs)
        local out = Path.child(root, "renders")
        local rows, count, text = plan(root, c)
        guard(c, inputs, rows, count)
        assert(not Files.exists(out), "Output exists. Do not retry into this run.")
        local answer = Dialogs.confirm("Export " .. count .. " full-size sRGB TIFFs?",
            c:getPath() .. "\n\n" .. out .. "\n\nLocal files include metadata. Check free space first.",
            "Export", "Cancel")
        if answer ~= "ok" then return end
        local _, _, current = plan(root, c)
        assert(text == current, "Plan changed")
        local photos = guard(c, inputs, rows, count)
        assert(not Files.exists(out), "Output exists")
        Files.createDirectory(out)
        assert(Files.exists(out) == "directory", "Could not create output folder")
        local session = Export {photosToExport=photos, exportSettings={
            LR_export_destinationType="specificFolder", LR_export_destinationPathPrefix=out,
            LR_export_useSubfolder=false, LR_collisionHandling="rename",
            LR_reimportExportedPhoto=false, LR_renamingTokensOn=false,
            LR_extensionCase="lowercase", LR_format="TIFF", LR_export_colorSpace="sRGB",
            LR_export_bitDepth=8, LR_tiff_bitDepth=8, LR_tiff_compressionMethod="compressionMethod_None",
            LR_size_doConstrain=false, LR_outputSharpeningOn=false, LR_useWatermark=false,
            LR_includeFaceTagsAsKeywords=false, LR_removeLocationMetadata=true,
            LR_metadata_exportMode="all", LR_minimizeEmbeddedMetadata=false,
            LR_export_postProcessing="doNothing"
        }}
        session:doExportOnCurrentTask()
        for name in pairs(rows) do
            local tif = name:gsub("%.[^.]+$", ".tif")
            assert(Files.exists(Path.child(out,tif)) == "file", "Missing export " .. tif)
        end
        guard(c, inputs, rows, count)
        Dialogs.message("Exports found", "Run lr.py verify before accepting these renders.", "info")
    end)
    if not ok then Dialogs.message("Export stopped", tostring(err):sub(1,400), "warning") end
end)

local App = import "LrApplication"
local Dialogs = import "LrDialogs"
local Path = import "LrPathUtils"
local Tasks = import "LrTasks"
Tasks.startAsyncTask(function()
    local ok, message = Tasks.pcall(function()
        local catalog = App.activeCatalog()
        local photo = catalog:getTargetPhoto()
        assert(photo and #catalog:getTargetPhotos() == 1, "Select exactly one photo.")
        local d = photo:getDevelopSettings()
        local look = d.Look or {}
        local function show(x) return tostring(x or "unreported") end
        return table.concat({
            "Catalog   " .. Path.leafName(catalog:getPath()),
            "Photo   " .. Path.leafName(photo:getRawMetadata("path")),
            "Virtual copy   " .. tostring(photo:getRawMetadata("isVirtualCopy")),
            "Process   " .. show(d.ProcessVersion),
            "Base   " .. show(d.CameraProfile),
            "White balance   " .. show(d.WhiteBalance),
            "Exposure   " .. show(d.Exposure2012),
            "Look UUID   " .. show(look.UUID),
            "Amount   " .. show(look.Amount),
            "RGB table   " .. show((look.Parameters or {}).RGBTable),
        }, "\n")
    end)
    Dialogs.message("Selected photo", tostring(message), ok and "info" or "warning")
end)

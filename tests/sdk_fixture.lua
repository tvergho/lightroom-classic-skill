-- Synthetic Lightroom SDK surface for the batch guard tests.
local fakes = {}
local sep = windows and '\\' or '/'
local root = windows and 'D:\\Photos\\Sample É' or '/tmp/Sample É'
local input = root..sep..'inputs'
local path = root..sep..'Test.lrcat'
local name = 'abc.RAF'
local manifest = 'LRCLASSIC1\n'..path..'\n1\nabc.RAF\t15.4\tAdobe Standard\tAs Shot\t0.25\tABC\t1\tFFF\n'
if windows then manifest=manifest:gsub('\n','\r\n') end
local files={[input..sep..name]='file',[input..sep..'abc.xmp']='file'}
local output=root..sep..'renders'
if test=='exists' then files[output]='directory' end
if test=='missing' then files[input..sep..'abc.xmp']=nil end
local props={ProcessVersion='15.4',WhiteBalance='As Shot',Exposure2012=0.25,CameraProfile='Adobe Standard',Look={UUID='ABC',Amount=1,Parameters={RGBTable='FFF'}}}
local p={}
function p:getRawMetadata(k)
 if k=='path' then return input..sep..name end
 return test=='virtual'
end
function p:getDevelopSettings() return props end
local c={}
function c:getPath() return test=='catalog' and 'other.lrcat' or path end
function c:getTargetPhoto() if test~='none' then return p end end
function c:getTargetPhotos() return test=='extra' and {p,p} or {p} end
fakes.LrApplication={activeCatalog=function()return c end}
fakes.LrTasks={pcall=pcall,startAsyncTask=function(fn)fn()end}
fakes.LrDialogs={confirm=function()
 if test=='drift' then props.Exposure2012=1 end
 if test=='switch' then manifest=manifest..'\n' end
 return test=='cancel' and 'cancel' or 'ok'
end,message=function(title,body,level) last=title..' '..body end}
fakes.LrFileUtils={exists=function(path)return files[path]end,createDirectory=function(path)
 assert(path==output)
 files[path]='directory'
 created=true end,readFile=function(path)assert(path==root..sep..'selection.tsv')return manifest end}
fakes.LrPathUtils={leafName=function(p)return p:match('([^/\\]+)$')end,parent=function(p)return p:match('^(.*)[/\\][^/\\]+$')end,child=function(p,n)return p..sep..n end}
fakes.LrExportSession=function(h)
 assert(h.photosToExport[1]==p and h.exportSettings.LR_export_destinationPathPrefix==output)
 return {doExportOnCurrentTask=function()
   exported=true
   if test~='partial' then files[output..sep..'abc.tif']='file' end
 end}
end
if test=='wronglook' then props.Look.UUID='BCD' end
if test=='wrongtable' then props.Look.Parameters.RGBTable='BCF' end
if test=='unreported' then props.Look.Parameters=nil end
function import(k)return assert(fakes[k])end

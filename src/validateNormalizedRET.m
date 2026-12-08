function report=validateNormalizedRET(measurement,folder)
% 实测请求及模拟返回协议验证。模拟返回仅用于检验软件。
root=fileparts(mfilename('fullpath'));
addpath(fullfile(root,'pixel_trace_v1_1'),'-begin');
if nargin<1,measurement=fullfile(fileparts(root),'inputs','MyData-3(1).xyz');end
if nargin<2,folder=tempname(root);end
data=wfReadSurfaceFile(measurement);
config=wfDistortionDefaults();
config.MirrorDiameter_mm=0;
config.Rotation_deg=90;
options=struct('NormalizedRET',true,'MaxPixels',200);
preview=wfPreparePixelTrace(data,config,fullfile(folder,'preview'),options);
assert(height(preview.Requests)==200&&width(preview.Requests)==7&&preview.IsSubset);
options.MaxPixels=Inf;
full=wfPreparePixelTrace(data,config,fullfile(folder,'full'),options);
assert(height(full.Requests)==nnz(data.Mask&isfinite(data.Height_nm))&&~full.IsSubset);
assert(isequaln(full.Data.Height_nm,data.Height_nm));
assert(all(abs(full.Requests.norm_x)<=1)&&all(abs(full.Requests.norm_y)<=1));
assert(full.Options.NormalizedRET && ~full.Config.RegistrationConfirmed);
fid=fopen(full.RequestFile,'r');
cleanup=onCleanup(@() fclose(fid));
header=sscanf(fgetl(fid),'%f');
first=sscanf(fgetl(fid),'%f');
assert(numel(header)==22&&header(1)==3&&header(3)==height(full.Requests)&&numel(first)==7);
clear cleanup

% 90 度逆时针旋转 + 相机 Y 翻转；独立模拟 RET 目标：
% 模型的相机轴范围 u=-20..20，v=-10..10，物理 RET=(-v,u)。
q=preview.Requests;
u=10*q.norm_y;
v=20*q.norm_x;
csv=makeNormalizedRETFixture(preview,[-20 20 -10 10],350,u,v);
out=wfImportPixelTraceForData(data,config,preview.SessionFile,csv,preview.Options);
assert(isequaln(out.Values_nm,data.Height_nm));
assert(out.Config.MirrorDiameter_mm==700);
assert(out.MappingReport.ConvergedCount==199);
assert(max(abs(out.PixelTraceRequests.target_u_mm-u))<1e-11);
assert(max(abs(out.PixelTraceRequests.target_v_mm-v))<1e-11);
assert(nnz(out.Mask)==199);
failed=sub2ind(size(data.Mask),q.OriginalRow(2),q.OriginalColumn(2));
assert(~out.Mask(failed)&&isnan(out.X_mm(failed)));
wfExportPixelTrace(out,fullfile(folder,'mock_export'));
manifest=jsondecode(fileread(fullfile(folder,'mock_export','metadata.json')));
assert(manifest.DAT.ReadbackVerified&&manifest.ZygoXYZ.ReadbackVerified);
assert(~manifest.CoordinateInterpolation && ~manifest.HeightInterpolation);

bad=readtable(csv);
bad.target_u_mm(1)=bad.target_u_mm(1)+.1;
writetable(bad,csv);
mustFail(@() wfImportPixelTrace(preview.SessionFile,csv),'Offner:PixelIdentity');
report=struct('Passed',true,'PreviewCount',height(q),'FullCount',height(full.Requests), ...
    'OriginalHeightPreserved',true,'VerifiedNoCalibrationInput',true, ...
    'MockResultAndDAT_XYZRoundTrip',true,'GraphicsValidated',false,'RealZemaxTraceValidated',false);
fid=fopen(fullfile(folder,'validation_report.json'),'w','n','UTF-8');
cleanup=onCleanup(@() fclose(fid));
fprintf(fid,'%s\n',jsonencode(report,PrettyPrint=true));
disp(report);
end

function mustFail(callback,id)
try
    callback();
catch errorInfo
    assert(strcmp(errorInfo.identifier,id),errorInfo.message);
    return
end
error('Test:MissingError','Expected %s',id);
end


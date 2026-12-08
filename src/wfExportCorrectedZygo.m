function report=wfExportCorrectedZygo(corrected,filename)
% 标准 XYZ/DAT 输出，共用同一网格和镜面配准；必须写出后重新读取验收。
[data,registration]=wfMakeZygoExportData(corrected);filename=char(filename);
sidecar=[filename '.json'];
if exist(filename,'file')||exist(filename,'dir')||exist(sidecar,'file')||exist(sidecar,'dir')
    error('Offner:ExportExists','标准数据或配套说明文件已存在，禁止覆盖。');
end
[~,~,extension]=fileparts(filename);
switch lower(extension)
    case '.dat'
        writer=wfWriteMetroPro(data,filename);loaded=wfReadMetroPro(filename);
        tolerance=writer.QuantizationBound_nm+max(1e-10,max(abs(data.Height_nm(data.Mask)))*1e-12);
    case '.xyz'
        writer=wfWriteZygoXYZ(data,filename);loaded=wfReadZygoXYZ(filename);
        tolerance=max(1e-10,max(abs(data.Height_nm(data.Mask)))*1e-12);
    otherwise,error('Wavefront:WriteExtension','标准导出请选择 .dat 或 .xyz。');
end
difference=loaded.Height_nm(data.Mask)-data.Height_nm(data.Mask);
if ~isequal(loaded.Mask,data.Mask)||~isequal(size(loaded.Mask),size(data.Mask))|| ...
        ~isequal(loaded.XCamera_px,data.XCamera_px)||~isequal(loaded.YCamera_px,data.YCamera_px)|| ...
        loaded.Meta.CameraResolution_m~=data.Meta.CameraResolution_m||any(abs(difference)>tolerance)
    error('Offner:WriteVerification','已写出文件，但重新读取验证失败，不应使用该输出。');
end
report=struct('Writer',writer,'Registration',registration, ...
    'ReadbackVerified',true,'ReadbackMaxAbs_nm',max(abs(difference)), ...
    'ReadbackRMS_nm',sqrt(mean(difference.^2)),'ValidCount',nnz(loaded.Mask), ...
    'ThirdPartyOpenVerified',false,'ProductionReady',false);
fid=fopen(sidecar,'w','n','UTF-8');if fid<0,error('Offner:Export','无法保存标准输出的镜面配准 JSON。');end
cleanup=onCleanup(@() fclose(fid));fprintf(fid,'%s',jsonencode(report));
end

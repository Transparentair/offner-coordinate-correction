function [data,registration]=wfMakeZygoExportData(corrected)
% Write trace results on a camera-aligned grid; keep an inverse to mirror XY.
scatterReport=[];
R=eye(2);cameraAligned=false;
if isfield(corrected,'OutputMode')&&strcmp(corrected.OutputMode,'coordinates')
    if isfield(corrected,'Irregular')&&all(isfield(corrected.Irregular,{'CameraX_px','CameraY_px'}))
        R=wfPixelTraceViewTransform(corrected);
        cameraAligned=true;
        gridXY=[corrected.X_mm(:),corrected.Y_mm(:)]*R;
        corrected.X_mm=reshape(gridXY(:,1),size(corrected.Mask));
        corrected.Y_mm=reshape(gridXY(:,2),size(corrected.Mask));
    end
    [corrected,scatterReport]=wfRasterizeOriginalPoints(corrected);
elseif ~isfield(corrected,'OutputMode')||~strcmp(corrected.OutputMode,'regular')
    error('Offner:OutputMode','Unsupported export mode.');
end
x=corrected.X_mm(:).';y=corrected.Y_mm(:).';Z=corrected.Values_nm;mask=corrected.Mask;
if numel(x)<2||numel(y)<2||~isequal(size(Z),[numel(y) numel(x)])||~isequal(size(mask),size(Z))
    error('Offner:ZygoGrid','标准格式输出要求至少 2×2 的规则镜面网格。');
end
s=corrected.Config.OutputStep_mm;
tolerance=max(1e-9,abs(s)*1e-9);
if ~isfinite(s)||s<=0||any(~isfinite([x y]))||any(abs(diff(x)-s)>tolerance)||any(abs(diff(y)-s)>tolerance)
    error('Offner:ZygoGrid','标准格式要求 X/Y 方向相同的正间距，不能用单一间距伪装非规则坐标。');
end
m=corrected.SourceMeta;
if m.WrappedFlag~=0,error('Wavefront:WriteWrapped','拒绝将未解包裹的数据导出为连接相位。');end
% DAT 的相位标记 2 不属于 Format 1；明确输出其支持的高分辨率 1。
m.PhaseResolutionTag=1;m.HeaderFormat=1;m.HeaderBytes=834;m.Magic=hex2dec('881B036F');
center=reshape(corrected.Config.MirrorCenter_mm,1,2)*R;radius=corrected.Config.MirrorDiameter_mm/2;
reference=[floor((center(1)-radius)/s)*s,ceil((center(2)+radius)/s)*s];
origin=round([(x(1)-reference(1))/s,(reference(2)-y(end))/s]);
camera=[ceil((center(1)+radius-reference(1))/s)+1,ceil((reference(2)-(center(2)-radius))/s)+1];
if any(origin<0|origin>32767)||any(camera>32767)
    error('Offner:ZygoGrid','标准像素原点或虚拟相机尺寸超出 int16 范围，请增大输出间距。');
end
m.PhaseOrigin=origin;m.PhaseWidth=numel(x);m.PhaseHeight=numel(y);m.CameraSize=camera;
m.PhaseBytes=4*numel(Z);m.CameraResolution_m=double(single(s*1e-3));
m.IntensityOrigin=[0 0];m.IntensityWidth=0;m.IntensityHeight=0;m.IntensityBuckets=0;
m.IntensityBytes=0;m.IntensityRange=0;m.SoftwareType=0;m.SoftwareVersion=[1 3 0];
m.SoftwareDate='Offner MATLAB export v1.3';m.Source=0;m.ObjectiveName='';
m.Comment='Offner corrected regular grid; see same-name JSON for mirror coordinates';
m.CountsPerFringe=32768;
pixelX=origin(1)+(0:numel(x)-1);pixelY=origin(2)+(0:numel(y)-1);
data=struct('Filename','','Meta',m,'RawHeader',uint8([]),'RawCounts',int32([]), ...
    'Height_nm',flipud(Z),'Mask',flipud(mask),'Intensity',[], ...
    'XCamera_px',pixelX,'YCamera_px',pixelY);
storedStep=m.CameraResolution_m*1e3;
registration=struct('Format','ZYGO regular-grid pixel-to-mirror registration', ...
    'GridReference_mm',reference,'PixelOrigin',origin,'CameraSize_px',camera, ...
    'CameraAligned',cameraAligned,'GridToMirrorRowMatrix',R.', ...
    'XEquation','GridX_mm = GridReference_mm(1) + PixelX * StoredStep_mm', ...
    'YEquation','GridY_mm = GridReference_mm(2) - PixelY * StoredStep_mm', ...
    'MirrorEquation','[MirrorX_mm, MirrorY_mm] = [GridX_mm, GridY_mm] * GridToMirrorRowMatrix', ...
    'RequestedStep_mm',s,'StoredStep_mm',storedStep, ...
    'LateralRoundingMax_mm',max([abs(reference(1)+pixelX*storedStep-x), ...
        abs(reference(2)-pixelY*storedStep-fliplr(y))]), ...
    'RowsFlippedFromCorrectedMatrix',true,'AdditionalSurfaceInterpolation',false, ...
    'GridSize',size(Z),'SourceFile',corrected.SourceFile,'CorrectionVersion',corrected.Version, ...
    'Config',corrected.Config,'MappingFile',corrected.Mapping.Filename,'Quantity',corrected.Quantity, ...
    'CreatedUTC',corrected.CreatedUTC,'ProductionReady',false);
if ~cameraAligned
    registration.MirrorReference_mm=reference;
    registration.XEquation='MirrorX_mm = MirrorReference_mm(1) + PixelX * StoredStep_mm';
    registration.YEquation='MirrorY_mm = MirrorReference_mm(2) - PixelY * StoredStep_mm';
end
if ~isempty(scatterReport)
    registration.ForwardMapping=scatterReport;
    registration.AdditionalSurfaceInterpolation=scatterReport.SurfaceInterpolated;
end
if isfield(corrected,'GridCells'),registration.MappingReport=corrected.MappingReport;end
end

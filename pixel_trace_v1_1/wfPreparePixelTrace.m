function job=wfPreparePixelTrace(data,c,directory,options)
% 每个真实有效像素生成一行请求；接收归一化坐标不冒充发射光瞳。
if nargin<4,options=struct;end
a=struct('MirrorSurface',6,'RETSurface',11,'WavelengthIndex',1, ...
    'StopSurface',6,'BaselineStep',1e-4, ...
    'Configuration',1,'Wavelength_um',.6328,'Field',[0 0],'ToleranceRET_mm',1e-7, ...
    'MaxIterations',20,'DifferenceStep',1e-5,'MaxPixels',Inf,'SeedMapping',[],'NormalizedRET',false, ...
    'GridStep_px',0,'GridTolerance_mm',0.005,'ForwardPupilDivisions',0);
fields=fieldnames(options);
if ~all(ismember(fields,fieldnames(a))),error('Offner:PixelOptions','未知选项。');end
for k=1:numel(fields),a.(fields{k})=options.(fields{k});end
for name={'MirrorSurface','RETSurface','StopSurface','WavelengthIndex','Configuration','MaxIterations'}
    validateattributes(a.(name{1}),{'numeric'},{'scalar','integer','positive','finite'});
end
if a.RETSurface<=a.MirrorSurface,error('Offner:PixelOptions','RET 必须位于主镜之后。');end
validateattributes(a.Field,{'numeric'},{'numel',2,'finite','>=',-1,'<=',1});
validateattributes(a.ToleranceRET_mm,{'numeric'},{'scalar','positive','finite'});
validateattributes(a.Wavelength_um,{'numeric'},{'scalar','positive','finite'});
validateattributes(a.BaselineStep,{'numeric'},{'scalar','finite','positive','<',.01});
validateattributes(a.DifferenceStep,{'numeric'},{'scalar','positive','finite','<',.01});
if ~(isscalar(a.MaxPixels)&&a.MaxPixels>=4&&(isinf(a.MaxPixels)||a.MaxPixels==fix(a.MaxPixels)))
    error('Offner:PixelOptions','MaxPixels 必须是至少 4 的整数或 Inf。');
end
validateattributes(a.NormalizedRET,{'logical'},{'scalar'});
validateattributes(a.GridStep_px,{'numeric'},{'scalar','integer','finite','nonnegative'});
validateattributes(a.GridTolerance_mm,{'numeric'},{'scalar','positive','finite'});
validateattributes(a.ForwardPupilDivisions,{'numeric'},{'scalar','integer','finite','nonnegative','<=',256});
forward=a.ForwardPupilDivisions>0;
if forward && (a.ForwardPupilDivisions<4 || ~a.NormalizedRET || a.GridStep_px~=0 || isfinite(a.MaxPixels))
    error('Offner:ForwardGrid','正向网格需要归一化 RET，网格每轴分为 4 至 256 个单元。');
end
if a.GridStep_px~=0 && (a.GridStep_px<4 || ~a.NormalizedRET || isfinite(a.MaxPixels))
    error('Offner:MappingGrid','网格追迹需要归一化 RET、至少 4 px 的网格间距和完整网格请求。');
end
if a.NormalizedRET
    validateattributes(c.MirrorDiameter_mm,{'numeric'},{'scalar','nonnegative','finite'});
    validateattributes(c.Rotation_deg,{'numeric'},{'scalar','real','finite'});
    validateattributes(c.FlipX,{'logical'},{'scalar'});
    validateattributes(c.FlipY,{'logical'},{'scalar'});
    if ~isempty(a.SeedMapping),error('Offner:PixelOptions','归一化 RET 请求由 Zemax 当前模型直接确定坐标。');end
else
    validateattributes(c.MirrorDiameter_mm,{'numeric'},{'scalar','positive','finite'});
end
validateattributes(c.MirrorCenter_mm,{'numeric'},{'numel',2,'finite'});
if ~isequal(size(data.Height_nm),size(data.Mask))|| ...
        ~isequal(size(data.Height_nm),[numel(data.YCamera_px),numel(data.XCamera_px)])
    error('Offner:PixelData','相机轴、掩膜和高度尺寸不符。');
end
[X,Y]=meshgrid(data.XCamera_px,data.YCamera_px);
idx=find(data.Mask&isfinite(data.Height_nm));
if numel(idx)<4,error('Offner:PixelData','有效像素不足。');end
P=[X(idx) Y(idx)];lo=min(P);hi=max(P);half=(hi-lo)/2;
if any(half<=0),error('Offner:PixelData','有效瞳退化。');end
% 归一化范围从全部有效像素计算；抽查时也不改变尺度。
normP=(P-(lo+hi)/2)./half;
if a.NormalizedRET
    c.CenterCamera_px=(lo+hi)/2;
    c.PixelPitch_mm=[NaN NaN];
    c.TranslationRET_mm=[NaN NaN];
    c.RegistrationConfirmed=false;
    c.Evidence='假定相机和 RET 归一化位置对应，忽略干涉仪内部畸变。';
    U=zeros(size(normP));seed=U;
else
    U=wfRegisterCoordinates(P,c);
    seed=zeros(size(U));
end
if ~isempty(a.SeedMapping)
    m=a.SeedMapping;t=m.Table;
    required={'px','py','wavelength_index','configuration','mirror_surface'};
    if ~all(ismember(required,t.Properties.VariableNames))||m.RET_surface~=a.RETSurface|| ...
            any(t.mirror_surface~=a.MirrorSurface)||any(t.wavelength_index~=a.WavelengthIndex)|| ...
            any(t.configuration~=a.Configuration)
        error('Offner:PixelState','种子映射的面号、波长或配置与请求不符。');
    end
    keep=m.Valid&all(isfinite([m.RET_mm t.px t.py]),2);
    D=[ones(nnz(keep),1) m.RET_mm(keep,:)];
    if rank(D)<3,error('Offner:PixelState','种子映射退化。');end
    B=D\[t.px(keep) t.py(keep)];seed=[ones(size(U,1),1) U]*B;
end
% 种子只影响迭代起点；最终位置必须来自收敛后的真实追迹。
seed=seed./max(1,vecnorm(seed,2,2)/.98);
chosen=1:numel(idx);
if a.GridStep_px>0
    [selected,cells]=wfPrepareMappingGrid(data.Mask&isfinite(data.Height_nm),a.GridStep_px);
    chosen=find(selected(idx));
elseif isfinite(a.MaxPixels)&&numel(idx)>a.MaxPixels
    chosen=unique(round(linspace(1,numel(idx),a.MaxPixels)));
end
idx=idx(chosen);P=P(chosen,:);U=U(chosen,:);normP=normP(chosen,:);seed=seed(chosen,:);
[row,col]=ind2sub(size(X),idx);n=numel(idx);
requests=table((1:n)',row,col,P(:,1),P(:,2),normP(:,1),normP(:,2),U(:,1),U(:,2), ...
    seed(:,1),seed(:,2),'VariableNames',{'RequestID','OriginalRow','OriginalColumn', ...
    'camera_x_px','camera_y_px','norm_x','norm_y','target_u_mm','target_v_mm','seed_px','seed_py'});
if a.NormalizedRET,requests=requests(:,1:7);end
requestName='pixel_requests.txt';
if forward
    requests=wfForwardPupilRequests(a.ForwardPupilDivisions);
    n=height(requests);
    requestName='forward_grid_requests.txt';
end
directory=char(directory);
if isfolder(directory)||isfile(directory),error('Offner:ExportExists','请求目录已存在，禁止覆盖。');end
[ok,msg]=mkdir(directory);if ~ok,error('Offner:PixelWrite','%s',msg);end
[~,attributes]=fileattrib(directory);directory=attributes.Name; %#ok<FILEATTRIB> 兼容旧 MATLAB 的绝对路径解析
c.OutputMode='coordinates';
previousRNG=rng;restoreRNG=onCleanup(@() rng(previousRNG));
rng('shuffle');jobID=randi(2^31-1);clear restoreRNG
job=struct('Version','OffnerPixelTrace-1.1','JobID',jobID, ...
    'Data',data,'Config',c,'Options',rmfield(a,'SeedMapping'),'Requests',requests, ...
    'CameraBounds_px',[lo;hi],'FullValidPixelCount',nnz(data.Mask&isfinite(data.Height_nm)), ...
    'IsSubset',n<nnz(data.Mask&isfinite(data.Height_nm)), ...
    'SessionFile',fullfile(directory,'pixel_trace_session.mat'), ...
    'RequestFile',fullfile(directory,requestName));
if a.GridStep_px>0,job.MappingGridCells=cells;end
fid=fopen(job.RequestFile,'w','n','UTF-8');
if fid<0,error('Offner:PixelWrite','无法写请求文件。');end
cleanup=onCleanup(@() fclose(fid));
header=[2 job.JobID n a.MirrorSurface a.RETSurface a.WavelengthIndex a.Configuration ...
    a.Field(:)' a.ToleranceRET_mm a.MaxIterations a.DifferenceStep a.Wavelength_um a.StopSurface a.BaselineStep];
if a.NormalizedRET
    header(1)=3;
    header=[header c.MirrorDiameter_mm/2 reshape(c.MirrorCenter_mm,1,2), ...
        cosd(c.Rotation_deg) sind(c.Rotation_deg) 1-2*c.FlipX 1-2*c.FlipY];
end
if forward,header(1)=4;end
fprintf(fid,[repmat('%.17g ',1,numel(header)-1) '%.17g\n'],header);
fprintf(fid,[repmat('%.17g ',1,width(requests)-1) '%.17g\n'],table2array(requests).');
clear cleanup
save(job.SessionFile,'job','-v7.3');
fprintf('逐像素请求：%d / %d；抽查=%d\n%s\n',n,job.FullValidPixelCount,job.IsSubset,job.RequestFile);
end


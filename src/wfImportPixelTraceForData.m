function corrected=wfImportPixelTraceForData(data,c,sessionFile,resultFile,options)
% GUI 绑定：只接受当前测量、当前配准及当前光学参数对应的追迹任务。
if isempty(data),error('Offner:NoData','请先在主程序载入测量数据。');end
s=load(sessionFile,'job');job=s.job;
if nargin>=5&&isfield(options,'ForwardPupilDivisions')&&options.ForwardPupilDivisions>0 && ...
        ~(isfield(job.Options,'ForwardPupilDivisions')&&job.Options.ForwardPupilDivisions>0)
    if job.IsSubset&&~isfield(job,'MappingGridCells')
        error('Offner:GridPreview','所选结果来自 %d 点预览。请选择 forward_grid_requests.txt.results.csv。',height(job.Requests));
    end
    error('Offner:GridTask','所选结果属于其他追迹方式。正向映射网格请选择 forward_grid_requests.txt.results.csv。');
end
keys={'Height_nm','Mask','XCamera_px','YCamera_px','Meta'};
for k=1:numel(keys)
    name=keys{k};
    if ~isfield(data,name)||~isequaln(data.(name),job.Data.(name))
        error('Offner:PixelCurrentData','追迹会话不属于当前测量数据；请重新载入对应测量文件。');
    end
end
fields={'Rotation_deg','FlipX','FlipY','MirrorDiameter_mm','MirrorCenter_mm'};
if isfield(job.Options,'NormalizedRET')&&job.Options.NormalizedRET
    if nargin>=5&&(~isfield(options,'NormalizedRET')||~options.NormalizedRET)
        error('Offner:PixelCurrentOptions','当前任务需要归一化 RET 模式。');
    end
else
    if nargin>=5&&isfield(options,'NormalizedRET')&&options.NormalizedRET
        error('Offner:PixelCurrentOptions','请从当前界面重新生成归一化 RET 任务。');
    end
    wfRegisterCoordinates(c.CenterCamera_px,c);
    fields=[fields {'PixelPitch_mm','CenterCamera_px','TranslationRET_mm'}];
end
for k=1:numel(fields)
    if ~isequaln(c.(fields{k}),job.Config.(fields{k}))
        error('Offner:PixelCurrentCalibration','当前配准/口径与请求会话不一致；请恢复原参数或重新生成请求。');
    end
end
if nargin>=5
    fields={'MirrorSurface','RETSurface','StopSurface','WavelengthIndex','Wavelength_um', ...
        'Configuration','Field','ToleranceRET_mm','MaxIterations','DifferenceStep','BaselineStep'};
    for k=1:numel(fields)
        if ~isequaln(options.(fields{k}),job.Options.(fields{k}))
            error('Offner:PixelCurrentOptions','当前追迹参数与请求会话不一致：%s。',fields{k});
        end
    end
end
corrected=wfImportPixelTrace(sessionFile,resultFile);
corrected.Config.OutputStep_mm=c.OutputStep_mm;
if isfield(c,'OutputSampling'),corrected.Config.OutputSampling=c.OutputSampling;end
corrected.Config.OutputMode='coordinates';
end


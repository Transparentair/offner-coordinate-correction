function wfExportPixelTrace(corrected,directory)
% 专用导出，不把直接追迹误记为三角网格插值。
if ~strcmp(corrected.Version,'OffnerPixelTrace-1.1'),error('Offner:PixelSchema','仅支持逐像素直接追迹 1.1。');end
if ~any(corrected.Mask(:)),error('Offner:PixelEmpty','没有成功且在主镜内的点，请先审查追迹状态。');end
if isfolder(directory)||isfile(directory),error('Offner:ExportExists','禁止覆盖输出目录。');end
[ok,msg]=mkdir(directory);if ~ok,error('Offner:PixelWrite','%s',msg);end
save(fullfile(directory,'corrected_surface.mat'),'corrected','-v7.3');
wfExportCorrectedXYZ(corrected,fullfile(directory,'corrected_points_mm.xyz'));
wfWriteExactCSV(corrected.X_mm,fullfile(directory,'X_mm.csv'));
wfWriteExactCSV(corrected.Y_mm,fullfile(directory,'Y_mm.csv'));
wfWriteExactCSV(corrected.Values_nm,fullfile(directory,'values_nm.csv'));
wfWriteExactCSV(uint8(corrected.Mask),fullfile(directory,'valid_mask.csv'));
q=corrected.PixelTraceRequests;
idx=sub2ind(size(corrected.Mask),q.OriginalRow,q.OriginalColumn);
t=[table2array(q),corrected.X_mm(idx),corrected.Y_mm(idx),corrected.Values_nm(idx),double(corrected.Mask(idx))];
names=[q.Properties.VariableNames,{'mirror_x_mm','mirror_y_mm','Value_nm','Accepted'}];
wfWriteExactCSV(t,fullfile(directory,'mapped_original_points.csv'),names);
r=corrected.Mapping.Table;
wfWriteExactCSV(table2array(r),fullfile(directory,'direct_trace_results.csv'),r.Properties.VariableNames);
diagnostics=corrected.Diagnostics;
radial=diagnostics.RadialTable;
wfWriteExactCSV(table2array(radial),fullfile(directory,'radial_distortion.csv'),radial.Properties.VariableNames);
pixels=diagnostics.PixelTable;
pixels.Accepted=double(corrected.Mask(idx));
wfWriteExactCSV(table2array(pixels),fullfile(directory,'pixel_displacement.csv'),pixels.Properties.VariableNames);
reference=diagnostics.Reference;
wfWriteExactCSV(table2array(reference),fullfile(directory,'near_axis_and_radial_reference.csv'),reference.Properties.VariableNames);
baseline=rmfield(diagnostics,{'Reference','RadialTable','PixelTable'});
manifest=struct('Version',corrected.Version,'JobID',corrected.PixelTraceJobID, ...
    'Report',corrected.MappingReport,'Config',corrected.Config,'SourceFile',corrected.SourceFile, ...
    'CoordinateInterpolation',false,'HeightInterpolation',false, ...
    'MaskPolicy','Apply valid_mask even though original values are retained outside it', ...
    'ProductionReady',false,'Baseline',baseline,'StopSurface',r.stop_surface(1));
step=corrected.Config.OutputStep_mm;
if isscalar(step)&&isfinite(step)&&step>0
    manifest.DAT=wfExportCorrectedZygo(corrected,fullfile(directory,'corrected_surface.dat'));
    manifest.ZygoXYZ=wfExportCorrectedZygo(corrected,fullfile(directory,'corrected_surface.xyz'));
else
    manifest.StandardExport='Skipped: set positive finite OutputStep_mm';
end
fid=fopen(fullfile(directory,'metadata.json'),'w','n','UTF-8');
if fid<0,error('Offner:PixelWrite','无法写清单。');end
cleanup=onCleanup(@() fclose(fid));fprintf(fid,'%s',jsonencode(manifest));
wfWritePixelDiagnosticReport(corrected,directory);
end


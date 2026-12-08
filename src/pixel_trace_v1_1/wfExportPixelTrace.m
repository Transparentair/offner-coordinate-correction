function wfExportPixelTrace(corrected,directory)
% 保留直接追迹、网格反算坐标和标准格式落格的来源信息。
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
if isfield(corrected,'GridCells')
    cells=corrected.GridCells;
    writetable(cells,fullfile(directory,'mapping_grid_checks.csv'));
    wfWriteExactCSV(uint8(corrected.DirectTraceMask),fullfile(directory,'direct_trace_mask.csv'));
end
q=corrected.PixelTraceRequests;
idx=sub2ind(size(corrected.Mask),q.OriginalRow,q.OriginalColumn);
t=[table2array(q),corrected.X_mm(idx),corrected.Y_mm(idx),corrected.Values_nm(idx),double(corrected.Mask(idx))];
names=[q.Properties.VariableNames,{'mirror_x_mm','mirror_y_mm','Value_nm','Accepted'}];
r=corrected.Mapping.Table;
traceName='direct_trace_results.csv';
if isfield(corrected.MappingReport,'GridDivisions')
    traceName='forward_trace_results.csv';
    id=find(corrected.Mask);[row,col]=ind2sub(size(corrected.Mask),id);
    ir=corrected.Irregular;
    points=[row col ir.CameraX_px(id) ir.CameraY_px(id) ir.RET_U_mm(id) ir.RET_V_mm(id) corrected.X_mm(id) corrected.Y_mm(id) corrected.Values_nm(id)];
    wfWriteExactCSV(points,fullfile(directory,'mapped_original_points.csv'), ...
        {'OriginalRow','OriginalColumn','camera_x_px','camera_y_px','target_u_mm','target_v_mm','mirror_x_mm','mirror_y_mm','Value_nm'});
else
    wfWriteExactCSV(t,fullfile(directory,'mapped_original_points.csv'),names);
end
wfWriteExactCSV(table2array(r),fullfile(directory,traceName),r.Properties.VariableNames);
diagnostics=corrected.Diagnostics;
radial=diagnostics.RadialTable;
wfWriteExactCSV(table2array(radial),fullfile(directory,'radial_distortion.csv'),radial.Properties.VariableNames);
pixels=diagnostics.PixelTable;
displacementName='pixel_displacement.csv';
if isfield(corrected.MappingReport,'GridDivisions')
    displacementName='forward_sample_displacement.csv';
else
    pixels.Accepted=double(corrected.Mask(idx));
end
wfWriteExactCSV(table2array(pixels),fullfile(directory,displacementName),pixels.Properties.VariableNames);
reference=diagnostics.Reference;
wfWriteExactCSV(table2array(reference),fullfile(directory,'near_axis_and_radial_reference.csv'),reference.Properties.VariableNames);
baseline=rmfield(diagnostics,{'Reference','RadialTable','PixelTable'});
manifest=struct('Version',corrected.Version,'JobID',corrected.PixelTraceJobID, ...
    'Report',corrected.MappingReport,'Config',corrected.Config,'SourceFile',corrected.SourceFile, ...
    'CoordinateInterpolation',corrected.MappingReport.CoordinateInterpolation,'HeightInterpolation',false, ...
    'MaskPolicy','Apply valid_mask even though original values are retained outside it', ...
    'ProductionReady',false,'Baseline',baseline,'StopSurface',r.stop_surface(1));
step=corrected.Config.OutputStep_mm;
if isscalar(step)&&isfinite(step)&&step>0
    manifest.DAT=wfExportCorrectedZygo(corrected,fullfile(directory,'corrected_surface.dat'));
    manifest.ZygoXYZ=wfExportCorrectedZygo(corrected,fullfile(directory,'corrected_surface.xyz'));
    manifest.StandardGridHeightInterpolation=manifest.DAT.Registration.AdditionalSurfaceInterpolation;
else
    manifest.StandardExport='Skipped: set positive finite OutputStep_mm';
end
fid=fopen(fullfile(directory,'metadata.json'),'w','n','UTF-8');
if fid<0,error('Offner:PixelWrite','无法写清单。');end
cleanup=onCleanup(@() fclose(fid));fprintf(fid,'%s',jsonencode(manifest));
wfWritePixelDiagnosticReport(corrected,directory);
end


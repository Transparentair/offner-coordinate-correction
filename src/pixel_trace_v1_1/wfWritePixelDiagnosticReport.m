function wfWritePixelDiagnosticReport(corrected,directory)
% 报告只给出定义明确的量，不把模型非线性当作定位误差。
d=corrected.Diagnostics;A=d.RETtoMirrorLinear;r=corrected.MappingReport;
fid=fopen(fullfile(directory,'diagnostic_report.md'),'w','n','UTF-8');
if fid<0,error('Offner:PixelWrite','无法写诊断报告。');end
cleanup=onCleanup(@() fclose(fid));
fprintf(fid,'# 逐像素直接追迹 1.1 诊断\n\n');
fprintf(fid,'任务 %d；光阑面 %d；主镜面 %d；RET 面 %d。\n\n', ...
    corrected.PixelTraceJobID,corrected.Mapping.Table.stop_surface(1), ...
    corrected.Mapping.Table.mirror_surface(1),corrected.Mapping.Table.ret_surface(1));
fprintf(fid,'请求 %d，收敛 %d，失败 %d，主镜口径内接受 %d；抽查任务=%d。\n\n', ...
    r.RequestCount,r.ConvergedCount,r.FailedCount,r.AcceptedCount,r.IsSubset);
if isfield(r,'GridDivisions')
    fprintf(fid,'正向发射瞳网格 %d 分划；单元通过 %d/%d；像素覆盖 %.2f%%。\n\n', ...
        r.GridDivisions,r.PassedGridCells,r.GridCells,100*r.Coverage);
    fprintf(fid,'阈值 %.6g μm；通过单元最大校验差 %.6g μm。详见 mapping_grid_checks.csv。\n\n', ...
        1000*r.GridTolerance_mm,1000*r.MaxPassedCheckError_mm);
elseif isfield(r,'GridCells')
    fprintf(fid,'网格间距 %d px；单元通过 %d/%d；直接 %d，插值 %d，覆盖 %.2f%%。\n\n', ...
        r.GridStep_px,r.PassedGridCells,r.GridCells,r.DirectAcceptedCount,r.InterpolatedCount,100*r.Coverage);
    fprintf(fid,'四个独立校验点的阈值 %.6g μm；通过单元的最大实测校验误差 %.6g μm。详见 mapping_grid_checks.csv。\n\n', ...
        1000*r.GridTolerance_mm,1000*r.MaxPassedCheckError_mm);
    fprintf(fid,'校验结果适用于被抽查位置。像素高度取自原始测量，未作插值。\n\n');
end
fprintf(fid,'## 近轴线性基准\n\n');
fprintf(fid,'由固定视场、发射光瞳中心附近的正负 X/Y 光线中心差分得到，使用步长 %.9g；与两倍步长的矩阵相对差 %.9g。\n\n', ...
    d.UsedStep,d.StepSensitivityRelative);
fprintf(fid,'RET 中心 (%.12g, %.12g) mm；主镜中心 (%.12g, %.12g) mm。\n\n',d.CenterRET_mm,d.CenterMirror_mm);
fprintf(fid,'    M_linear = M_center + A * (RET - RET_center)\n    A = [%.12g %.12g; %.12g %.12g]\n\n',A(1,1),A(1,2),A(2,1),A(2,2));
fprintf(fid,'成功追迹像素相对基准的二维位移 RMS %.9g mm，最大 %.9g mm。\n\n',d.NonlinearRMS_mm,d.NonlinearMax_mm);
fprintf(fid,'这些量表示模型非线性，不是校正后位置误差；统计包含成功但落在配置主镜口径外的点，最终输出另按 Accepted 筛选。\n\n');
fprintf(fid,'## 径向检查\n\n');
fprintf(fid,'四方位各 101 点，+Px/+Py/-Px/-Py 完整有效且半径严格单调的标志为 [%d %d %d %d]。\n\n',d.FourFansMonotonic);
fprintf(fid,'四条曲线不足以认证完整轴对称；本版保持二维逐像素追迹，不自动切换成径向查表。\n\n');
fprintf(fid,'径向表、逐像素位移与原始参考分别见 radial_distortion.csv、pixel_displacement.csv、near_axis_and_radial_reference.csv。\n\n');
fprintf(fid,'全部物理 XY 为各表面的局部投影坐标，长度为 mm，半径不会乘二作为直径。像素归一化仍需相机—RET 配准；原高度保留，标准 DAT/XYZ 的位置取整与碰撞另见其 JSON。\n');
end


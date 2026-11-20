function wfExport(data, result, outputDirectory, includeGraphics)
%WFEXPORT Export to a NEW directory; refuse overwriting existing files.
% Set includeGraphics=false for numerical validation on a graphics-less host.
if nargin < 4, includeGraphics = true; end
if exist(outputDirectory,'file') || exist(outputDirectory,'dir')
    error('Wavefront:ExportExists','Output path already exists; choose a new directory.');
end
[ok,message] = mkdir(outputDirectory);
if ~ok, error('Wavefront:ExportDirectory','%s',message); end
save(fullfile(outputDirectory,'wavefront_result.mat'),'data','result','-v7');
maps = {'Original_nm','Processed_nm','Fitted_nm','Residual_nm','Removed_nm'};
extraMaps={'BeforeRemoval_nm','AfterRemoval_nm','Difference_nm', ...
    'AfterRemovalFitted_nm','AfterRemovalResidual_nm','Displayed_nm'};
for k=1:numel(extraMaps)
    if isfield(result,extraMaps{k}), maps{end+1}=extraMaps{k}; end %#ok<AGROW>
end
for k = 1:numel(maps)
    writematrix(result.(maps{k}),fullfile(outputDirectory,[maps{k} '.csv']));
end
writematrix(uint8(result.Mask),fullfile(outputDirectory,'valid_mask.csv'));
if isfield(result.Options,'EvaluationMask')&&~isempty(result.Options.EvaluationMask)
    writematrix(uint8(result.Options.EvaluationMask),fullfile(outputDirectory,'user_mask.csv'));
end
writetable(result.Coefficients,fullfile(outputDirectory,'zernike_coefficients.csv'));
[X,Y] = meshgrid(result.X,result.Y);
writematrix(X,fullfile(outputDirectory,['X_' result.AxisUnit '.csv']));
writematrix(Y,fullfile(outputDirectory,['Y_' result.AxisUnit '.csv']));
summary = struct('InputFile',data.Filename,'Metadata',data.Meta, ...
    'Options',result.Options,'Quantity',result.QuantityLabel, ...
    'Pupil',result.Pupil,'PupilSource',result.PupilSource, ...
    'Statistics',result.Statistics,'FitCondition',result.FitCondition, ...
    'Unwrap',result.Unwrap,'MatrixOrder','camera rows top to bottom; NaN invalid');
shown=result.Processed_nm; displayName='processed'; shownResidual=result.Residual_nm;
if isfield(result,'Displayed_nm'), shown=result.Displayed_nm; displayName=result.DisplayedSurface; end
summary.removedZernikeIdx=[];
summary.RequestedRemovalIdx=[];
summary.SkippedRemovalIdx=[];
summary.GeometricRemovalPerformed=false;
summary.RemovalPolicy='Power has priority; skip geometric Noll Z4 when Options.RemoveDefocus is true';
summary.Normalization='Standard Noll mapping; unit-disk RMS normalization; legacy Sequence retained';
mode='selected';if isfield(result.Options,'PupilNormalization'),mode=result.Options.PupilNormalization;end
summary.NormalizationPupil=struct('Mode',mode,'CenterX_CenterY_Radius_pixel',result.Pupil, ...
    'Meaning','Fitting reference circle; distinct from selected samples');
if isfield(result,'EvaluationPupil'),summary.EvaluationPupil=result.EvaluationPupil;end
summary.CalculationUnit='nm';
summary.Wavelength_nm=result.Options.Wavelength_nm;
summary.MetricUnits='nm and lambda; waves = nm / Wavelength_nm';
evaluationPupil=result.Pupil;
if isfield(result,'EvaluationPupil'),evaluationPupil=result.EvaluationPupil;end
summary.EvaluationDiameter_px=[];
summary.EvaluationDiameter_mm=[];
if ~isempty(evaluationPupil)
    summary.EvaluationDiameter_px=2*evaluationPupil(3);
    if isfinite(result.Options.PixelSize_mm) && result.Options.PixelSize_mm>0
        summary.EvaluationDiameter_mm=2*evaluationPupil(3)*result.Options.PixelSize_mm;
    end
end
summary.NormalizationPupil.Diameter_pixel=2*result.Pupil(3);
summary.NormalizationPupil.Diameter_mm=[];
if isfinite(result.Options.PixelSize_mm)&&result.Options.PixelSize_mm>0
    summary.NormalizationPupil.Diameter_mm=2*result.Pupil(3)*result.Options.PixelSize_mm;
end
if isfield(result,'removedZernikeIdx')
    summary.removedZernikeIdx=result.removedZernikeIdx;
    summary.RequestedRemovalIdx=result.removedZernikeIdx; % Legacy result fallback
    summary.GeometricRemovalPerformed=~isempty(result.removedZernikeIdx);
    if isfield(result,'RequestedRemovalIdx'),summary.RequestedRemovalIdx=result.RequestedRemovalIdx;end
    if isfield(result,'SkippedRemovalIdx'),summary.SkippedRemovalIdx=result.SkippedRemovalIdx;end
    summary.Normalization=result.RemovalConvention;
    if ismember(displayName,{'after','剔除后'}), shownResidual=result.AfterRemovalResidual_nm; end
    if strcmp(displayName,'差值（前-后）'), shownResidual=result.Difference_nm; shownResidual(result.Mask)=0; end
end
summary.DisplayedSurface=displayName;
summary.DisplayedStatistics=wfSurfaceStats(shown,result.Options.Wavelength_nm);
summary.ResultsModule=wfResultsModule(result,shown,displayName);
summary.CustomMask=struct('Active',false);
if isfield(result,'CustomMask'),summary.CustomMask=result.CustomMask;end
if isfield(result.Options,'EvaluationMask')&&~isempty(result.Options.EvaluationMask)
    summary.CustomMask.Active=true;
    summary.CustomMask.StoredAs='user_mask.csv; MAT result.Options.EvaluationMask';
    summary.Options=rmfield(summary.Options,'EvaluationMask');
end
fid = fopen(fullfile(outputDirectory,'summary.json'),'w','n','UTF-8');
if fid < 0, error('Wavefront:ExportWrite','Cannot write summary.'); end
c = onCleanup(@() fclose(fid)); %#ok<NASGU>
fprintf(fid,'%s',jsonencode(summary)); clear c
if ~includeGraphics, return; end
fig = figure('Visible','off','Color','w','Position',[100 100 1100 850]);
closeFigure = onCleanup(@() close(fig)); %#ok<NASGU>
ax = subplot(2,2,1,'Parent',fig);
wfPlotMap(ax,result,shown,[result.QuantityLabel ' ' displayName ' (nm)']);
ax = subplot(2,2,2,'Parent',fig);
step = max(1,ceil(max(size(result.Processed_nm))/160));
idsY = 1:step:numel(result.Y); idsX = 1:step:numel(result.X);
[xx,yy] = meshgrid(result.X(idsX),result.Y(idsY));
surf(ax,xx,yy,shown(idsY,idsX),'EdgeColor','none');
view(ax,35,30); axis(ax,'tight'); colorbar(ax); zlabel(ax,'nm');
xlabel(ax,['X (' result.AxisUnit ')']); ylabel(ax,['Y (' result.AxisUnit ')']);
s=summary.DisplayedStatistics;
title(ax,wfMetricTitle(['3D ' displayName ' (display decimated only)'],s), ...
    'Interpreter','none','FontSize',11);
ax = subplot(2,2,3,'Parent',fig);
wfPlotMap(ax,result,shownResidual,'Zernike-fit residual (nm)');
ax = subplot(2,2,4,'Parent',fig);
coefficients=result.Coefficients.Processed_nm;
if isfield(result,'removedZernikeIdx')
    if ismember(displayName,{'after','剔除后'}), coefficients=result.Coefficients.AfterRemovalCoefficient_nm; end
    if strcmp(displayName,'差值（前-后）'), coefficients=result.Coefficients.GeometricRemoved_nm; end
end
bar(ax,result.Coefficients.Sequence,coefficients);
xlabel(ax,'Sequence (n ascending, m=-n:2:n)'); ylabel(ax,'Coefficient (nm)');
title(ax,sprintf('Zernike radial order %d',result.Options.RadialOrder)); grid(ax,'on');
if exist('exportgraphics','file')
    exportgraphics(fig,fullfile(outputDirectory,'overview.png'),'Resolution',160);
else
    print(fig,fullfile(outputDirectory,'overview.png'),'-dpng','-r160');
end
end

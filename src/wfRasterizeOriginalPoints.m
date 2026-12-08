function [grid,report]=wfRasterizeOriginalPoints(corrected)
% Forward rounding with optional interpolation of supported empty cells.
s=corrected.Config.OutputStep_mm;
validateattributes(s,{'numeric'},{'scalar','finite','positive'});
valid=corrected.Mask & isfinite(corrected.Values_nm) & isfinite(corrected.X_mm) & isfinite(corrected.Y_mm);
idx=find(valid);if isempty(idx),error('Offner:NoOverlap','没有有效坐标样点。');end
x=corrected.X_mm(idx);y=corrected.Y_mm(idx);
qx=round(x/s);qy=round(y/s);
lo=[min(qx) min(qy)];hi=[max(qx) max(qy)];
n=hi-lo+1;n=max(n,2);
if any(~isfinite(n))||prod(n)>5e6||any(n>32767)
    error('Offner:OutputGrid','输出网格超过限制，请增大输出间距。');
end
col=qx-lo(1)+1;row=qy-lo(2)+1;
target=sub2ind([n(2) n(1)],row,col);
distance=hypot(qx*s-x,qy*s-y);
% Sort by destination, distance, then original MATLAB linear index.
order=sortrows([target distance idx],[1 2 3]);
keep=[true;diff(order(:,1))~=0];chosen=order(keep,:);
Z=nan(n(2),n(1));mask=false(size(Z));
Z(chosen(:,1))=corrected.Values_nm(chosen(:,3));mask(chosen(:,1))=true;
counts=accumarray(target,1,[numel(Z) 1]);
report=struct('Method','Forward pixel rounding; nearest-center source wins; original linear index breaks ties', ...
    'InputMappedCount',numel(idx),'RetainedCount',size(chosen,1), ...
    'CollisionPixelCount',nnz(counts>1),'DiscardedCollisionCount',numel(idx)-size(chosen,1), ...
    'EmptyPixelCount',nnz(~mask),'AllPointsRoundingMax_mm',max(distance), ...
    'RetainedRoundingMax_mm',max(chosen(:,2)),'RetainedRoundingRMS_mm',sqrt(mean(chosen(:,2).^2)), ...
    'SurfaceInterpolated',false,'HeightValuesChangedBeforeEncoding',false, ...
    'SourceMatrixSize',size(corrected.Values_nm), ...
    'TargetLinearIndex',chosen(:,1),'OriginalLinearIndex',chosen(:,3));
grid=corrected;grid.X_mm=(lo(1)+(0:n(1)-1))*s;grid.Y_mm=(lo(2)+(0:n(2)-1))*s;
grid.Values_nm=Z;grid.Mask=mask;
if isfield(corrected.Config,'OutputSampling')&&strcmp(corrected.Config.OutputSampling,'continuous')
    [grid,filled]=wfFillSupportedGridGaps(grid,corrected,valid);
    report.Method='Forward rounding with local linear sampling of supported empty cells';
    report.SurfaceInterpolated=~isempty(filled);
    report.ExistingGridValuesPreserved=true;
    report.InterpolatedPixelCount=numel(filled);
    report.InterpolatedTargetLinearIndex=filled;
    report.EmptyPixelCount=nnz(~grid.Mask);
    report.ValidPixelCount=nnz(grid.Mask);
    report.InterpolationMaskPolicy='Only empty target pixels inside a triangle of a fully valid 2-by-2 camera cell';
end
end

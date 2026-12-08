function out=wfApplyMappingGrid(out,job,requested)
% Estimate mirror XY on the original camera grid; preserve all measured heights.
cells=job.MappingGridCells;
limit=job.Options.GridTolerance_mm;
sz=size(out.Mask);
direct=out.Mask;
valid=job.Data.Mask&isfinite(job.Data.Height_nm);
traceX=out.X_mm;traceY=out.Y_mm;
maxError=nan(size(cells,1),1);
rmsError=maxError;
pass=false(size(maxError));
for k=1:size(cells,1)
    b=cells(k,:);
    [r,c,checks]=wfMappingGridStencil(b,sz);
    if ~all(direct(r,c),'all') || ~all(direct(checks)),continue;end
    xn=traceX(r,c);yn=traceY(r,c);
    [cr,cc]=ind2sub(sz,checks);
    R=basis(cr,r);C=basis(cc,c);
    err=hypot(sum((R*xn).*C,2)-traceX(checks),sum((R*yn).*C,2)-traceY(checks));
    maxError(k)=max(err);rmsError(k)=sqrt(mean(err.^2));
    if maxError(k)>limit,continue;end
    rows=b(1):b(2);cols=b(3):b(4);
    R=basis(rows,r);C=basis(cols,c);
    x=R*xn*C.';y=R*yn*C.';
    inside=hypot(x-out.Config.MirrorCenter_mm(1),y-out.Config.MirrorCenter_mm(2)) ...
        <=out.Config.MirrorDiameter_mm/2+1e-10;
    take=valid(rows,cols)&inside&~requested(rows,cols)&~out.Mask(rows,cols);
    mask=out.Mask(rows,cols);
    X=out.X_mm(rows,cols);Y=out.Y_mm(rows,cols);
    X(take)=x(take);Y(take)=y(take);
    out.X_mm(rows,cols)=X;out.Y_mm(rows,cols)=Y;
    out.Mask(rows,cols)=mask|take;
    pass(k)=true;
end
interpolated=out.Mask&~direct;
c=out.Config;
theta=c.Rotation_deg;
rotation=[cosd(theta) -sind(theta);sind(theta) cosd(theta)];
camera=[out.Irregular.CameraX_px(interpolated),out.Irregular.CameraY_px(interpolated)];
offset=(camera-c.CenterCamera_px).*c.PixelPitch_mm.*(1-2*[c.FlipX c.FlipY]);
ret=c.TranslationRET_mm+offset*rotation.';
out.Irregular.RET_U_mm(interpolated)=ret(:,1);out.Irregular.RET_V_mm(interpolated)=ret(:,2);
out.Irregular.X_mm=out.X_mm;out.Irregular.Y_mm=out.Y_mm;out.Irregular.Mask=out.Mask;
out.DirectTraceMask=direct;
out.GridCells=table(cells(:,1),cells(:,2),cells(:,3),cells(:,4),maxError,rmsError,pass, ...
    'VariableNames',{'FirstRow','LastRow','FirstColumn','LastColumn','MaxCheckError_mm','RMSCheckError_mm','Passed'});
report=out.MappingReport;
report.Method='MappingGrid';report.GridStep_px=job.Options.GridStep_px;
report.GridTolerance_mm=limit;
report.GridCells=size(cells,1);report.PassedGridCells=nnz(pass);
report.MaxPassedCheckError_mm=max(maxError(pass),[],'omitnan');
report.MaxMeasuredCheckError_mm=max(maxError,[],'omitnan');
report.DirectAcceptedCount=nnz(direct);report.InterpolatedCount=nnz(interpolated);
report.AcceptedCount=nnz(out.Mask);report.Coverage=nnz(out.Mask)/nnz(valid);
report.CoordinateInterpolation=any(interpolated,'all');
report.AccuracyMeaning='Mirror XY holdout error at four check points per cell; no bound between checks';
out.MappingReport=report;out.Metrics=report;
end

function B=basis(position,nodes)
position=position(:);
B=zeros(numel(position),3);
for k=1:3
    others=setdiff(1:3,k);
    B(:,k)=prod((position-nodes(others))./(nodes(k)-nodes(others)),2);
end
end

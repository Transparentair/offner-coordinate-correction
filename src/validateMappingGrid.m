function validateMappingGrid(folder)
% Exercise sparse protocol, independent checks, masked boundaries and export.
root=fileparts(mfilename('fullpath'));
addpath(fullfile(root,'pixel_trace_v1_1'),'-begin');
[x,y]=meshgrid(-48:48,-48:48);
valid=hypot(x,y)<=47 & hypot(x,y)>=11;
z=sin(x)+cos(y);z(~valid)=NaN;
meta=struct('Wavelength_m',632.8e-9,'ScaleFactor',.5,'ObliquityFactor',1,'WrappedFlag',0);
data=struct('Mask',valid,'Height_nm',z,'XCamera_px',x(1,:),'YCamera_px',y(:,1), ...
    'Filename','synthetic','Meta',meta);
c=wfDistortionDefaults();c.MirrorDiameter_mm=200;c.OutputStep_mm=2;
a=struct('NormalizedRET',true,'GridStep_px',8,'GridTolerance_mm',.005);
job=wfPreparePixelTrace(data,c,fullfile(folder,'grid'),a);
assert(height(job.Requests)<.7*nnz(valid));
q=job.Requests;
u=20*q.norm_x;v=-20*q.norm_y;
csv=makeNormalizedRETFixture(job,[-20 20 -20 20],100,u,v);
t=readtable(csv);
t.valid(:)=1;t.status(:)=0;
t.mirror_x_mm=2*t.target_u_mm+.04*t.target_v_mm.^2;
t.mirror_y_mm=2*t.target_v_mm+.01*t.target_u_mm.*t.target_v_mm;
writetable(t,csv);
out=wfImportPixelTrace(job.SessionFile,csv);
assert(isequal(out.Mask,valid)&&isequaln(out.Values_nm,z));
assert(out.MappingReport.PassedGridCells==size(job.MappingGridCells,1));
assert(out.MappingReport.InterpolatedCount>0);
U=20*x/47;V=-20*y/47;
assert(max(abs(out.X_mm(valid)-(2*U(valid)+.04*V(valid).^2)))<1e-10);
assert(max(abs(out.Y_mm(valid)-(2*V(valid)+.01*U(valid).*V(valid))))<1e-10);
idx=find(valid&~out.DirectTraceMask,1);
point=wfQueryPixelTraceSample(out,x(idx),y(idx),'camera');
assert(strcmp(point.Meaning,'网格插值坐标')&&norm(point.RET_mm-[U(idx),V(idx)])<1e-10);
xyz=fullfile(folder,'mapping_points.xyz');
info=wfExportCorrectedXYZ(out,xyz);
assert(info.PointCount==nnz(valid)&&info.MappingReport.CoordinateInterpolation);

b=job.MappingGridCells(1,:);
[~,~,checks]=wfMappingGridStencil(b,size(valid));
[r,k]=ind2sub(size(valid),checks(1));
row=t.OriginalRow==r&t.OriginalColumn==k;
t.mirror_x_mm(row)=t.mirror_x_mm(row)+.02;
writetable(t,csv);
rejected=wfImportPixelTrace(job.SessionFile,csv);
assert(~rejected.GridCells.Passed(1)&&abs(rejected.GridCells.MaxCheckError_mm(1)-.02)<1e-10);
assert(rejected.DirectTraceMask(checks(1))&&~all(rejected.Mask(valid)));

t.valid(row)=0;t.status(row)=4;
writetable(t,csv);
failed=wfImportPixelTrace(job.SessionFile,csv);
assert(~failed.GridCells.Passed(1)&&~failed.Mask(checks(1)));
fprintf('Mapping grid passed: %d rays / %d valid pixels.\n',height(q),nnz(valid));
end

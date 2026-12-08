function validateForwardGrid(folder,measurement)
% Synthetic forward CSV with an independent analytic RET-to-mirror mapping.
root=fileparts(mfilename('fullpath'));
addpath(fullfile(root,'pixel_trace_v1_1'),'-begin');
d=wfReadSurfaceFile(measurement);
c=wfDistortionDefaults();c.MirrorDiameter_mm=100;c.OutputStep_mm=1;
a=struct('NormalizedRET',true,'ForwardPupilDivisions',40);
job=wfPreparePixelTrace(d,c,fullfile(folder,'job'),a);
q=job.Requests;n=height(q);
assert(n<.03*job.FullValidPixelCount&&width(q)==5);
assert(startsWith(fileread(job.RequestFile),'4 '));
[macro,compatible]=wfResolveTraceMacro(root,'',true);
assert(compatible&&endsWith(macro,'OffnerPixelTrace.ZPL'));
r=addvars(q,repmat(job.JobID,n,1),'NewVariableNames','JobID');
r.ret_x_mm=20*q.launch_px;r.ret_y_mm=20*q.launch_py;
r.mirror_x_mm=1.5*r.ret_x_mm+.01*r.ret_y_mm.^2;
r.mirror_y_mm=1.5*r.ret_y_mm+.01*r.ret_x_mm.*r.ret_y_mm;
r.valid=ones(n,1);r.ray_error=zeros(n,1);r.vignette_surface=zeros(n,1);
settings=job.Options;
names={'mirror_surface','ret_surface','wavelength_index','configuration','wavelength_um','stop_surface','field_hx','field_hy'};
values=[settings.MirrorSurface settings.RETSurface settings.WavelengthIndex settings.Configuration settings.Wavelength_um settings.StopSurface settings.Field];
for k=1:numel(names)
    r.(names{k})=repmat(values(k),n,1);
end
csv=[job.RequestFile '.results.csv'];writetable(r(end:-1:1,:),csv);
writetable(makePixelReferenceFixture(job),[csv '.reference.csv']);
writetable(array2table([job.JobID -20 20 -20 20 50 360], ...
    'VariableNames',{'JobID','u_min_mm','u_max_mm','v_min_mm','v_max_mm','mirror_radius_mm','angular_samples'}),[csv '.pupil.csv']);
out=wfImportPixelTrace(job.SessionFile,csv);
assert(out.MappingReport.Coverage>.90 && isequaln(out.Values_nm,d.Height_nm));
assert(all(out.Mask<=d.Mask,'all')&&~any(out.DirectTraceMask,'all'));
u=out.Irregular.RET_U_mm(out.Mask);v=out.Irregular.RET_V_mm(out.Mask);
assert(max(abs(out.X_mm(out.Mask)-(1.5*u+.01*v.^2)))<1e-9);
assert(max(abs(out.Y_mm(out.Mask)-(1.5*v+.01*u.*v)))<1e-9);
wfExportPixelTrace(out,fullfile(folder,'export'));
report=jsondecode(fileread(fullfile(folder,'export','metadata.json')));
assert(report.DAT.ReadbackVerified&&report.ZygoXYZ.ReadbackVerified&&report.CoordinateInterpolation);
assert(isfile(fullfile(folder,'export','forward_trace_results.csv')));
fprintf('Forward grid validated: %d rays / %d pixels, %.2f%% coverage.\n',n,job.FullValidPixelCount,100*out.MappingReport.Coverage);
end

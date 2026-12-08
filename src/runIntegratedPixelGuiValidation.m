function report=runIntegratedPixelGuiValidation(measurement)
% 在普通 MATLAB 会话验证界面连线，结果文件为合成追迹数据。
root=fileparts(mfilename('fullpath'));
addpath(root,'-begin');
addpath(fullfile(root,'pixel_trace_v1_1'),'-begin');
if nargin<1,measurement=fullfile(fileparts(root),'inputs','MyData-3(1).xyz');end
folder=fullfile(root,['gui_pixel_validation_' char(datetime('now','Format','yyyyMMdd_HHmmss_SSS'))]);
mkdir(folder);
app=WavefrontApp;
finish=onCleanup(@() delete(app));
app.UIFigure.Visible='off';
prepare=findall(app.UIFigure,'Tag','OffnerTracePrepare');
assert(isscalar(prepare)&&strcmp(prepare.Enable,'off'));
assert(isempty(findall(app.UIFigure,'Tag','OffnerBoundaryFit')));
assert(isempty(findall(app.UIFigure,'Tag','OffnerTraceConfirmed')));
assert(isscalar(findall(app.UIFigure,'Tag','SurfaceProfileTab')));

app.loadFile(measurement);
snapshot=app.Data;
app.runReconstruction();
assert(~isempty(app.Result)&&strcmp(prepare.Enable,'on'));
scope=findall(app.UIFigure,'Tag','OffnerTraceScope');
assert(strcmp(scope.Value,'全部有效像素'));
job=app.Distortion.preparePixelTrace(fullfile(folder,'job'),200);
q=job.Requests;
resultFile=makeNormalizedRETFixture(job,[-20 20 -20 20],350,20*q.norm_x,-20*q.norm_y);
out=app.Distortion.importPixelTrace(job.SessionFile,resultFile);
assert(isequaln(app.Data,snapshot)&&isequaln(out.Values_nm,snapshot.Height_nm));
exportButton=findall(app.UIFigure,'Tag','OffnerTraceExport');
assert(strcmp(exportButton.Enable,'on'));
point=app.Distortion.queryDefect(q.camera_x_px(1),q.camera_y_px(1),'camera');
assert(point.OriginalRow==q.OriginalRow(1));
view=findall(app.UIFigure,'Tag','OffnerTraceView');
assert(strcmp(view.Value,'与相机同向'));
view.Value='与相机同向';
callback=view.ValueChangedFcn;callback(view,[]);
R=wfPixelTraceViewTransform(out);
assert(norm(R+eye(2),'fro')<1e-10);
ax=findall(app.UIFigure,'Tag','OffnerCorrectedAxes');
cloud=findall(ax,'Type','Scatter');
displayed=point.Mirror_mm*R;
callback=cloud.ButtonDownFcn;callback(cloud,struct('IntersectionPoint',[displayed 0]));
marker=findobj(ax,'Type','Line','Marker','x');
assert(norm([marker.XData marker.YData]-displayed)<1e-10);
assert(isequaln(app.Distortion.Corrected.X_mm,out.X_mm));
step=findall(app.UIFigure,'Tag','OffnerTraceOutputStep');step.Value=2;
callback=step.ValueChangedFcn;callback(step,[]);
assert(app.Distortion.Corrected.Config.OutputStep_mm==2);
app.Distortion.exportData(fullfile(folder,'export'));
meta=jsondecode(fileread(fullfile(folder,'export','metadata.json')));
assert(meta.DAT.ReadbackVerified);
assert(meta.DAT.Registration.CameraAligned&&norm(meta.DAT.Registration.GridToMirrorRowMatrix-R.','fro')<1e-12);
tab=findall(app.UIFigure,'Tag','OffnerDistortionTab');tab.Parent.SelectedTab=tab;
app.UIFigure.Visible='on';drawnow;
exportapp(app.UIFigure,fullfile(folder,'integrated_gui.png'));
diameter=findall(app.UIFigure,'Tag','OffnerDiameter');diameter.Value=680;
callback=diameter.ValueChangedFcn;callback(diameter,[]);
assert(isempty(app.Distortion.Corrected)&&strcmp(exportButton.Enable,'off'));
app.loadFile(measurement);
assert(isempty(app.Distortion.TraceSessionFile)&&strcmp(prepare.Enable,'on'));
report=struct('Passed',true,'GraphicsValidated',true,'SyntheticTraceOnly',true,'Directory',folder);
disp(report);
end


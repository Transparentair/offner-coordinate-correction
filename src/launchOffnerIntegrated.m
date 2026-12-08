function app=launchOffnerIntegrated()
% GUI 集成版入口；先关闭旧版界面，再运行本函数。
root=fileparts(mfilename('fullpath'));
addpath(root,'-begin');addpath(fullfile(root,'pixel_trace_v1_1'),'-begin');
app=WavefrontApp;
app.UIFigure.Name=[app.UIFigure.Name '（Offner 1.6.4）'];
end

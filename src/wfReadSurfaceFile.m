function data=wfReadSurfaceFile(filename,intensityEndian)
% 统一读取现有 MetroPro 二进制 DAT 或带头的 ZYGO XYZ Format 1。
if nargin<2,intensityEndian='auto';end
[~,~,extension]=fileparts(char(filename));
switch lower(extension)
    case '.dat',data=wfReadMetroPro(filename,intensityEndian);
    case '.xyz',data=wfReadZygoXYZ(filename);
    otherwise,error('Wavefront:Format','请选择 MetroPro DAT 或 ZYGO XYZ Format 1。');
end
end

function report=wfWriteZygoXYZ(data,filename)
% 与 MyData-3(1).xyz 相同的 ZYGO XYZ Format 1，Z 固定为 um。
% 所有像素按行写出，包括 No Data；保留原 XYZ 的辅助头字段。
[m,Z,mask]=wfValidateZygoGrid(data);filename=char(filename);
[~,~,ext]=fileparts(filename);
if ~strcmpi(ext,'.xyz'),error('Wavefront:WriteExtension','标准 XYZ 输出扩展名必须为 .xyz。');end
if exist(filename,'file')||exist(filename,'dir'),error('Offner:ExportExists','输出 XYZ 已存在，禁止覆盖。');end
if isfield(data,'XYZHeaderLines')
    header=data.XYZHeaderLines;
else
    header=cell(1,13);
    header{2}=sprintf('%d %d %d %d %s',m.SoftwareType,m.SoftwareVersion,quote(m.SoftwareDate,29));
    header{3}='0 0 0 0 0 0';
    header{5}=quote(m.Comment,81);header{6}=quote(m.PartSerial,39);header{7}=quote(m.PartName,39);
    header{9}=sprintf('%d %d 0 0 0 0 %s',m.CameraSize,quote(m.ObjectiveName,11));
    header{10}='0 0 0 0 0 0 0 0 0 0';
    header{11}=sprintf('%d 0 0 0 0 0 %d %d 0',m.PhaseResolutionTag,m.RemoveTiltBias,m.DataSign);
    header{12}=sprintf('%d %s',m.SubtractSystemError,quote('',27));
    header{13}='1 0';
end
header{1}='Zygo XYZ Data File - Format 1';
header{4}=sprintf('%d %d %d %d',m.PhaseOrigin,m.PhaseWidth,m.PhaseHeight);
header{8}=sprintf('%d %.17g %.17g %.17g %.17g %.17g %.17g %.0f', ...
    m.Source,m.ScaleFactor,m.Wavelength_m,m.NumericalAperture,m.ObliquityFactor, ...
    m.Magnification,m.CameraResolution_m,m.TimestampUnix);
% 原头中相位标记及处理状态与当前网格一致，避免携带过时字段。
fields=sscanf(header{11},'%f').';fields(1)=m.PhaseResolutionTag;
fields(7)=m.RemoveTiltBias;fields(8)=m.DataSign;
header{11}=strtrim(sprintf('%.17g ',fields));
fid=fopen(filename,'w','n','UTF-8');if fid<0,error('Wavefront:Write','无法写入 XYZ：%s',filename);end
cleanup=onCleanup(@() fclose(fid));fprintf(fid,'%s\n',header{:});fprintf(fid,'#\n');
for row=1:size(Z,1)
    z=Z(row,:)*1e-3;z(~mask(row,:))=NaN;
    line=sprintf('%d %d %.17g\n',[data.XCamera_px;repmat(data.YCamera_px(row),1,size(Z,2));z]);
    fprintf(fid,'%s',strrep(line,'NaN','No Data'));
end
fprintf(fid,'#\n');[message,number]=ferror(fid);
if number~=0,error('Wavefront:Write','XYZ 写入失败：%s',message);end
report=struct('Format','Zygo XYZ Format 1','XYUnit','integer pixel indices','ZUnit','um', ...
    'GridSize',size(Z),'ValidCount',nnz(mask),'SurfaceInterpolated',false,'IntensityStored',false);
end
function q=quote(value,width)
value=strrep(char(value),'"',' ');value=regexprep(value,'[\r\n]',' ');
value(value>127)='?';value=value(1:min(width,numel(value)));
q=['"' sprintf('%-*s',width,value) '"'];
end

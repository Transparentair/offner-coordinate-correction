function report=wfExportCorrectedXYZ(corrected,filename,zUnit)
%WFEXPORTCORRECTEDXYZ 导出校正后的有效 XYZ 点，不再插值或变更面形。
% 三列无表头，空格分隔，17 位有效数字。X/Y 固定 mm；Z 默认 mm。
% 可选 zUnit='nm'/'um'/'mm'；同名 .xyz.json 记录单位、来源与标定。
if nargin<3,zUnit='mm';end
zUnit=char(zUnit);filename=char(filename);
switch zUnit
    case 'mm',factor=1e-6;
    case 'um',factor=1e-3;
    case 'nm',factor=1;
    otherwise,error('Offner:XYZUnits','Z 单位必须为 mm、um 或 nm。');
end
[~,~,extension]=fileparts(filename);
if ~strcmpi(extension,'.xyz'),error('Offner:XYZExtension','XYZ 文件扩展名必须为 .xyz。');end
metadataFile=[filename '.json'];
if exist(filename,'file')||exist(filename,'dir')||exist(metadataFile,'file')||exist(metadataFile,'dir')
    error('Offner:ExportExists','XYZ 或配套说明文件已存在，禁止覆盖。');
end
coordinates=isfield(corrected,'OutputMode')&&strcmp(corrected.OutputMode,'coordinates');
Z=corrected.Values_nm;mask=corrected.Mask;
validateattributes(Z,{'numeric'},{'real','2d','nonempty'});
if ~islogical(mask)||~isequal(size(mask),size(Z))
    error('Offner:XYZShape','有效掩膜必须为与面形矩阵同尺寸的 logical 矩阵。');
end
if coordinates
    X=corrected.X_mm;Y=corrected.Y_mm;
    if ~isequal(size(X),size(Z))||~isequal(size(Y),size(Z))
        error('Offner:XYZShape','仅坐标变换模式的 X/Y 必须与原面形矩阵同尺寸。');
    end
else
    if ~isvector(corrected.X_mm)||~isvector(corrected.Y_mm)|| ...
            numel(corrected.X_mm)~=size(Z,2)||numel(corrected.Y_mm)~=size(Z,1)
        error('Offner:XYZShape','规则网格的 X/Y 轴长度与面形矩阵不一致。');
    end
    [X,Y]=meshgrid(corrected.X_mm,corrected.Y_mm);
end
if ~isreal(X)||~isreal(Y)||any(~isfinite(X(mask)))|| ...
        any(~isfinite(Y(mask)))||any(~isfinite(Z(mask)))
    error('Offner:XYZNonfinite','有效掩膜内存在非有限值或复数坐标，不能导出。');
end
if ~any(mask(:)),error('Offner:XYZEmpty','没有可导出的有效校正点。');end
report=struct('Format','XYZ ASCII, three columns, no header, space-delimited', ...
    'Columns',{{'X','Y','Z'}},'XYUnit','mm','ZUnit',zUnit, ...
    'ZFromValues_nmFactor',factor,'PointCount',nnz(mask), ...
    'PointOrder','MATLAB column-major order of valid corrected matrix indices', ...
    'GridSize',size(Z),'OutputMode',corrected.OutputMode,'Resampled',corrected.Resampled, ...
    'ExportInterpolated',false,'InvalidRegionPolicy','Invalid points omitted; no hole or edge filling', ...
    'Quantity',corrected.Quantity,'Axes',corrected.Axes,'SourceFile',corrected.SourceFile, ...
    'SourceMeta',corrected.SourceMeta,'Config',corrected.Config, ...
    'MappingFile',corrected.Mapping.Filename,'CorrectionVersion',corrected.Version, ...
    'CreatedUTC',char(datetime('now','TimeZone','UTC','Format','yyyy-MM-dd''T''HH:mm:ssXXX')), ...
    'ProductionReady',false);
% 先验证全部输入，再写文件；JSON 不混入三列点数据，便于机床离线导入。
if isfield(corrected,'GridCells'),report.MappingReport=corrected.MappingReport;end
json=jsonencode(report);idx=find(mask);
fid=fopen(filename,'w','n','UTF-8');
if fid<0,error('Offner:Export','无法写入 XYZ 文件：%s',filename);end
cleanup=onCleanup(@() fclose(fid));
step=50000;
for k=1:step:numel(idx)
    selected=idx(k:min(k+step-1,numel(idx)));
    xx=X(selected);yy=Y(selected);zz=Z(selected);
    points=[xx(:),yy(:),zz(:)*factor];
    fprintf(fid,'%.17g %.17g %.17g\n',points.');
end
[msg,number]=ferror(fid);if number~=0,error('Offner:Export','XYZ 写入失败：%s',msg);end
clear cleanup
fid=fopen(metadataFile,'w','n','UTF-8');
if fid<0,error('Offner:Export','XYZ 已写入，但无法保存单位说明：%s',metadataFile);end
cleanup=onCleanup(@() fclose(fid));
fprintf(fid,'%s',json);
[msg,number]=ferror(fid);if number~=0,error('Offner:Export','XYZ 说明写入失败：%s',msg);end
end

function data=wfReadZygoXYZ(filename)
% 读取样例同类 ZYGO XYZ Format 1；前两列为像素索引，Z 为 um。
% 不把物理坐标点云误认成此格式，不做整数相位量化或附加正负号处理。
fid=fopen(filename,'r','n','UTF-8');
if fid<0,error('Wavefront:Open','无法打开 XYZ：%s',filename);end
cleanup=onCleanup(@() fclose(fid));
header={};
for k=1:32
    line=fgetl(fid);
    if ~ischar(line),error('Wavefront:XYZHeader','XYZ 文件头不完整。');end
    if strcmp(strtrim(line),'#'),break;end
    header{end+1}=line; %#ok<AGROW>
end
if ~strcmp(strtrim(line),'#')||~ismember(numel(header),[13 14])|| ...
        ~strcmp(strtrim(header{1}),'Zygo XYZ Data File - Format 1')
    error('Wavefront:XYZFormat','仅支持带标准文件头的 Zygo XYZ Data File - Format 1。');
end
software=numbers(2,4);declared=numbers(3,6);phase=numbers(4,4);
conversion=numbers(8,8);camera=numbers(9,6);acquire=numbers(10,10);
processing=numbers(11,9);systemError=numbers(12,1);part=numbers(13,2);
integers=[software declared phase camera processing([1:4 6:9]) systemError];
if any(integers~=fix(integers))||any(phase(1:2)<0)||any(phase(3:4)<1)|| ...
        any(phase>32767)||prod(phase(3:4))>5e6
    error('Wavefront:XYZDimensions','XYZ 网格、原点或整数头字段无效/超出范围。');
end
if any(conversion([2 3 5])<=0)||conversion(7)<0||~ismember(processing(1),[0 1])
    error('Wavefront:XYZUnits','XYZ 的波长、比例系数、像素间距或相位分辨率无效。');
end
body=fread(fid,Inf,'*char').';
footer=regexp(body,'(?m)^\s*#\s*$','start');
if numel(footer)~=1||~strcmp(strtrim(body(footer:end)),'#')
    error('Wavefront:XYZTruncated','XYZ 数据缺少唯一的末尾 # 或存在额外数据。');
end
records=textscan(body(1:footer-1),'%f %f %[^\r\n]', ...
    'Delimiter',' ','MultipleDelimsAsOne',true,'ReturnOnError',false);
x=records{1};y=records{2};text=strtrim(records{3});count=prod(phase(3:4));
if numel(x)~=count||numel(y)~=count||numel(text)~=count
    error('Wavefront:XYZTruncated','XYZ 数据行数与头中网格尺寸不一致。');
end
if any(~isfinite(x)|~isfinite(y)|x~=fix(x)|y~=fix(y))|| ...
        any(x<phase(1)|x>=phase(1)+phase(3)|y<phase(2)|y>=phase(2)+phase(4))
    error('Wavefront:XYZIndices','XYZ 像素索引不是网格内的整数。');
end
index=sub2ind([phase(4) phase(3)],y-phase(2)+1,x-phase(1)+1);
if numel(unique(index))~=count,error('Wavefront:XYZDuplicate','XYZ 含重复像素或缺失像素。');end
valid=~strcmpi(text,'No Data');values=str2double(text);
if any(~isfinite(values(valid)))
    error('Wavefront:XYZValue','XYZ 的第三列必须为有限的 um 数值或 No Data。');
end
mask=false(phase(4),phase(3));mask(index)=valid;
if ~any(mask(:)),error('Wavefront:NoData','XYZ 中没有有效测量点。');end
height=nan(size(mask));height(index(valid))=values(valid)*1e3;
resolution=[4096 32768];
meta=struct('Magic',hex2dec('881B036F'),'HeaderFormat',1,'HeaderBytes',0, ...
    'SoftwareType',software(1),'SoftwareVersion',software(2:4),'SoftwareDate',quoted(2), ...
    'IntensityOrigin',[0 0],'IntensityWidth',0,'IntensityHeight',0,'IntensityBuckets',0, ...
    'IntensityRange',declared(6),'IntensityBytes',0,'IntensityEndian','absent','IntensityEndianAmbiguous',false, ...
    'PhaseOrigin',phase(1:2),'PhaseWidth',phase(3),'PhaseHeight',phase(4),'PhaseBytes',4*count, ...
    'TimestampUnix',conversion(8),'Comment',quoted(5),'Source',conversion(1), ...
    'ScaleFactor',conversion(2),'Wavelength_m',conversion(3),'NumericalAperture',conversion(4), ...
    'ObliquityFactor',conversion(5),'Magnification',conversion(6),'CameraResolution_m',conversion(7), ...
    'PhaseResolutionTag',processing(1),'DataSign',processing(8),'CameraSize',camera(1:2), ...
    'ObjectiveName',quoted(9),'PartName',quoted(7),'PartSerial',quoted(6), ...
    'SubtractSystemError',systemError(1),'RemoveTiltBias',processing(7),'WrappedFlag',0, ...
    'PixelWidth_m',0,'PixelHeight_m',0,'FileBytes',dirBytes(filename),'TrailingBytes',0, ...
    'PhaseDataOffset',NaN,'StorageOrder','row-major, camera Y increases downward', ...
    'InvalidPhaseThreshold',hex2dec('7FFFFFF8'),'CountsPerFringe',resolution(processing(1)+1), ...
    'InputFormat','Zygo XYZ Format 1','XYZHeaderLines',numel(header), ...
    'XYZDeclaredIntensity',declared,'AcquireFields',acquire,'PhaseFields',processing, ...
    'RefractiveIndex',part(1),'PartThickness',part(2));
meta.Height_nm_per_count=meta.Wavelength_m*1e9*meta.ScaleFactor*meta.ObliquityFactor/meta.CountsPerFringe;
phaseRadians=height/(meta.Wavelength_m*1e9*meta.ScaleFactor*meta.ObliquityFactor)*2*pi;
data=struct('Filename',char(filename),'Meta',meta,'RawHeader',uint8([]),'RawCounts',int32([]), ...
    'Mask',mask,'Height_nm',height,'Phase_rad',phaseRadians,'Intensity',[], ...
    'XCamera_px',phase(1)+(0:phase(3)-1),'YCamera_px',phase(2)+(0:phase(4)-1), ...
    'XYZHeaderLines',{header});
    function a=numbers(n,expected)
        a=sscanf(header{n},'%f').';
        if numel(a)~=expected||any(~isfinite(a))
            error('Wavefront:XYZHeader','XYZ 第 %d 行数值字段不完整或无效。',n);
        end
    end
    function s=quoted(n)
        token=regexp(header{n},'"([^"]*)"','tokens','once');
        if isempty(token),error('Wavefront:XYZHeader','XYZ 第 %d 行缺少引号字符串。',n);end
        s=strtrim(token{1});
    end
end
function n=dirBytes(filename)
info=dir(filename);n=info.bytes;
end

function report=wfWriteMetroPro(data,filename)
% 写出真实 MetroPro 二进制 Format 1（834 字节头、大端 int32 相位）。
% 仅存连接相位，不伪造校正后的强度。使用实际写入的 float32 因子反算整数。
[m,Z,mask]=wfValidateZygoGrid(data);filename=char(filename);
[~,~,ext]=fileparts(filename);
if ~strcmpi(ext,'.dat'),error('Wavefront:WriteExtension','二进制 DAT 输出扩展名必须为 .dat。');end
if exist(filename,'file')||exist(filename,'dir'),error('Offner:ExportExists','输出 DAT 已存在，禁止覆盖。');end
scale=double(single(m.ScaleFactor));wavelength=double(single(m.Wavelength_m));
obliquity=double(single(m.ObliquityFactor));pitch=double(single(m.CameraResolution_m));
if any(~isfinite([scale wavelength obliquity pitch]))||any([scale wavelength obliquity]<=0)||pitch<0
    error('Wavefront:WriteUnits','文件头 float32 量值因子超出有效范围。');
end
resolution=[4096 32768];R=resolution(m.PhaseResolutionTag+1);
nmPerCount=wavelength*1e9*scale*obliquity/R;
q=round(Z(mask)/nmPerCount);
if any(q<double(intmin('int32'))|q>=hex2dec('7FFFFFF8')|~isfinite(q))
    error('Wavefront:WriteRange','面形超出 int32 相位范围，拒绝溢出或饱和。');
end
camera=reshape(m.CameraSize,1,[]);
if numel(camera)~=2||any(~isfinite(camera)|camera<1|camera>32767|camera~=fix(camera))|| ...
        any(camera<m.PhaseOrigin+[m.PhaseWidth m.PhaseHeight])
    error('Wavefront:WriteDimensions','相机尺寸不能包含相位矩阵，或超出 int16 范围。');
end
% 使用干净文件头，避免把原坐标的标记、强度图、球面畸变校正状态复制到新网格。
fid=fopen(filename,'w','ieee-be');if fid<0,error('Wavefront:Write','无法写入 DAT：%s',filename);end
cleanup=onCleanup(@() fclose(fid));fwrite(fid,zeros(834,1,'uint8'),'uint8');
put(0,hex2dec('881B036F'),'uint32');put(4,1,'int16');put(6,834,'int32');
put(10,m.SoftwareType,'int16');text(12,m.SoftwareDate,30);put(42,m.SoftwareVersion,'int16');
% 强度字段 48..63 维持零，文件仅有相位区。
put(64,m.PhaseOrigin,'int16');put(68,[m.PhaseWidth m.PhaseHeight],'int16');
put(72,4*numel(Z),'int32');put(76,m.TimestampUnix,'uint32');text(80,m.Comment,82);
put(162,m.Source,'int16');put(164,scale,'single');put(168,wavelength,'single');
put(172,m.NumericalAperture,'single');put(176,obliquity,'single');
put(180,m.Magnification,'single');put(184,pitch,'single');
put(218,m.PhaseResolutionTag,'int16');put(232,m.DataSign,'int16');
put(234,camera,'int16');text(246,m.ObjectiveName,12);text(258,m.PartName,40);
put(302,m.SubtractSystemError,'int16');text(320,m.PartSerial,40);
put(360,field(m,'RefractiveIndex',1),'single');put(198,field(m,'PartThickness',0),'single');
put(364,m.RemoveTiltBias,'int16');
% 内部状态、坐标变换和各类仪器校正保持零；处理出处记录在 JSON。
counts=repmat(int32(hex2dec('7FFFFFF8')),size(Z));counts(mask)=int32(q);
fseek(fid,834,'bof');written=fwrite(fid,counts.','int32');
[message,number]=ferror(fid);
if written~=numel(counts)||number~=0,error('Wavefront:Write','DAT 写入失败：%s',message);end
errorValues=double(counts(mask))*nmPerCount-Z(mask);
report=struct('Format','MetroPro binary Format 1','HeaderBytes',834,'ByteOrder','big-endian', ...
    'GridSize',size(Z),'ValidCount',nnz(mask),'Height_nm_per_count',nmPerCount, ...
    'QuantizationBound_nm',nmPerCount/2,'QuantizationMaxAbs_nm',max(abs(errorValues)), ...
    'QuantizationRMS_nm',sqrt(mean(errorValues.^2)),'CameraResolution_m',pitch, ...
    'IntensityStored',false,'SurfaceInterpolated',false,'ThirdPartyOpenVerified',false);
    function put(offset,value,type)
        fseek(fid,offset,'bof');fwrite(fid,value,type);
    end
    function text(offset,value,length)
        value=char(value);value(value>127)='?';value=uint8(value);
        bytes=zeros(length,1,'uint8');n=min(numel(value),length-1);bytes(1:n)=value(1:n);
        put(offset,bytes,'uint8');
    end
end
function value=field(s,name,default)
value=default;if isfield(s,name),value=s.(name);end
end

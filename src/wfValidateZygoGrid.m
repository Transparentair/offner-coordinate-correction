function [m,Z,mask]=wfValidateZygoGrid(data)
% 两种标准格式共用的规则采样网格检查；绝不在写文件时重采样。
m=data.Meta;Z=data.Height_nm;mask=data.Mask;
validateattributes(Z,{'numeric'},{'real','2d','nonempty'});
if ~islogical(mask)||~isequal(size(mask),size(Z))||~any(mask(:))||any(~isfinite(Z(mask)))
    error('Wavefront:WriteGrid','有效掩膜与量值矩阵不一致，或没有有限有效点。');
end
if ~isequal(size(Z),[m.PhaseHeight m.PhaseWidth])|| ...
        any([m.PhaseWidth m.PhaseHeight]<1)||any([m.PhaseWidth m.PhaseHeight]>32767)||numel(Z)>5e6
    error('Wavefront:WriteDimensions','输出网格尺寸无效或超出格式/内存限制。');
end
origin=reshape(m.PhaseOrigin,1,[]);
if numel(origin)~=2||any(~isfinite(origin)|origin<0|origin~=fix(origin)|origin>32767)|| ...
        ~isequal(data.XCamera_px,origin(1)+(0:m.PhaseWidth-1))|| ...
        ~isequal(data.YCamera_px,origin(2)+(0:m.PhaseHeight-1))
    error('Wavefront:WriteCoordinates','标准 ZYGO 文件要求连续的整数像素索引。');
end
values=[m.ScaleFactor m.ObliquityFactor m.Wavelength_m m.CameraResolution_m];
if any(~isfinite(values))||any(values(1:3)<=0)||values(4)<0
    error('Wavefront:WriteUnits','无效的比例、波长或横向间距。');
end
if m.WrappedFlag~=0,error('Wavefront:WriteWrapped','标准导出要求已确认的连接相位，拒绝写出包裹数据。');end
if ~ismember(m.PhaseResolutionTag,[0 1])
    error('Wavefront:WriteResolution','本写入器输出 Format 1，只支持相位分辨率 0/1。');
end
end

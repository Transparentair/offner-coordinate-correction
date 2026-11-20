function [point,idx]=wfQueryPixelTraceSample(corrected,a,b,plane)
% 直接追迹查询只能选择已追迹样点，绝不偷偷调用旧三角网格插值。
if nargin<4,plane='camera';end
if ~strcmp(corrected.Version,'OffnerPixelTrace-1.1'),error('Offner:PixelSchema','需要直接追迹结果。');end
ids=find(corrected.Mask);
if isempty(ids),error('Offner:DefectOutside','没有有效的已追迹样点。');end
ir=corrected.Irregular;
switch plane
    case 'camera'
        x=ir.CameraX_px(1,:);y=ir.CameraY_px(:,1);
        [dx,col]=min(abs(x-a));[dy,row]=min(abs(y-b));
        selected=sub2ind(size(corrected.Mask),row,col);
        if dx>.5+1e-9||dy>.5+1e-9||~corrected.Mask(selected)
            error('Offner:DefectOutside','该像素未直接追迹或无效；预览任务只支持已抽取的样点。');
        end
        k=find(ids==selected,1);nearest=hypot(dx,dy);
    case 'mirror'
        distance=hypot(corrected.X_mm(ids)-a,corrected.Y_mm(ids)-b);
        [nearest,k]=min(distance);
    otherwise
        error('Offner:Direction','Use camera or mirror.');
end
idx=ids(k);[row,col]=ind2sub(size(corrected.Mask),idx);
request=corrected.PixelTraceRequests;
q=find(request.OriginalRow==row&request.OriginalColumn==col,1);
delta=corrected.Diagnostics.PixelTable{q,{'DeltaX_mm','DeltaY_mm'}};
point=struct('Camera_px',[ir.CameraX_px(idx),ir.CameraY_px(idx)], ...
    'RET_mm',[ir.RET_U_mm(idx),ir.RET_V_mm(idx)], ...
    'Mirror_mm',[corrected.X_mm(idx),corrected.Y_mm(idx)], ...
    'NonlinearOffsetFromNearAxis_mm',delta,'OriginalRow',row,'OriginalColumn',col, ...
    'Value_nm',corrected.Values_nm(idx),'SelectionDistance',nearest, ...
    'SelectionPlane',plane,'Meaning','Nearest existing directly traced sample; no coordinate interpolation');
end


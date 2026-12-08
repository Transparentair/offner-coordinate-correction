function profiles=wfSurfaceProfiles(data,matrix,row,column)
% Extract original row/column samples. No interpolation, filling or fitting.
if nargin<2||isempty(matrix),matrix=data.Height_nm;end
[h,w]=size(data.Mask);
if nargin<3,row=round((h+1)/2);end
if nargin<4,column=round((w+1)/2);end
validateattributes(matrix,{'numeric'},{'real','2d','size',[h w]});
validateattributes(row,{'numeric'},{'scalar','integer','>=',1,'<=',h});
validateattributes(column,{'numeric'},{'scalar','integer','>=',1,'<=',w});
mask=data.Mask&isfinite(matrix);z=matrix;z(~mask)=NaN;
p=data.Meta.CameraResolution_m*1e3;
if isfinite(p)&&p>0
    x=((1:w)-(w+1)/2)*p;y=((h+1)/2-(1:h))*p;unit='mm';
    origin='Display XY relative to phase matrix centre, not a measured mirror origin';
else
    x=data.XCamera_px;y=data.YCamera_px;unit='camera px';origin='Absolute camera pixel centres';
end
profiles=struct('Row',row,'Column',column,'CameraPixel',[data.XCamera_px(column),data.YCamera_px(row)], ...
    'Horizontal',struct('Coordinate',x,'Values_nm',z(row,:),'Mask',mask(row,:)), ...
    'Vertical',struct('Coordinate',y,'Values_nm',z(:,column).','Mask',mask(:,column).'), ...
    'AxisUnit',unit,'CoordinateOrigin',origin,'Interpolated',false);
end

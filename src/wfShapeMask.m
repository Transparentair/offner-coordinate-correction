function mask=wfShapeMask(matrixSize,shape,geometry)
%WFSHAPEMASK Pure MATLAB rasterization in LOCAL phase pixels (1-based).
% circle=[cx cy r], rectangle=[left top width height],
% ellipse=[cx cy rx ry], polygon=N-by-2 [column,row] vertices.
validateattributes(geometry,{'numeric'},{'real','finite','nonempty'});
[x,y]=meshgrid(1:matrixSize(2),1:matrixSize(1));
switch char(shape)
    case 'circle'
        validateattributes(geometry,{'numeric'},{'vector','numel',3});
        if geometry(3)<=0,error('Wavefront:MaskGeometry','圆半径必须为正。');end
        mask=(x-geometry(1)).^2+(y-geometry(2)).^2<=geometry(3)^2+1e-10;
    case 'rectangle'
        validateattributes(geometry,{'numeric'},{'vector','numel',4});
        if any(geometry(3:4)<=0),error('Wavefront:MaskGeometry','矩形宽高必须为正。');end
        mask=x>=geometry(1)&x<=geometry(1)+geometry(3)&y>=geometry(2)&y<=geometry(2)+geometry(4);
    case 'ellipse'
        validateattributes(geometry,{'numeric'},{'vector','numel',4});
        if any(geometry(3:4)<=0),error('Wavefront:MaskGeometry','椭圆半轴必须为正。');end
        mask=((x-geometry(1))/geometry(3)).^2+((y-geometry(2))/geometry(4)).^2<=1+1e-12;
    case 'polygon'
        if size(geometry,2)~=2 || size(unique(geometry,'rows'),1)<3 || polyarea(geometry(:,1),geometry(:,2))<=eps
            error('Wavefront:MaskGeometry','多边形至少需要三个非共线顶点。');
        end
        mask=inpolygon(x,y,geometry(:,1),geometry(:,2));
    otherwise
        error('Wavefront:MaskShape','支持 circle、rectangle、ellipse、polygon。');
end
end

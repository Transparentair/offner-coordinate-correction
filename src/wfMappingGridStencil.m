function [rows,cols,checks]=wfMappingGridStencil(bounds,sz)
% Nine interpolation anchors and four independent quarter-cell checks.
r=round(linspace(bounds(1),bounds(2),5));
c=round(linspace(bounds(3),bounds(4),5));
rows=r(1:2:5);cols=c(1:2:5);
[cc,rr]=meshgrid(c([2 4]),r([2 4]));
checks=sub2ind(sz,rr(:),cc(:));
end

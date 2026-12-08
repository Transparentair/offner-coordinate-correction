function [grid,filled]=wfFillSupportedGridGaps(grid,source,valid)
% Sample empty output pixels only inside locally supported camera cells.
filled=zeros(0,1);
if any(size(valid)<2)||all(grid.Mask,'all'),return;end
quad=valid(1:end-1,1:end-1)&valid(2:end,1:end-1)& ...
    valid(1:end-1,2:end)&valid(2:end,2:end);
[row,col]=find(quad);
if isempty(row),return;end
nr=size(valid,1);
a=sub2ind(size(valid),row,col);b=a+nr;c=a+1;d=b+1;
x=source.X_mm(:);y=source.Y_mm(:);
area1=(x(b)-x(a)).*(y(d)-y(a))-(y(b)-y(a)).*(x(d)-x(a));
area2=(x(d)-x(a)).*(y(c)-y(a))-(y(d)-y(a)).*(x(c)-x(a));
sign1=sign(area1);
unfolded=sign1~=0 & sign1==sign(area2);
dominant=sign(sum(sign1(unfolded)));
accept=unfolded & sign1==dominant;
faces=[a(accept) b(accept) d(accept);a(accept) d(accept) c(accept)];
if isempty(faces),return;end
[vertices,~,faceIndices]=unique(faces(:));
connectivity=reshape(faceIndices,size(faces));
mesh=triangulation(connectivity,x(vertices),y(vertices));
empty=find(~grid.Mask);
[r,c]=ind2sub(size(grid.Mask),empty);
qx=grid.X_mm(c);qy=grid.Y_mm(r);
[face,weight]=pointLocation(mesh,[qx(:) qy(:)]);
supported=isfinite(face);
filled=empty(supported);
if isempty(filled),return;end
samples=reshape(source.Values_nm(vertices(connectivity(face(supported),:))),numel(filled),3);
% Limit roundoff near a triangle edge to the neighboring sample range.
weights=max(0,weight(supported,:));weights=weights./sum(weights,2);
grid.Values_nm(filled)=sum(samples.*weights,2);
grid.Mask(filled)=true;
end

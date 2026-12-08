function [xy,cells]=wfInterpolateForwardGrid(r,usable,divisions,targets,tolerance)
% Fit RET-to-mirror coordinates in each launch cell and guard with real rays.
lookup=zeros(4*divisions+1);
lookup(sub2ind(size(lookup),r.OriginalRow,r.OriginalColumn))=1:height(r);
ret=[r.ret_x_mm r.ret_y_mm];mirror=[r.mirror_x_mm r.mirror_y_mm];
tiles=zeros(divisions^2,4);errors=nan(divisions^2,1);rmsErrors=errors;
centers=zeros(divisions^2,2);scales=centers;coeff=zeros(9,2,divisions^2);
triangles=zeros(8*divisions^2,3);orientation=zeros(divisions^2,1);
template=[1 4 5;1 5 2;2 5 6;2 6 3;4 7 8;4 8 5;5 8 9;5 9 6];
for k=1:divisions^2
    [i,j]=ind2sub([divisions divisions],k);
    b=[4*i-3 4*i+1 4*j-3 4*j+1];tiles(k,:)=b;
    [rows,cols,check]=wfMappingGridStencil(b,size(lookup));
    nodes=lookup(rows,cols);nodes=nodes(:);test=lookup(check);
    ids=[nodes;test];
    if any(ids==0)||~all(usable(ids)),continue;end
    vertices=ret(nodes,:);
    tr=reshape(nodes(template),8,3);
    a=ret(tr(:,2),:)-ret(tr(:,1),:);v=ret(tr(:,3),:)-ret(tr(:,1),:);
    area=a(:,1).*v(:,2)-a(:,2).*v(:,1);
    if ~(all(area>0)||all(area<0)),continue;end
    center=mean(vertices,1);scale=max(abs(vertices-center),[],1);
    if any(scale==0),continue;end
    B=terms((vertices-center)./scale);
    if rcond(B)<1e-8,continue;end
    fit=B\mirror(nodes,:);
    err=vecnorm(terms((ret(test,:)-center)./scale)*fit-mirror(test,:),2,2);
    errors(k)=max(err);rmsErrors(k)=sqrt(mean(err.^2));
    if errors(k)>tolerance,continue;end
    centers(k,:)=center;scales(k,:)=scale;coeff(:,:,k)=fit;
    triangles((k-1)*8+(1:8),:)=tr;
    orientation(k)=sign(area(1));
end
% A sign reversal is ambiguous for inverse mapping. Exclude minority cells.
dominant=sign(sum(orientation));
passed=orientation~=0 & orientation==dominant;
owner=repelem((1:numel(passed))',8);
keep=passed(owner);triangles=triangles(keep,:);owner=owner(keep);
xy=nan(size(targets));
if ~isempty(triangles)
    [used,~,indices]=unique(triangles(:));
    tri=triangulation(reshape(indices,size(triangles)),ret(used,:));
    hit=pointLocation(tri,targets);
    targetCell=zeros(size(hit));inside=isfinite(hit);targetCell(inside)=owner(hit(inside));
    targetIds=find(inside);
    [sorted,order]=sort(targetCell(targetIds));targetIds=targetIds(order);
    first=[1;find(diff(sorted))+1];last=[first(2:end)-1;numel(sorted)];
    for n=1:numel(first)
        if first(n)>last(n),continue;end
        k=sorted(first(n));idx=targetIds(first(n):last(n));
        xy(idx,:)=terms((targets(idx,:)-centers(k,:))./scales(k,:))*coeff(:,:,k);
    end
end
cells=table(tiles(:,1),tiles(:,2),tiles(:,3),tiles(:,4),errors,rmsErrors,passed, ...
    'VariableNames',{'FirstRow','LastRow','FirstColumn','LastColumn','MaxCheckError_mm','RMSCheckError_mm','Passed'});
end

function B=terms(p)
x=p(:,1);y=p(:,2);
B=[ones(size(x)),x,y,x.^2,x.*y,y.^2,x.^2.*y,x.*y.^2,x.^2.*y.^2];
end

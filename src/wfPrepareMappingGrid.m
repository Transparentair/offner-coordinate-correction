function [selected,cells]=wfPrepareMappingGrid(valid,step)
% Trace boundary pixels directly. Only entirely valid cells are interpolated.
[r,c]=find(valid);
rowEdges=unique([min(r):step:max(r),max(r)]);
colEdges=unique([min(c):step:max(c),max(c)]);
selected=false(size(valid));
cells=zeros(max(0,numel(rowEdges)-1)*max(0,numel(colEdges)-1),4);
n=0;
for i=1:numel(rowEdges)-1
    rows=rowEdges(i):rowEdges(i+1);
    for j=1:numel(colEdges)-1
        cols=colEdges(j):colEdges(j+1);
        patch=valid(rows,cols);
        if numel(rows)<5 || numel(cols)<5 || ~all(patch,'all')
            selected(rows,cols)=selected(rows,cols)|patch;
            continue
        end
        n=n+1;
        cells(n,:)=[rows(1) rows(end) cols(1) cols(end)];
        [rNodes,cNodes,checks]=wfMappingGridStencil(cells(n,:),size(valid));
        selected(rNodes,cNodes)=true;
        selected(checks)=true;
    end
end
cells=cells(1:n,:);
if isempty(cells),selected=valid;end
end

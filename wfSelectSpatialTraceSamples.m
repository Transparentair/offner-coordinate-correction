function ids=wfSelectSpatialTraceSamples(x,y,binsPerAxis)
% Select one measured point closest to each spatial cell center.
if nargin<3,binsPerAxis=27;end
keep=find(isfinite(x(:))&isfinite(y(:)));
if isempty(keep)
    ids=keep;
    return
end
xy=[reshape(x(keep),[],1),reshape(y(keep),[],1)];
lo=min(xy,[],1);
span=max(xy,[],1)-lo;
step=max(span)/binsPerAxis;
if step==0
    ids=keep(1);
    return
end
pos=(xy-lo)/step;
bin=min(floor(pos),binsPerAxis-1);
key=bin(:,1)+binsPerAxis*bin(:,2);
distance=sum((pos-(bin+.5)).^2,2);
ranked=sortrows([key,distance,xy,keep],[1 2 3 4 5]);
[~,first]=unique(ranked(:,1),'stable');
ids=ranked(first,5);
end


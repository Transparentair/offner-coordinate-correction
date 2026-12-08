function [unwrapped, info] = wfUnwrapMasked(wrapped, mask)
%WFUNWRAPMASKED Toolbox-free four-neighbour flood-fill phase unwrapping.
% Each disconnected component has an unknown independent integer-2*pi piston.
% Assumes true adjacent phase increments are smaller than pi. Loop closure
% disagreements are reported; noisy residues require a stronger method.
mask = logical(mask) & isfinite(wrapped);
unwrapped = nan(size(wrapped)); visited = false(size(mask));
[h,w] = size(mask); total = nnz(mask); queue = zeros(total,1);
info.Components = 0; info.ComponentSizes = [];
seeds = find(mask);
for seedIndex = 1:numel(seeds)
    seed = seeds(seedIndex);
    if visited(seed), continue; end
    info.Components = info.Components+1;
    head = 1; tail = 1; queue(1) = seed;
    visited(seed) = true; unwrapped(seed) = wrapped(seed);
    while head <= tail
        p = queue(head); head = head+1;
        row = mod(p-1,h)+1; col = floor((p-1)/h)+1;
        neighbours = [p-1,p+1,p-h,p+h];
        allowed = [row>1,row<h,col>1,col<w];
        for d = 1:4
            if ~allowed(d), continue; end
            q = neighbours(d);
            if mask(q) && ~visited(q)
                delta = atan2(sin(wrapped(q)-wrapped(p)),cos(wrapped(q)-wrapped(p)));
                unwrapped(q) = unwrapped(p)+delta;
                visited(q) = true; tail = tail+1; queue(tail) = q;
            end
        end
    end
    info.ComponentSizes(end+1) = tail; %#ok<AGROW>
end
dx = diff(unwrapped,1,2); dwx = diff(wrapped,1,2);
dy = diff(unwrapped,1,1); dwy = diff(wrapped,1,1);
ex = abs(dx-atan2(sin(dwx),cos(dwx)));
ey = abs(dy-atan2(sin(dwy),cos(dwy)));
info.InconsistentEdges = nnz(ex>pi)+nnz(ey>pi);
end

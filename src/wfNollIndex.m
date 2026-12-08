function indices = wfNollIndex(nm)
%WFNOLLINDEX Map the EXISTING (n,m) coefficient order to standard Noll j.
% Positive m = cosine (even j); negative m = sine (odd j); m=0 radial.
% Noll Z4: defocus; Z5/Z6: astigmatism; Z7/Z8: coma; Z11: spherical.
% Z9/Z10 are trefoil, not spherical. This does NOT reorder legacy Sequence.
validateattributes(nm,{'numeric'},{'2d','ncols',2,'real','finite','integer'});
indices = zeros(size(nm,1),1);
for row=1:size(nm,1)
    n=nm(row,1); m=nm(row,2);
    if n<0 || abs(m)>n || mod(n-abs(m),2)~=0
        error('Wavefront:Noll','Invalid Zernike (n,m) pair.');
    end
    j=n*(n+1)/2; found=false;
    for a=mod(n,2):2:n
        repeats=2; if a==0, repeats=1; end
        for k=1:repeats
            j=j+1; signedM=a;
            if mod(j,2)==1, signedM=-a; end
            if m==signedM, indices(row)=j; found=true; break; end
        end
        if found, break; end
    end
end
end

function [A, nm] = wfZernikeBasis(x, y, radialOrder)
%WFZERNIKEBASIS Real unit-disk RMS-normalized Zernike basis (not Noll order).
% n ascending; for each n, m=-n:2:n. Negative m: sin(abs(m)*theta).
% Positive m: cos(m*theta). m=0: radial term. Coordinates are dimensionless.
validateattributes(radialOrder,{'numeric'},{'scalar','integer','>=',0,'<=',10});
x = x(:); y = y(:);
if numel(x) ~= numel(y), error('Wavefront:Coordinates','Coordinate lengths differ.'); end
rho = hypot(x,y); theta = atan2(y,x);
k = (radialOrder+1)*(radialOrder+2)/2;
A = zeros(numel(x),k); nm = zeros(k,2); j = 0;
for n = 0:radialOrder
    for m = -n:2:n
        j = j+1; a = abs(m); radial = zeros(size(rho));
        for s = 0:(n-a)/2
            c = (-1)^s*factorial(n-s) / ...
                (factorial(s)*factorial((n+a)/2-s)*factorial((n-a)/2-s));
            radial = radial+c*rho.^(n-2*s);
        end
        if m < 0, z = sqrt(2*(n+1))*radial.*sin(a*theta);
        elseif m > 0, z = sqrt(2*(n+1))*radial.*cos(a*theta);
        else, z = sqrt(n+1)*radial;
        end
        A(:,j) = z; nm(j,:) = [n,m];
    end
end
end

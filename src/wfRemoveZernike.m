function result = wfRemoveZernike(result, removedZernikeIdx)
%WFREMOVEZERNIKE Subtract selected fitted geometry, keeping legacy fields.
% removedZernikeIdx is a STANDARD NOLL index list, not legacy table Sequence.
% Unit-disk RMS normalization: mean(Zj^2)=1 on the full unit disk.
% Coefficients and surface matrices are in nm; +Y points upward.
% Z4 defocus, Z5/Z6 astigmatism, Z7/Z8 coma, Z11 primary spherical.
% IMPORTANT: Noll Z9 is trefoil. The corrected default is [4 5 6 7 8 11].
% Every call starts from Processed_nm, so repeated calls do not accumulate.
% If low-order Power removal is on, skip Noll Z4 (same curvature family).
% Low-order and full-basis fits can differ on incomplete pupils: a residual
% full-basis Z4 coefficient is NOT authorization for a second removal.
if nargin<2, removedZernikeIdx=[4 5 6 7 8 11]; end
if ~isempty(removedZernikeIdx)
    validateattributes(removedZernikeIdx,{'numeric'}, ...
        {'vector','real','finite','integer','positive'});
end
removedZernikeIdx=unique(removedZernikeIdx(:).');
if any(~ismember(removedZernikeIdx,[4 5 6 7 8 11]))
    error('Wavefront:RemovalIndex','Allowed standard Noll indices are [4 5 6 7 8 11].');
end
requestedRemovalIdx=removedZernikeIdx; skippedRemovalIdx=[];
if result.Options.RemoveDefocus && ismember(4,removedZernikeIdx)
    skippedRemovalIdx=4;
    removedZernikeIdx(removedZernikeIdx==4)=[];
end
nm=[result.Coefficients.n,result.Coefficients.m];
indices=wfNollIndex(nm);
if any(~ismember(removedZernikeIdx,indices))
    error('Wavefront:RemovalOrder', ...
        'Selected Noll terms are absent at radial order %d; spherical Z11 requires order >=4.', ...
        result.Options.RadialOrder);
end
mask=result.Mask & isfinite(result.Processed_nm);
[h,w]=size(mask); [X,Y]=meshgrid(1:w,1:h);
x=(X-result.Pupil(1))/result.Pupil(3);
y=(result.Pupil(2)-Y)/result.Pupil(3);
[A,basisNM]=wfZernikeBasis(x(mask),y(mask),result.Options.RadialOrder);
if ~isequal(nm,basisNM), error('Wavefront:RemovalBasis','Coefficient (n,m) order disagrees with basis.'); end
selected=ismember(indices,removedZernikeIdx);
removedCoefficients=zeros(size(indices));
removedCoefficients(selected)=result.Coefficients.Processed_nm(selected);
difference=nan(h,w); difference(mask)=A*removedCoefficients;
before=result.Processed_nm; after=before-difference;
result.BeforeRemoval_nm=before; result.AfterRemoval_nm=after;
result.Difference_nm=difference;
result.AfterRemovalFitted_nm=result.Fitted_nm-difference;
result.AfterRemovalResidual_nm=after-result.AfterRemovalFitted_nm;
result.removedZernikeIdx=removedZernikeIdx;
result.RequestedRemovalIdx=requestedRemovalIdx;
result.SkippedRemovalIdx=skippedRemovalIdx;
result.RemovalPolicy='Power has priority; skip geometric Noll Z4 when Options.RemoveDefocus is true';
result.GeometricRemovalPerformed=~isempty(removedZernikeIdx);
% Legacy flag means the before/after comparison is available, even if empty.
result.RemovalApplied=true;
result.RemovalConvention='Standard Noll; unit-disk RMS normalized; positive m cosine / negative m sine; nm';
result.Coefficients.NollIndex=indices;
result.Coefficients.GeometricRemoved_nm=removedCoefficients;
result.Coefficients.AfterRemovalCoefficient_nm=result.Coefficients.Processed_nm-removedCoefficients;
lambda=result.Options.Wavelength_nm;
result.Statistics.BeforeRemoval=wfSurfaceStats(before,lambda);
result.Statistics.AfterRemoval=wfSurfaceStats(after,lambda);
result.Statistics.Difference=wfSurfaceStats(difference,lambda);
result.DisplayedSurface='after'; result.Displayed_nm=after;
result.DisplayedStatistics=result.Statistics.AfterRemoval;
end

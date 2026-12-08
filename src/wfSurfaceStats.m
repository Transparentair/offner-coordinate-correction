function s = wfSurfaceStats(matrix, wavelength_nm)
%WFSURFACESTATS Population RMS about the finite-pixel mean, in nm.
% Same definition as legacy wfReconstruct; no N-1 normalization or smoothing.
if nargin<2, wavelength_nm=NaN; end
v=matrix(isfinite(matrix));
if isempty(v), error('Wavefront:NoData','No finite surface pixels.'); end
mu=mean(v); pv=max(v)-min(v); rms=sqrt(mean((v-mu).^2));
s=struct('Count',numel(v),'PV_nm',pv,'RMS_nm',rms,'Mean_nm',mu, ...
    'PV_waves',pv/wavelength_nm,'RMS_waves',rms/wavelength_nm);
end

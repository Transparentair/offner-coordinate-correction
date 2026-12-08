function s=wfResultsModule(result,matrix,displayName)
%WFRESULTSMODULE Metrics for the instrument-style Results panel.
% Power is calculated BEFORE Remove, using the MetroPro reference definition:
% h=C0+C1*x+C2*y+C3*(x^2+y^2); signed Power=C3*R_valid^2.
% Normalized coordinates give identical Power with improved conditioning.
% PV/RMS and Size X/Y describe the CURRENT displayed finite-pixel mask.
if nargin<3, displayName='processed'; end
s=wfSurfaceStats(matrix,result.Options.Wavelength_nm);
s.DisplayedSurface=displayName;
s.PowerSource='Original_nm before all removals; current evaluation pupil';
s.PowerDefinition='Cartesian joint fit 1,x,y,x^2+y^2; signed C3*R_valid^2';
mask=result.Mask & isfinite(result.Original_nm);
[row,col]=find(mask); radius=result.Pupil(3);
x=(col-result.Pupil(1))/radius; y=-(row-result.Pupil(2))/radius;
A=[ones(numel(x),1),x,y,x.^2+y.^2];
s.Power_nm=NaN;
s.PowerRadius_px=max(hypot(x,y))*radius;
if rank(A)==4
    c=A\result.Original_nm(mask);
    s.Power_nm=c(4)*max(x.^2+y.^2);
end
s.Power_waves=s.Power_nm/result.Options.Wavelength_nm;
s.DisplayText=struct('Power',wfFormatWave(s.Power_waves), ...
    'PV',wfFormatWave(s.PV_waves),'RMS',wfFormatWave(s.RMS_waves));
s.PupilNormalization='selected';
if isfield(result.Options,'PupilNormalization'),s.PupilNormalization=result.Options.PupilNormalization;end
s.Wavelength_nm=result.Options.Wavelength_nm;
displayMask=isfinite(matrix)&result.Mask;
[row,col]=find(displayMask);
s.SizeX=(max(col)-min(col)); s.SizeY=(max(row)-min(row));
s.SizeUnit='pixel';
if result.Options.PixelSize_mm>0 && isfinite(result.Options.PixelSize_mm)
    s.SizeX=s.SizeX*result.Options.PixelSize_mm;
    s.SizeY=s.SizeY*result.Options.PixelSize_mm;
    s.SizeUnit='mm';
end
s.SizeDefinition='Valid pixel-center bounding extent (max index-min index)*sampling; no diameter substitution';
end

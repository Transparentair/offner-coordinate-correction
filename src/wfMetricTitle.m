function lines=wfMetricTitle(plotTitle,statistics)
%WFMETRICTITLE Common display only: nm values and nm/wavelength in lambda.
% The wavelength is the same evaluation wavelength used by reconstruction.
lines={plotTitle; sprintf('PV = %.3f nm, RMS = %.3f nm', ...
    statistics.PV_nm,statistics.RMS_nm)};
if isfinite(statistics.PV_waves) && isfinite(statistics.RMS_waves)
    lines{end+1}=sprintf('PV = %.6f λ, RMS = %.6f λ', ...
        statistics.PV_waves,statistics.RMS_waves);
else
    lines{end+1}='波长未提供：λ 指标不可用';
end
end

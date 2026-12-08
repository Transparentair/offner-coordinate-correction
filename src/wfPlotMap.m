function wfPlotMap(ax, result, matrix, plotTitle)
%WFPLOTMAP Display retained camera-row data with physical +Y upward.
cla(ax);
imagesc(ax,result.X,result.Y,matrix,'AlphaData',isfinite(matrix));
set(ax,'YDir','normal','Color',[0.88 0.88 0.88]);
axis(ax,'image'); colorbar(ax); colormap(ax,parula(256));
xlabel(ax,['X (' result.AxisUnit ')']); ylabel(ax,['Y (' result.AxisUnit ')']);
lambda=NaN;
if isfield(result,'Options') && isfield(result.Options,'Wavelength_nm')
    lambda=result.Options.Wavelength_nm;
end
s=wfSurfaceStats(matrix,lambda);
title(ax,wfMetricTitle(plotTitle,s),'Interpreter','none','FontSize',11);
end

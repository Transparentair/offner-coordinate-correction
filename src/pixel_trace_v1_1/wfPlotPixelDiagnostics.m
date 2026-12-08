function fig=wfPlotPixelDiagnostics(corrected)
% 原始高度另图显示；本图只显示坐标非线性，单位为毫米。
d=corrected.Diagnostics;t=d.RadialTable;p=d.PixelTable;
fig=figure('Name','逐像素追迹 1.1：近轴基准与非线性位置偏移','Color','w');
tiledlayout(fig,2,2);colors=lines(4);
nexttile;hold on;
for k=1:4
    q=t(t.FanIndex==k,:);
    plot(q.NormalizedLaunchRadius,q.ActualRadius_mm,'Color',colors(k,:));
end
xlabel('归一化发射光瞳半径');ylabel('实际主镜半径 / mm');grid on;
legend('+Px','+Py','-Px','-Py','Location','best');title('四方向实际位置，不预设轴对称');
nexttile;hold on;
for k=1:4
    q=t(t.FanIndex==k,:);
    plot(q.TheoryRadius_mm,q.ActualRadius_mm-q.TheoryRadius_mm,'Color',colors(k,:));
end
xlabel('近轴理论主镜半径 / mm');ylabel('实际半径 - 理论半径 / mm');grid on;
title('表格同类径向偏移，横轴使用半径');
nexttile;keep=logical(p.TraceValid);
scatter(p.ActualX_mm(keep),p.ActualY_mm(keep),8,p.DeltaMagnitude_mm(keep),'filled');
axis equal;colorbar;xlabel('主镜 X / mm');ylabel('主镜 Y / mm');
title('相对近轴基准的二维位移幅值 / mm');
nexttile;hold on;
for k=1:4
    q=t(t.FanIndex==k,:);
    plot(q.NormalizedLaunchRadius,q.RelativeRadialDistortion_pct,'Color',colors(k,:));
end
xlabel('归一化发射光瞳半径');ylabel('相对近轴理论半径的变化 / %');grid on;
title('非线性指标，不是校正后精度');
end


function R=wfPixelTraceViewTransform(corrected)
% Orthonormal mirror-to-display transform fitted from paired camera/mirror points.
% Both display axes grow right/up; camera file Y increases down.
valid=corrected.Mask;
camera=[corrected.Irregular.CameraX_px(valid),-corrected.Irregular.CameraY_px(valid)];
mirror=[corrected.X_mm(valid),corrected.Y_mm(valid)];
camera=camera-mean(camera,1);
mirror=mirror-mean(mirror,1);
if size(camera,1)<3||rank(camera)<2
    error('Offner:PixelView','有效点不足以确定与相机同向的视图。');
end
linear=camera\mirror;
if rcond(linear)<1e-10
    error('Offner:PixelView','相机和主镜之间无法确定稳定的显示方向。');
end
[U,~,V]=svd(linear);
R=V*U.';
% Preserve exact flips and quarter turns when the fit differs only by roundoff.
axisTransform=round(R);
if norm(R-axisTransform,'fro')<=1e-6,R=axisTransform;end
end


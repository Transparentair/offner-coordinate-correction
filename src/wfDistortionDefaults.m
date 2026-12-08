function c=wfDistortionDefaults(data)
% Defaults are proposals only: RegistrationConfirmed is always false.
c=struct('PixelPitch_mm',[NaN NaN],'CenterCamera_px',[NaN NaN], ...
    'FlipX',false,'FlipY',true,'Rotation_deg',0,'TranslationRET_mm',[0 0], ...
    'RegistrationConfirmed',false,'Evidence','','MirrorDiameter_mm',680, ...
    'MirrorCenter_mm',[0 0],'OutputStep_mm',1,'OutputSampling','original','Interpolation','linear','OutputMode','regular');
if nargin && ~isempty(data)
    c.CenterCamera_px=[mean(data.XCamera_px),mean(data.YCamera_px)];
    p=data.Meta.CameraResolution_m*1e3;
    if isfinite(p)&&p>0,c.PixelPitch_mm=[p p];end
end
end

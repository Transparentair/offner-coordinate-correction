function [out,A]=wfRegisterCoordinates(points,c,direction)
% Camera ABSOLUTE pixel centres ↔ RET mm. Includes crop PhaseOrigin upstream.
% A maps (pixel - CenterCamera_px) to RET, then TranslationRET_mm is added.
if nargin<3,direction='forward';end
validateattributes(points,{'numeric'},{'2d','ncols',2,'real'});
validateattributes(c.PixelPitch_mm,{'numeric'},{'numel',2,'finite','positive'});
validateattributes(c.CenterCamera_px,{'numeric'},{'numel',2,'finite'});
validateattributes(c.TranslationRET_mm,{'numeric'},{'numel',2,'finite'});
validateattributes(c.Rotation_deg,{'numeric'},{'scalar','finite'});
validateattributes(c.FlipX,{'logical'},{'scalar'});
validateattributes(c.FlipY,{'logical'},{'scalar'});
if ~isequal(c.RegistrationConfirmed,true)||strlength(strtrim(string(c.Evidence)))==0
    error('Offner:UnconfirmedRegistration','必须明确确认相机像素与 RET 的标定关系并填写标定依据。');
end
t=c.Rotation_deg*pi/180;R=[cos(t) -sin(t);sin(t) cos(t)];
A=R*diag(reshape(c.PixelPitch_mm,1,2).*[1-2*logical(c.FlipX),1-2*logical(c.FlipY)]);
switch direction
    case 'forward',out=(points-reshape(c.CenterCamera_px,1,2))*A.'+reshape(c.TranslationRET_mm,1,2);
    case 'inverse',out=(points-reshape(c.TranslationRET_mm,1,2))/A.'+reshape(c.CenterCamera_px,1,2);
    otherwise,error('Offner:Direction','Unknown registration direction.');
end
end

function [config,requests]=wfResolveNormalizedRET(job,resultFile)
% The same model run supplies the RET extent. Check every returned target against it.
requests=job.Requests;
config=job.Config;
file=[char(resultFile) '.pupil.csv'];
if ~isfile(file)
    error('Offner:PixelReference','缺少与结果配套的 .pupil.csv（当前模型的 RET 瞳范围）。');
end
p=readtable(file,'VariableNamingRule','preserve');
fields={'JobID','u_min_mm','u_max_mm','v_min_mm','v_max_mm','mirror_radius_mm','angular_samples'};
if height(p)~=1||~all(ismember(fields,p.Properties.VariableNames))|| ...
        any(~isfinite(table2array(p(:,fields))),'all')||p.JobID~=job.JobID||p.angular_samples<4
    error('Offner:PixelReference','RET 瞳范围文件无效或任务号不符。');
end
lo=[p.u_min_mm p.v_min_mm];
hi=[p.u_max_mm p.v_max_mm];
half=(hi-lo)/2;
if any(half<=0)||p.mirror_radius_mm<=0
    error('Offner:PixelReference','RET 面瞳范围或主镜半径无效。');
end
rotation=[cosd(config.Rotation_deg) -sind(config.Rotation_deg); ...
    sind(config.Rotation_deg) cosd(config.Rotation_deg)];
axisCenter=(lo+hi)/2;
axisSigns=1-2*[config.FlipX config.FlipY];
target=(axisCenter+[requests.norm_x requests.norm_y].*axisSigns.*half)*rotation.';
requests.target_u_mm=target(:,1);
requests.target_v_mm=target(:,2);
config.PixelPitch_mm=2*half./diff(job.CameraBounds_px,1,1);
config.TranslationRET_mm=axisCenter*rotation.';
config.NormalizedRETReference=struct('BoundsInCameraAxes_mm',[lo;hi],'AngularSamples',p.angular_samples, ...
    'MirrorRadius_mm',p.mirror_radius_mm,'Method','Current Zemax model traced pupil bounds');
if config.MirrorDiameter_mm==0
    config.MirrorDiameter_mm=2*p.mirror_radius_mm;
elseif abs(config.MirrorDiameter_mm/2-p.mirror_radius_mm)>1e-10
    error('Offner:PixelReference','RET 瞳范围文件的主镜半径与请求不符。');
end
end


function diagnostics=wfPixelTraceDiagnostics(reference,r,job)
% 用两组中心差分真实光线建立局部线性基准；绝不当作物理精度认证。
a=job.Options;
required={'JobID','SampleID','Kind','launch_px','launch_py','ret_x_mm','ret_y_mm', ...
    'mirror_x_mm','mirror_y_mm','valid','ray_error','vignette_surface','stop_surface', ...
    'mirror_surface','ret_surface','wavelength_index','configuration','wavelength_um','field_hx','field_hy'};
if ~all(ismember(required,reference.Properties.VariableNames))||height(reference)~=413|| ...
        any(~isfinite(table2array(reference(:,required))),'all')
    error('Offner:PixelReference','近轴/径向参考文件格式不完整。');
end
reference=sortrows(reference,'SampleID');
if ~isequal(reference.SampleID,(1:413)')||any(reference.JobID~=job.JobID)
    error('Offner:PixelReference','参考文件身份不符或有重复/缺行。');
end
expected=[a.StopSurface a.MirrorSurface a.RETSurface a.WavelengthIndex a.Configuration a.Wavelength_um a.Field(:)'];
state=table2array(reference(:,{'stop_surface','mirror_surface','ret_surface','wavelength_index', ...
    'configuration','wavelength_um','field_hx','field_hy'}));
if any(abs(state-expected)>1e-10,'all')||any(~ismember(reference.valid,[0 1]))
    error('Offner:PixelReference','参考文件光阑、表面、波长、视场或配置与请求不符。');
end
h=a.BaselineStep;
expectedP=[0 0;h 0;-h 0;0 h;0 -h;h/2 0;-h/2 0;0 h/2;0 -h/2];
for k=1:4
    radius=(0:100)'/100;directions=[1 0;0 1;-1 0;0 -1];
    expectedP=[expectedP;radius*directions(k,:)]; %#ok<AGROW>
end
if any(abs([reference.launch_px reference.launch_py]-expectedP)>1e-12,'all')|| ...
        ~isequal(reference.Kind,[zeros(9,1);ones(404,1)])
    error('Offner:PixelReference','参考光线归一化坐标或类别不符。');
end
good=reference.valid==1&reference.ray_error==0&reference.vignette_surface==0;
U=[reference.ret_x_mm reference.ret_y_mm];M=[reference.mirror_x_mm reference.mirror_y_mm];
JU=[(U(2,:)-U(3,:))' (U(4,:)-U(5,:))']/(2*h);
JM=[(M(2,:)-M(3,:))' (M(4,:)-M(5,:))']/(2*h);
JUhalf=[(U(6,:)-U(7,:))' (U(8,:)-U(9,:))']/h;
JMhalf=[(M(6,:)-M(7,:))' (M(8,:)-M(9,:))']/h;
baselineAvailable=all(good(1:9))&&rcond(JU)>=1e-10&&rcond(JUhalf)>=1e-10;
if baselineAvailable
    A=JM/JU;Ahalf=JMhalf/JUhalf;
elseif isfield(a,'NormalizedRET')&&a.NormalizedRET
    % 中心遮挡可使近轴诊断失效，已命中 RET 的直接追迹结果仍可使用。
    A=nan(2);Ahalf=A;
else
    error('Offner:PixelReference','近轴参考不可用，无法定义二维线性基准。');
end
centerU=U(1,:);centerM=M(1,:);
% 使用更细的差分基准。它是局部线性近似，不是全瞳仿射拟合。
theory=centerM+(U-centerU)*Ahalf.';
delta=M-theory;delta(~good,:)=NaN;theory(~good,:)=NaN;
fan=reference(10:end,:);
fan.FanIndex=repelem((1:4)',101);fan.NormalizedLaunchRadius=repmat((0:100)'/100,4,1);
fan.TheoryMirrorX_mm=theory(10:end,1);fan.TheoryMirrorY_mm=theory(10:end,2);
fan.DeltaX_mm=delta(10:end,1);fan.DeltaY_mm=delta(10:end,2);
fan.DeltaMagnitude_mm=vecnorm(delta(10:end,:),2,2);
fan.TheoryRadius_mm=vecnorm(theory(10:end,:)-centerM,2,2);
fan.ActualRadius_mm=vecnorm(M(10:end,:)-centerM,2,2);fan.ActualRadius_mm(~good(10:end))=NaN;
fan.RelativeRadialDistortion_pct=100*(fan.ActualRadius_mm-fan.TheoryRadius_mm)./fan.TheoryRadius_mm;
fan.RelativeRadialDistortion_pct(fan.TheoryRadius_mm<1e-12)=NaN;
pair=[r.ret_x_mm r.ret_y_mm];actual=[r.mirror_x_mm r.mirror_y_mm];
pixelTheory=centerM+(pair-centerU)*Ahalf.';pixelDelta=actual-pixelTheory;
pixelTheory(r.valid~=1,:)=NaN;pixelDelta(r.valid~=1,:)=NaN;
pixels=table(r.RequestID,r.OriginalRow,r.OriginalColumn,pixelTheory(:,1),pixelTheory(:,2), ...
    actual(:,1),actual(:,2),pixelDelta(:,1),pixelDelta(:,2),vecnorm(pixelDelta,2,2),r.valid, ...
    'VariableNames',{'RequestID','OriginalRow','OriginalColumn','TheoryX_mm','TheoryY_mm', ...
    'ActualX_mm','ActualY_mm','DeltaX_mm','DeltaY_mm','DeltaMagnitude_mm','TraceValid'});
pixels.ActualX_mm(r.valid~=1)=NaN;pixels.ActualY_mm(r.valid~=1)=NaN;
validDelta=vecnorm(pixelDelta(r.valid==1,:),2,2);
monotonic=false(1,4);
for k=1:4
    t=fan(fan.FanIndex==k,:);
    monotonic(k)=all(t.valid==1)&all(diff(t.ActualRadius_mm)>0);
end
diagnostics=struct('Version','OffnerPixelDiagnostics-1.1', ...
    'BaselineAvailable',baselineAvailable, ...
    'BaselineMeaning','Finite-difference local linear RET-to-mirror model at launch pupil center', ...
    'CenterRET_mm',centerU,'CenterMirror_mm',centerM,'RETtoMirrorLinear',Ahalf, ...
    'BaselineStep',h,'UsedStep',h/2, ...
    'StepSensitivityRelative',norm(A-Ahalf,'fro')/max(norm(Ahalf,'fro'),eps), ...
    'Reference',reference,'RadialTable',fan,'PixelTable',pixels, ...
    'NonlinearRMS_mm',sqrt(mean(validDelta.^2)),'NonlinearMax_mm',max(validDelta), ...
    'FourFansMonotonic',monotonic,'RadialSymmetryCertified',false, ...
    'RadiusDefinition','Projected local XY radius, never diameter; four launch-pupil meridians', ...
    'AccuracyMeaning','Nonlinearity relative to local linear baseline; NOT correction error');
end


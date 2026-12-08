function result = wfReconstruct(data, options)
%WFRECONSTRUCT Process calibrated height/OPD and fit Zernike polynomials.
% All units inside this function are nm. Nothing is silently smoothed/filled.
if nargin < 2, options = struct; end
defaults = struct('RadialOrder',6,'RemovePiston',true,'RemoveTilt',true, ...
    'RemoveDefocus',false,'UnwrapMode','auto','Quantity','height', ...
    'OPDFactor',2,'Wavelength_nm',data.Meta.Wavelength_m*1e9, ...
    'PixelSize_mm',data.Meta.CameraResolution_m*1e3, ...
    'Pupil',[],'EvaluationMask',[],'PupilNormalization','selected');
names = fieldnames(options);
for i = 1:numel(names)
    if ~isfield(defaults,names{i}), error('Wavefront:Option','Unknown option: %s',names{i}); end
    defaults.(names{i}) = options.(names{i});
end
options = defaults;
if ~any(strcmp(options.PupilNormalization,{'selected','full'}))
    error('Wavefront:Normalization','PupilNormalization must be selected or full.');
end
validateattributes(options.RadialOrder,{'numeric'},{'scalar','integer','>=',0,'<=',10});
validateattributes(options.Wavelength_nm,{'numeric'},{'scalar','real','finite','positive'});
validateattributes(options.OPDFactor,{'numeric'},{'scalar','real','finite','positive'});
if ~ismember(options.Quantity,{'height','opd'}) || ...
        ~ismember(options.UnwrapMode,{'auto','off','on'})
    error('Wavefront:Option','Invalid quantity or unwrap mode.');
end
if options.RemoveDefocus && options.RadialOrder < 2
    error('Wavefront:Order','Defocus requires radial order >= 2.');
end
if options.RemoveTilt && options.RadialOrder < 1
    error('Wavefront:Order','Tilt requires radial order >= 1.');
end
mask = data.Mask & isfinite(data.Phase_rad);
fullMask=mask; % immutable full measurement reference, before any evaluation ROI
if ~isempty(options.EvaluationMask)
    userMask=wfValidateMask(options.EvaluationMask,size(mask));
    mask=mask & userMask;
    if ~any(mask(:)),error('Wavefront:MaskEmpty','掩膜内没有有效相位点。');end
    options.EvaluationMask=userMask;
    % User-confirmed behavior: a hand-drawn mask replaces diameter. The unit
    % disk encloses SELECTED valid data rather than the original full pupil.
    options.Pupil=[];
end
[h,w] = size(mask); [X,Y] = meshgrid(1:w,1:h);
if isempty(options.Pupil)
    [rows,cols] = find(mask);
    cx = (min(cols)+max(cols))/2; cy = (min(rows)+max(rows))/2;
    % Enclosing circle is a reproducible normalization, not a pupil calibration.
    radius = max(hypot(cols-cx,rows-cy));
    if radius <= 0, error('Wavefront:Pupil','Pupil has no spatial extent.'); end
    pupilSource = 'valid-pixel bounding-box center and enclosing radius';
    if ~isempty(options.EvaluationMask)
        pupilSource='custom mask: selected-valid-pixel bounding-box center and enclosing radius';
    end
else
    validateattributes(options.Pupil,{'numeric'},{'vector','numel',3,'real','finite'});
    cx = options.Pupil(1); cy = options.Pupil(2); radius = options.Pupil(3);
    if radius <= 0, error('Wavefront:Pupil','Pupil radius must be positive.'); end
    pupilSource = 'user supplied (local 1-based pixels)';
end
xn = (X-cx)/radius; yn = -(Y-cy)/radius; % physical +Y upward for Zernikes
mask = mask & hypot(xn,yn) <= 1+1e-12;
evaluationPupil=[cx cy radius];
if ~isempty(options.EvaluationMask),evaluationPupil=[];end
if strcmp(options.PupilNormalization,'full')
    % Selection is already resolved above. Only fitting coordinates change;
    % NEVER re-expand or further clip the selected samples in this mode.
    [rows,cols]=find(fullMask);
    cx=(min(cols)+max(cols))/2;cy=(min(rows)+max(rows))/2;
    radius=max(hypot(cols-cx,rows-cy));
    if isempty(radius)||radius<=0,error('Wavefront:Pupil','Full pupil has no spatial extent.');end
    xn=(X-cx)/radius;yn=-(Y-cy)/radius;
    pupilSource='original full valid-pixel pupil; fixed under evaluation-mask changes';
end
termCount = (options.RadialOrder+1)*(options.RadialOrder+2)/2;
if nnz(mask) < max(termCount,6)
    error('Wavefront:Fit','Too few valid pixels for the requested fit.');
end
if nnz(mask)*termCount > 5e7
    error('Wavefront:FitSize','Fit matrix is too large; reduce radial order or pupil size.');
end
unwrap = strcmp(options.UnwrapMode,'on') || ...
    (strcmp(options.UnwrapMode,'auto') && data.Meta.WrappedFlag~=0);
phase = data.Phase_rad;
unwrapInfo = struct('Applied',unwrap,'Components',0,'InconsistentEdges',0);
if unwrap
    [phase,info] = wfUnwrapMasked(phase,mask);
    unwrapInfo.Components = info.Components;
    unwrapInfo.InconsistentEdges = info.InconsistentEdges;
    if info.InconsistentEdges > 0
        error('Wavefront:UnwrapResidues', ...
            'Phase has %d inconsistent edges; flood-fill cannot certify it.',info.InconsistentEdges);
    end
    if info.Components > 1
        error('Wavefront:DisconnectedPhase', ...
            'Wrapped phase has %d components with unknown relative 2*pi offsets. Analyze one connected pupil.',info.Components);
    end
end
scale = options.Wavelength_nm*data.Meta.ScaleFactor*data.Meta.ObliquityFactor/(2*pi);
original = phase*scale;
quantityLabel = 'File height';
if strcmp(options.Quantity,'opd')
    original = original*options.OPDFactor; quantityLabel = 'Converted OPD';
end
original(~mask) = NaN;
[A,nm] = wfZernikeBasis(xn(mask),yn(mask),options.RadialOrder);
values = original(mask);
[Q,T] = qr(A,0); condition = cond(T);
if ~isfinite(condition) || condition > 1e10
    error('Wavefront:IllConditioned','Pupil/fit is ill-conditioned (cond=%g).',condition);
end
coeff = T\(Q.'*values); clear Q T
% Remove piston/tilt/defocus via a separate joint LOW-ORDER fit. This avoids
% subtracting high-order-fit coefficients on incomplete/nonorthogonal pupils.
remove = false(size(coeff));
if options.RemovePiston, remove = remove | nm(:,1)==0; end
if options.RemoveTilt, remove = remove | nm(:,1)==1; end
if options.RemoveDefocus, remove = remove | (nm(:,1)==2 & nm(:,2)==0); end
removed = zeros(size(values)); removedCoefficients = zeros(size(coeff));
if any(remove)
    low = A(:,remove); lowCoefficients = low\values;
    removed = low*lowCoefficients; removedCoefficients(remove) = lowCoefficients;
end
processedValues = values-removed;
processedCoefficients = coeff-removedCoefficients;
fittedValues = A*processedCoefficients;
processed = nan(h,w); fitted = processed; residual = processed; removedMap = processed;
processed(mask) = processedValues; fitted(mask) = fittedValues;
residual(mask) = processedValues-fittedValues; removedMap(mask) = removed;
statistics = struct('Original',stats(values),'Processed',stats(processedValues), ...
    'Residual',stats(processedValues-fittedValues));
sequence = (1:numel(coeff)).';
coefficients = table(sequence,nm(:,1),nm(:,2),coeff,removedCoefficients, ...
    processedCoefficients,coeff/options.Wavelength_nm, ...
    'VariableNames',{'Sequence','n','m','Original_nm','Removed_nm','Processed_nm','Original_waves'});
if isscalar(options.PixelSize_mm) && isfinite(options.PixelSize_mm) && options.PixelSize_mm>0
    xAxis = ((1:w)-cx)*options.PixelSize_mm;
    yAxis = (cy-(1:h))*options.PixelSize_mm; axisUnit = 'mm';
else
    xAxis = (1:w)-cx; yAxis = cy-(1:h); axisUnit = 'pixel';
end
result = struct('Options',options,'QuantityLabel',quantityLabel, ...
    'Pupil',[cx,cy,radius],'PupilSource',pupilSource, ...
    'EvaluationPupil',evaluationPupil,'Mask',mask, ...
    'Original_nm',original,'Processed_nm',processed,'Fitted_nm',fitted, ...
    'Residual_nm',residual,'Removed_nm',removedMap, ...
    'Coefficients',coefficients,'Statistics',statistics,'FitCondition',condition, ...
    'Unwrap',unwrapInfo,'X',xAxis,'Y',yAxis,'AxisUnit',axisUnit);

    function s = stats(v)
        v = v(isfinite(v)); mu = mean(v);
        s = struct('Count',numel(v),'PV_nm',max(v)-min(v), ...
            'RMS_nm',sqrt(mean((v-mu).^2)),'Mean_nm',mu, ...
            'PV_waves',(max(v)-min(v))/options.Wavelength_nm, ...
            'RMS_waves',sqrt(mean((v-mu).^2))/options.Wavelength_nm);
    end
end

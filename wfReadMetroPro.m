function data = wfReadMetroPro(filename, intensityEndian)
%WFREADMETROPRO Read confirmed MetroPro binary formats 1/2/3 without toolboxes.
% Matrices keep camera order: row 1 is at the top; columns increase right.
% intensityEndian: 'auto' (range-based check), 'ieee-be', or 'ieee-le'.
% No phase sign/tilt/system-error correction is applied a second time.
if nargin < 2, intensityEndian = 'auto'; end
if ~ismember(intensityEndian, {'auto','ieee-be','ieee-le'})
    error('Wavefront:Endian','Unknown intensity byte order.');
end
fid = fopen(filename, 'rb', 'ieee-be');
if fid < 0, error('Wavefront:Open','Cannot open file: %s',filename); end
cleanup = onCleanup(@() fclose(fid)); %#ok<NASGU>
fseek(fid,0,'eof'); fileBytes = ftell(fid);
if fileBytes < 834, error('Wavefront:Truncated','File is too short for MetroPro.'); end
meta.Magic = at(0,'uint32'); meta.HeaderFormat = at(4,'int16');
meta.HeaderBytes = at(6,'int32');
if ~ismember(meta.HeaderFormat,1:3) || ...
        meta.Magic ~= hex2dec('881B036E') + meta.HeaderFormat
    error('Wavefront:Format', ...
        'Not a confirmed MetroPro binary format 1/2/3. ASCII/private DAT must use a verified parser.');
end
minHeader = [834 834 4096];
if meta.HeaderBytes < minHeader(meta.HeaderFormat) || meta.HeaderBytes > fileBytes
    error('Wavefront:Header','Invalid/truncated header length.');
end
meta.SoftwareType = at(10,'int16'); meta.SoftwareDate = textAt(12,30);
meta.SoftwareVersion = [at(42,'int16'),at(44,'int16'),at(46,'int16')];
meta.IntensityOrigin = [at(48,'int16'),at(50,'int16')];
meta.IntensityWidth = at(52,'int16'); meta.IntensityHeight = at(54,'int16');
meta.IntensityBuckets = at(56,'int16'); meta.IntensityRange = at(58,'int16');
meta.IntensityBytes = at(60,'int32');
meta.PhaseOrigin = [at(64,'int16'),at(66,'int16')];
meta.PhaseWidth = at(68,'int16'); meta.PhaseHeight = at(70,'int16');
meta.PhaseBytes = at(72,'int32'); meta.TimestampUnix = at(76,'uint32');
meta.Comment = textAt(80,82); meta.Source = at(162,'int16');
meta.ScaleFactor = at(164,'single'); meta.Wavelength_m = at(168,'single');
meta.NumericalAperture = at(172,'single'); meta.ObliquityFactor = at(176,'single');
meta.Magnification = at(180,'single'); meta.CameraResolution_m = at(184,'single');
meta.PhaseResolutionTag = at(218,'int16'); meta.DataSign = at(232,'int16');
meta.CameraSize = [at(234,'int16'),at(236,'int16')];
meta.ObjectiveName = textAt(246,12); meta.PartName = textAt(258,40);
meta.SubtractSystemError = at(302,'int16'); meta.PartSerial = textAt(320,40);
meta.RemoveTiltBias = at(364,'int16'); meta.WrappedFlag = at(374,'int16');
meta.PixelWidth_m = at(486,'single'); meta.PixelHeight_m = at(490,'single');
tag = meta.PhaseResolutionTag;
if ~ismember(tag,0:2) || (meta.HeaderFormat == 1 && tag == 2)
    error('Wavefront:Resolution','Unsupported phase resolution tag: %g',tag);
end
resolution = [4096 32768 131072]; meta.CountsPerFringe = resolution(tag+1);
if meta.PhaseWidth <= 0 || meta.PhaseHeight <= 0 || ...
        meta.PhaseBytes ~= 4*meta.PhaseWidth*meta.PhaseHeight
    error('Wavefront:Dimensions','Phase dimensions and byte count disagree, or phase is absent.');
end
nb = meta.IntensityBuckets;
if meta.IntensityBytes == 0
    if meta.IntensityWidth < 0 || meta.IntensityHeight < 0 || nb < 0
        error('Wavefront:Dimensions','Negative intensity dimensions.');
    end
else
    if nb == 0, nb = 1; end % Some compatible writers encode one frame as zero.
    if meta.IntensityWidth <= 0 || meta.IntensityHeight <= 0 || nb <= 0 || ...
            meta.IntensityBytes ~= 2*meta.IntensityWidth*meta.IntensityHeight*nb
        error('Wavefront:Dimensions','Intensity dimensions and byte count disagree.');
    end
end
expectedBytes = meta.HeaderBytes + meta.IntensityBytes + meta.PhaseBytes;
if meta.IntensityBytes < 0 || expectedBytes > fileBytes
    error('Wavefront:Truncated','Payload is truncated; zero padding is intentionally forbidden.');
end
if meta.PhaseWidth*meta.PhaseHeight > 5e7 || meta.IntensityBytes > 2e8
    error('Wavefront:Size','File exceeds this desktop reader memory limit.');
end
if any(~isfinite([meta.Wavelength_m,meta.ScaleFactor,meta.ObliquityFactor])) || ...
        any([meta.Wavelength_m,meta.ScaleFactor,meta.ObliquityFactor] <= 0)
    error('Wavefront:Units','Missing/invalid wavelength or conversion factors.');
end
meta.FileBytes = fileBytes; meta.TrailingBytes = fileBytes-expectedBytes;
meta.PhaseDataOffset = meta.HeaderBytes+meta.IntensityBytes; % zero-based bytes
meta.StorageOrder = 'row-major, camera Y increases downward';
meta.InvalidPhaseThreshold = hex2dec('7FFFFFF8');
meta.Height_nm_per_count = meta.Wavelength_m*1e9*meta.ScaleFactor* ...
    meta.ObliquityFactor/meta.CountsPerFringe;
fseek(fid,0,'bof'); rawHeader = fread(fid,meta.HeaderBytes,'*uint8');
intensity = []; meta.IntensityEndian = 'absent'; meta.IntensityEndianAmbiguous = false;
if meta.IntensityBytes > 0
    fseek(fid,meta.HeaderBytes,'bof');
    be = fread(fid,meta.IntensityBytes/2,'*uint16',0,'ieee-be');
    if numel(be)*2 ~= meta.IntensityBytes, error('Wavefront:Truncated','Short intensity read.'); end
    if strcmp(intensityEndian,'auto')
        le = swapbytes(be);
        beOK = all(double(be) <= meta.IntensityRange);
        leOK = all(double(le) <= meta.IntensityRange);
        if beOK && ~leOK, intensityEndian = 'ieee-be';
        elseif leOK && ~beOK, intensityEndian = 'ieee-le';
        elseif isequal(be,le), intensityEndian = 'ieee-be';
        else
            % Phase analysis is still valid; intensity ambiguity must be resolved explicitly.
            meta.IntensityEndianAmbiguous = true;
            error('Wavefront:IntensityEndian', ...
                'Intensity endian cannot be inferred from range. Select big/little endian explicitly.');
        end
    end
    if strcmp(intensityEndian,'ieee-le'), be = swapbytes(be); end
    intensity = permute(reshape(be,meta.IntensityWidth,meta.IntensityHeight,nb),[2 1 3]);
    meta.IntensityEndian = intensityEndian;
end
fseek(fid,meta.PhaseDataOffset,'bof');
counts = fread(fid,meta.PhaseWidth*meta.PhaseHeight,'*int32',0,'ieee-be');
if numel(counts)*4 ~= meta.PhaseBytes, error('Wavefront:Truncated','Short phase read.'); end
counts = reshape(counts,meta.PhaseWidth,meta.PhaseHeight).';
mask = double(counts) < meta.InvalidPhaseThreshold;
if ~any(mask(:)), error('Wavefront:NoData','No valid phase pixels.'); end
height = double(counts)*meta.Height_nm_per_count; height(~mask) = NaN;
phase = double(counts)*2*pi/meta.CountsPerFringe; phase(~mask) = NaN;
data = struct('Filename',char(filename),'Meta',meta,'RawHeader',rawHeader, ...
    'RawCounts',counts,'Mask',mask,'Height_nm',height, ...
    'Phase_rad',phase,'Intensity',intensity);
% Coordinates refer to the original camera, not the cropped matrix origin.
data.XCamera_px = meta.PhaseOrigin(1)+(0:meta.PhaseWidth-1);
data.YCamera_px = meta.PhaseOrigin(2)+(0:meta.PhaseHeight-1);

    function value = at(offset,precision)
        fseek(fid,offset,'bof'); [value,count] = fread(fid,1,precision);
        if count ~= 1, error('Wavefront:Header','Missing header field at byte %d.',offset); end
    end
    function value = textAt(offset,n)
        fseek(fid,offset,'bof'); bytes = fread(fid,n,'*uint8').';
        value = strtrim(char(bytes(bytes~=0)));
    end
end

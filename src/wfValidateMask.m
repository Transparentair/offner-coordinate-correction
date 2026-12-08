function mask=wfValidateMask(mask,expectedSize)
%WFVALIDATEMASK Binary logical mask in the local phase matrix, rows downward.
if ~isequal(size(mask),expectedSize)
    error('Wavefront:MaskSize','掩膜尺寸必须与相位矩阵一致（%d×%d）。',expectedSize(1),expectedSize(2));
end
if ~(islogical(mask)||isnumeric(mask)) || ~isreal(mask) || ...
        any(~isfinite(mask(:))) || any(mask(:)~=0 & mask(:)~=1)
    error('Wavefront:MaskValues','掩膜必须是有限的逻辑值或0/1矩阵。');
end
mask=logical(mask);
end

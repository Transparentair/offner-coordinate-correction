function text=wfFormatWave(waves)
%WFFORMATWAVE Decimal lambda followed by signed unit-numerator notation.
% Display only. Inverse is computed from full precision, never rounded waves.
if ~isfinite(waves),text='不可用';return;end
signText='';if waves<0,signText='-';end
if waves==0
    inverse='∞';
else
    denominator=1/abs(waves);
    if isinf(denominator),inverse='∞';
    elseif denominator>=1 && denominator<1e5,inverse=sprintf('%.2f',denominator);
    else,inverse=sprintf('%.5g',denominator);end
end
text=sprintf('%.6f λ (%s1/%s λ)',waves,signText,inverse);
end

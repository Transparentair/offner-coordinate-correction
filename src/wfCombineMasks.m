function output=wfCombineMasks(current,shape,operation)
%WFCOMBINEMASKS Binary set operations, with no morphology or interpolation.
switch char(operation)
    case 'replace',output=shape;
    case 'union',output=current|shape;
    case 'intersect',output=current&shape;
    case 'subtract',output=current&~shape;
    otherwise,error('Wavefront:MaskOperation','未知掩膜组合操作。');
end
end

function q=wfForwardPupilRequests(divisions)
% Even lattice indices are anchors. Odd pairs are independent check rays.
axisValues=linspace(-1,1,4*divisions+1);
[px,py]=meshgrid(axisValues);
[col,row]=meshgrid(0:4*divisions);
send=mod(row+col,2)==0 & px.^2+py.^2<=1+1e-12;
q=table((1:nnz(send))',row(send)+1,col(send)+1,px(send),py(send), ...
    'VariableNames',{'RequestID','OriginalRow','OriginalColumn','launch_px','launch_py'});
end

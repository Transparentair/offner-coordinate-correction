function report=validatePixelTraceDisplay(sessionFile,resultFile)
% Verify display-only orientation and spatial sampling from a real paired job.
root=fileparts(mfilename('fullpath'));
addpath(fullfile(root,'pixel_trace_v1_1'),'-begin');
corrected=wfImportPixelTrace(sessionFile,resultFile);
snapshot=corrected;
R=wfPixelTraceViewTransform(corrected);
assert(norm(R+eye(2),'fro')<.001);
ids=find(corrected.Mask);
first=ids(1:round(numel(ids)/100):end);
physical=[corrected.X_mm(first),corrected.Y_mm(first)];
viewXY=physical*R;
assert(max(abs(viewXY*R.'-physical),[],'all')<1e-10);
p=corrected.Diagnostics.PixelTable;
sample=wfSelectSpatialTraceSamples(p.TheoryX_mm,p.TheoryY_mm);
assert(numel(sample)>500&&numel(sample)<=27^2);
assert(all(p.TraceValid(sample)==1));
xy=[p.TheoryX_mm(sample),p.TheoryY_mm(sample)];
reverse=(height(p):-1:1)';
flipped=wfSelectSpatialTraceSamples(p.TheoryX_mm(reverse),p.TheoryY_mm(reverse));
assert(isequal(xy,[p.TheoryX_mm(reverse(flipped)),p.TheoryY_mm(reverse(flipped))]));
assert(isequaln(corrected,snapshot));
report=struct('Passed',true,'MatchedSamples',nnz(corrected.Mask), ...
    'PhysicalToCameraDisplay',R,'DisplayedArrows',numel(sample), ...
    'TraceUnchanged',true,'SamplingIndependentOfRowOrder',true,'GraphicsValidated',false);
disp(report);
end


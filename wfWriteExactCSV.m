function wfWriteExactCSV(matrix,filename,headers)
% 17 significant decimal digits preserve IEEE double values on CSV reload.
% Chunked row-major output, no interpolation or rounding to display precision.
if nargin<3,headers={};end
validateattributes(matrix,{'numeric','logical'},{'real','2d'});
if exist(filename,'file'),error('Offner:ExportExists','CSV already exists.');end
fid=fopen(filename,'w','n','UTF-8');if fid<0,error('Offner:Export','Cannot write %s',filename);end
cleanup=onCleanup(@() fclose(fid));
if ~isempty(headers)
    assert(numel(headers)==size(matrix,2));fprintf(fid,'%s\n',strjoin(headers,','));
end
width=size(matrix,2);if width==0,return;end
format=[repmat('%.17g,',1,width-1) '%.17g\n'];
step=max(1,floor(2e5/width));
for row=1:step:size(matrix,1)
    fprintf(fid,format,matrix(row:min(row+step-1,end),:).');
end
end

function [file,valid]=wfResolveTraceMacro(projectRoot,preferredFile,forward)
% Resolve the configured macro, or the copy relative to the current program.
if nargin<3,forward=false;end
schema='OffnerPixelTrace-normalized-RET-3';
if forward,schema='OffnerForwardGrid-4';end
if nargin<2||isempty(preferredFile)
    file=fullfile(projectRoot,'normalized_ret','OffnerPixelTrace.ZPL');
else
    file=char(preferredFile);
end
[~,~,extension]=fileparts(file);
valid=false;
if ~strcmpi(extension,'.zpl')||~isfile(file)
    return
end
fid=fopen(file,'rb');
if fid<0,return;end
finish=onCleanup(@() fclose(fid));
bytes=fread(fid,Inf,'*uint8').';
if numel(bytes)>=2&&isequal(bytes(1:2),uint8([255 254]))
    source=native2unicode(bytes(3:end),'UTF-16LE');
elseif numel(bytes)>=2&&isequal(bytes(1:2),uint8([254 255]))
    source=native2unicode(bytes(3:end),'UTF-16BE');
else
    % The protocol marker is plain ASCII in UTF-8 or an ANSI script.
    source=char(bytes);
end
marker=['(?m)^[ \t]*PRINT[ \t]+"schema=' schema '"[ \t\r]*$'];
valid=~isempty(regexpi(source,marker,'once'));
end


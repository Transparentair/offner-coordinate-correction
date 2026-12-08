classdef WavefrontMaskEditor < handle
    %WAVEFRONTMASKEDITOR Toolbox-free full-image mouse mask editor.
    % Public addShape coordinates are LOCAL phase pixels, 1-based columns/rows.
    % Mouse/display coordinates are original zero-based camera pixels; origin
    % conversion is applied exactly once, independent of phase/intensity view.
    properties (SetAccess=private)
        UIFigure
        DraftMask
        Definition
    end
    properties (Access=private)
        Data
        ApplyCallback
        C
        Ax
        Overlay
        Preview
        History={}
        Armed=false
        Dragging=false
        Points=[]
        Start=[]
    end
    methods
        function editor=WavefrontMaskEditor(data,mask,definition,callback)
            editor.Data=data;editor.ApplyCallback=callback;
            if isempty(mask),mask=true(size(data.Mask));end
            editor.DraftMask=mask;editor.Definition=definition;
            editor.UIFigure=uifigure('Name','完整干涉图：掩膜编辑','Position',[140 80 1140 850]);
            editor.UIFigure.CloseRequestFcn=@(~,~) delete(editor);
            editor.UIFigure.WindowButtonMotionFcn=@(~,~) editor.mouseMoved();
            editor.UIFigure.WindowButtonUpFcn=@(~,~) editor.mouseReleased();
            editor.UIFigure.WindowKeyPressFcn=@(~,event) editor.keyPressed(event);
            root=uigridlayout(editor.UIFigure,[4 1]);root.RowHeight={36,36,52,'1x'};
            top=uigridlayout(root,[1 6]);top.ColumnWidth={55,'1x',55,'1x',55,'1x'};
            top.Padding=[0 0 0 0];
            uilabel(top,'Text','底图');
            views={'完整相位图'};if ~isempty(data.Intensity),views{end+1}='完整强度图';end
            editor.C.View=uidropdown(top,'Items',views,'Tag','MaskEditorView', ...
                'ValueChangedFcn',@(~,~) editor.render());
            uilabel(top,'Text','形状');
            editor.C.Shape=uidropdown(top,'Items',{'圆形','矩形','椭圆','多边形'},'Tag','MaskEditorShape', ...
                'ValueChangedFcn',@(~,~) editor.cancelDrawing());
            uilabel(top,'Text','操作');
            editor.C.Operation=uidropdown(top,'Items',{'替换范围','添加区域（并集）','只保留交集','排除此区域'}, ...
                'Tag','MaskEditorOperation');
            buttons=uigridlayout(root,[1 7]);buttons.ColumnWidth={'1x','1x','1x','1x','1x','1x','1x'};
            buttons.Padding=[0 0 0 0];
            editor.button(buttons,'开始绘制','MaskStartDrawing',@() editor.startDrawing());
            editor.button(buttons,'完成多边形','MaskFinishPolygon',@() editor.finishPolygon());
            editor.button(buttons,'撤销','MaskUndo',@() editor.undo());
            editor.button(buttons,'全图范围','MaskResetFull',@() editor.resetFull());
            editor.button(buttons,'仅应用','MaskApply',@() editor.applyMask(false));
            editor.button(buttons,'应用并重算','MaskApplyRecalculate',@() editor.applyMask(true));
            editor.button(buttons,'关闭','MaskEditorClose',@() delete(editor));
            editor.C.Status=uilabel(root,'WordWrap','on','Tag','MaskEditorStatus');
            editor.Ax=uiaxes(root,'Tag','MaskEditorAxes');
            editor.render();
        end
        function delete(editor)
            if ~isempty(editor.UIFigure)&&isvalid(editor.UIFigure),delete(editor.UIFigure);end
        end
        function addShape(editor,shape,geometry,operation)
            if nargin<4,operation='replace';end
            selected=wfShapeMask(size(editor.Data.Mask),shape,geometry);
            next=wfCombineMasks(editor.DraftMask,selected,operation);
            if ~any(next(:)&editor.Data.Mask(:))
                error('Wavefront:MaskEmpty','该操作后没有有效相位点；草稿保持不变。');
            end
            editor.pushHistory();editor.DraftMask=next;
            rule=struct('Shape',char(shape),'Geometry',geometry,'Operation',char(operation));
            if strcmp(operation,'replace'),editor.Definition.Rules={rule};
            else,editor.Definition.Rules{end+1}=rule;end
            editor.cancelDrawing();editor.updateOverlay();
        end
        function undo(editor)
            editor.cancelDrawing();
            if isempty(editor.History),return;end
            previous=editor.History{end};editor.History(end)=[];
            editor.DraftMask=previous.Mask;editor.Definition=previous.Definition;editor.updateOverlay();
        end
        function applyMask(editor,recalculate)
            if nargin<2,recalculate=false;end
            if editor.Armed,error('Wavefront:MaskDrawing','请先完成或取消当前图形。');end
            editor.ApplyCallback(editor.DraftMask,editor.Definition,recalculate);
            editor.updateOverlay();
        end
        function startDrawing(editor)
            editor.cancelDrawing();editor.Armed=true;editor.UIFigure.Pointer='crosshair';
            editor.C.Status.Text='正在绘制：圆形从圆心拖至边缘；矩形/椭圆拖两个对角；多边形逐点单击，Enter或“完成多边形”结束。Esc取消当前图形。';
        end
        function finishPolygon(editor)
            if ~editor.Armed||~strcmp(editor.C.Shape.Value,'多边形'),return;end
            if size(editor.Points,1)<3,error('Wavefront:MaskGeometry','多边形至少需要三个顶点。');end
            editor.addShape('polygon',editor.toLocal(editor.Points),editor.operation());
        end
        function resetFull(editor)
            editor.pushHistory();editor.DraftMask=true(size(editor.DraftMask));
            editor.Definition=struct('Rules',{{}},'Source','full phase grid');
            editor.cancelDrawing();editor.updateOverlay();
        end
    end
    methods (Access=private)
        function button(editor,parent,text,tag,callback)
            uibutton(parent,'Text',text,'Tag',tag,'ButtonPushedFcn',@(~,~) editor.safe(callback));
        end
        function safe(editor,callback)
            try,callback();catch err,uialert(editor.UIFigure,err.message,'掩膜操作');end
        end
        function render(editor)
            editor.cancelDrawing();cla(editor.Ax);hold(editor.Ax,'off');
            if strcmp(editor.C.View.Value,'完整强度图')
                origin=editor.Data.Meta.IntensityOrigin;
                frame=double(editor.Data.Intensity(:,:,1));
                image=imagesc(editor.Ax,origin(1)+(0:size(frame,2)-1),origin(2)+(0:size(frame,1)-1),frame);
                colormap(editor.Ax,gray(256));
            else
                image=imagesc(editor.Ax,editor.Data.XCamera_px,editor.Data.YCamera_px, ...
                    editor.Data.Height_nm,'AlphaData',editor.Data.Mask);
                colormap(editor.Ax,parula(256));
            end
            image.Tag='MaskBackgroundFrame';image.ButtonDownFcn=@(~,~) editor.mousePressed();
            editor.Ax.ButtonDownFcn=@(~,~) editor.mousePressed();
            editor.Ax.YDir='reverse';editor.Ax.Color=[.88 .88 .88];axis(editor.Ax,'image');
            disableDefaultInteractivity(editor.Ax);
            if ~isempty(editor.Ax.Toolbar),editor.Ax.Toolbar.Visible='off';end
            xlabel(editor.Ax,'camera X (pixel)');ylabel(editor.Ax,'camera Y (pixel)');
            title(editor.Ax,'完整原始数据（未按评价直径裁剪）；绿色为保留区，灰色/无相位区不参与计算');
            hold(editor.Ax,'on');
            colors=zeros([size(editor.DraftMask),3]);colors(:,:,2)=.9;colors(:,:,1)=.1;
            editor.Overlay=imagesc(editor.Ax,editor.Data.XCamera_px,editor.Data.YCamera_px,colors, ...
                'AlphaData',.22*double(editor.DraftMask&editor.Data.Mask),'Tag','MaskOverlay');
            editor.Overlay.HitTest='off';editor.Overlay.PickableParts='none';
            editor.Preview=plot(editor.Ax,NaN,NaN,'r-','LineWidth',1.8,'HitTest','off','PickableParts','none');
            editor.updateOverlay();
        end
        function updateOverlay(editor)
            if ~isempty(editor.Overlay)&&isgraphics(editor.Overlay)
                editor.Overlay.AlphaData=.22*double(editor.DraftMask&editor.Data.Mask);
                delete(findall(editor.Ax,'Tag','MaskBoundary'));
                [~,boundary]=contour(editor.Ax,editor.Data.XCamera_px,editor.Data.YCamera_px, ...
                    double(editor.DraftMask&editor.Data.Mask),[.5 .5], ...
                    'LineColor',[0 .55 .1],'LineWidth',1.5,'Tag','MaskBoundary');
                boundary.HitTest='off';boundary.PickableParts='none';
            end
            editor.C.Status.Text=sprintf('草稿：%d / %d 个原有效相位点。修改暂存，点击“仅应用”或“应用并重算”才传回主程序。', ...
                nnz(editor.DraftMask&editor.Data.Mask),nnz(editor.Data.Mask));
        end
        function pushHistory(editor)
            editor.History{end+1}=struct('Mask',editor.DraftMask,'Definition',editor.Definition);
            if numel(editor.History)>30,editor.History(1)=[];end
        end
        function cancelDrawing(editor)
            editor.Armed=false;editor.Dragging=false;editor.Points=[];editor.Start=[];
            editor.UIFigure.Pointer='arrow';
            if ~isempty(editor.Preview)&&isgraphics(editor.Preview),editor.Preview.XData=NaN;editor.Preview.YData=NaN;end
        end
        function point=mousePoint(editor)
            p=editor.Ax.CurrentPoint;point=p(1,1:2);
        end
        function mousePressed(editor)
            if ~editor.Armed,return;end
            point=editor.mousePoint();
            if strcmp(editor.C.Shape.Value,'多边形')
                editor.Points(end+1,:)=point;editor.drawPreview();
            else
                editor.Start=point;editor.Points=[point;point];editor.Dragging=true;
            end
        end
        function mouseMoved(editor)
            if editor.Dragging
                editor.Points=[editor.Start;editor.mousePoint()];editor.drawPreview();
            end
        end
        function mouseReleased(editor)
            if ~editor.Dragging,return;end
            editor.Points=[editor.Start;editor.mousePoint()];editor.Dragging=false;
            points=editor.toLocal(editor.Points);name=editor.shape();
            if strcmp(name,'circle')
                geometry=[points(1,:),norm(points(2,:)-points(1,:))];
            elseif strcmp(name,'rectangle')
                geometry=[min(points,[],1),abs(points(2,:)-points(1,:))];
            else
                geometry=[mean(points,1),abs(points(2,:)-points(1,:))/2];
            end
            editor.safe(@() editor.addShape(name,geometry,editor.operation()));
        end
        function drawPreview(editor)
            points=editor.Points;if isempty(points),return;end
            switch editor.shape()
                case 'circle'
                    t=linspace(0,2*pi,181);r=norm(points(end,:)-points(1,:));
                    points=points(1,:)+r*[cos(t(:)),sin(t(:))];
                case 'ellipse'
                    t=linspace(0,2*pi,181);r=abs(points(end,:)-points(1,:))/2;
                    points=mean(points,1)+[r(1)*cos(t(:)),r(2)*sin(t(:))];
                case 'rectangle'
                    lo=min(points,[],1);hi=max(points,[],1);
                    points=[lo;hi(1) lo(2);hi;lo(1) hi(2);lo];
            end
            editor.Preview.XData=points(:,1);editor.Preview.YData=points(:,2);
        end
        function shape=shape(editor)
            names={'circle','rectangle','ellipse','polygon'};
            shape=names{find(strcmp(editor.C.Shape.Value,editor.C.Shape.Items),1)};
        end
        function op=operation(editor)
            ops={'replace','union','intersect','subtract'};
            op=ops{find(strcmp(editor.C.Operation.Value,editor.C.Operation.Items),1)};
        end
        function points=toLocal(editor,points)
            points=points-editor.Data.Meta.PhaseOrigin+1;
        end
        function keyPressed(editor,event)
            if strcmp(event.Key,'escape'),editor.cancelDrawing();editor.updateOverlay();
            elseif strcmp(event.Key,'return'),editor.safe(@() editor.finishPolygon());
            elseif strcmp(event.Key,'backspace')&&~isempty(editor.Points)
                editor.Points(end,:)=[];editor.drawPreview();
            end
        end
    end
end

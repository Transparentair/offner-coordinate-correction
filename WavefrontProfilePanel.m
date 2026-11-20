classdef WavefrontProfilePanel < handle
    % ZYGO-like horizontal/vertical profile viewer inside the existing app.
    % Each plotted point is an existing matrix sample; holes stay NaN gaps.
    properties (SetAccess=private)
        Profiles=[]
        Row=1
        Column=1
    end
    properties (Access=private)
        DataGetter
        ResultGetter
        C=struct
        AxMap
        AxHorizontal
        AxVertical
        Status
    end
    methods
        function obj=WavefrontProfilePanel(parent,dataGetter,resultGetter)
            obj.DataGetter=dataGetter;obj.ResultGetter=resultGetter;
            root=uigridlayout(parent,[3 2]);root.RowHeight={76,'1x',44};root.ColumnWidth={'1x','1.4x'};
            controls=uigridlayout(root,[2 6]);controls.Layout.Column=[1 2];
            controls.RowHeight={22,32};controls.ColumnWidth={'2x',80,80,80,110,'2x'};
            labels={'截线来源','高度单位','水平截线：行','垂直截线：列','',''};
            for k=1:6,l=uilabel(controls,'Text',labels{k});l.Layout.Row=1;l.Layout.Column=k;end
            obj.C.Source=uidropdown(controls,'Items',{'原始文件'},'Tag','ProfileSource', ...
                'ValueChangedFcn',@(~,~) obj.refresh());obj.place(obj.C.Source,2,1);
            obj.C.Unit=uidropdown(controls,'Items',{'λ / wave','nm'},'Tag','ProfileHeightUnit', ...
                'ValueChangedFcn',@(~,~) obj.refresh());obj.place(obj.C.Unit,2,2);
            obj.C.Row=uieditfield(controls,'numeric','Value',1,'RoundFractionalValues','on', ...
                'Tag','ProfileRow','ValueChangedFcn',@(~,~) obj.setSelection(obj.C.Row.Value,obj.Column));obj.place(obj.C.Row,2,3);
            obj.C.Column=uieditfield(controls,'numeric','Value',1,'RoundFractionalValues','on', ...
                'Tag','ProfileColumn','ValueChangedFcn',@(~,~) obj.setSelection(obj.Row,obj.C.Column.Value));obj.place(obj.C.Column,2,4);
            b=uibutton(controls,'Text','矩阵中心截线','Tag','ProfileCentre','ButtonPushedFcn',@(~,~) obj.refresh(true));obj.place(b,2,5);
            l=uilabel(controls,'Text','点击左图选截线；孔洞断线，保留原采样值。','WordWrap','on','FontSize',11);obj.place(l,2,6);
            obj.AxMap=uiaxes(root,'Tag','ProfileMapAxes');obj.place(obj.AxMap,2,1);
            lines=uigridlayout(root,[2 1]);obj.place(lines,2,2);
            obj.AxHorizontal=uiaxes(lines,'Tag','ProfileHorizontalAxes');
            obj.AxVertical=uiaxes(lines,'Tag','ProfileVerticalAxes');
            obj.Status=uilabel(root,'Text','解析 DAT 后可直接查看截线。','WordWrap','on','FontSize',11);
            obj.place(obj.Status,3,[1 2]);obj.refresh(true);
        end
        function refresh(obj,reset)
            if nargin<2,reset=false;end
            d=obj.DataGetter();r=obj.ResultGetter();
            if isempty(d)
                obj.Profiles=[];cla(obj.AxMap);cla(obj.AxHorizontal);cla(obj.AxVertical);
                obj.C.Row.Enable='off';obj.C.Column.Enable='off';
                obj.Status.Text='请先解析 DAT；无需执行重建即可查看原始文件截线。';return
            end
            [h,w]=size(d.Mask);
            if reset,obj.Row=round((h+1)/2);obj.Column=round((w+1)/2);end
            obj.Row=min(max(obj.Row,1),h);obj.Column=min(max(obj.Column,1),w);
            obj.C.Row.Limits=[1 max(2,h)];obj.C.Column.Limits=[1 max(2,w)];
            obj.C.Row.Value=obj.Row;obj.C.Column.Value=obj.Column;
            obj.C.Row.Enable='on';obj.C.Column.Enable='on';
            previous=obj.C.Source.Value;
            if isempty(r),obj.C.Source.Items={'原始文件'};
            else,obj.C.Source.Items={'原始文件','当前处理面形'};end
            if ismember(previous,obj.C.Source.Items),obj.C.Source.Value=previous;end
            z=d.Height_nm;lambda=d.Meta.Wavelength_m*1e9;source='原始文件标定数值';
            if strcmp(obj.C.Source.Value,'当前处理面形')&&~isempty(r)
                z=r.Processed_nm;if isfield(r,'Displayed_nm'),z=r.Displayed_nm;end
                lambda=r.Options.Wavelength_nm;source=r.QuantityLabel;
                if isfield(r,'DisplayedSurface'),source=[source ' / ' r.DisplayedSurface];end
            end
            obj.Profiles=wfSurfaceProfiles(d,z,obj.Row,obj.Column);
            mask=d.Mask&isfinite(z);cla(obj.AxMap);
            image=imagesc(obj.AxMap,d.XCamera_px,d.YCamera_px,z,'AlphaData',mask);
            image.ButtonDownFcn=@(~,e) obj.selectCameraPoint(e.IntersectionPoint(1),e.IntersectionPoint(2));
            axis(obj.AxMap,'image');set(obj.AxMap,'YDir','reverse','Color',[.88 .88 .88]);
            xlabel(obj.AxMap,'camera X (px)');ylabel(obj.AxMap,'camera Y (px)');
            colorbar(obj.AxMap);title(obj.AxMap,[source ' (nm)'],'Interpreter','none','FontSize',11);
            hold(obj.AxMap,'on');
            a=xline(obj.AxMap,d.XCamera_px(obj.Column),'g--');b=yline(obj.AxMap,d.YCamera_px(obj.Row),'g--');
            a.PickableParts='none';b.PickableParts='none';hold(obj.AxMap,'off');
            factor=1;unit='nm';if strcmp(obj.C.Unit.Value,'λ / wave'),factor=1/lambda;unit='wave';end
            obj.plotLine(obj.AxHorizontal,obj.Profiles.Horizontal,factor,unit, ...
                sprintf('水平截线：原矩阵第 %d 行',obj.Row),'X');
            obj.plotLine(obj.AxVertical,obj.Profiles.Vertical,factor,unit, ...
                sprintf('垂直截线：原矩阵第 %d 列',obj.Column),'Y');
            obj.Status.Text=sprintf('相机选点=(%.0f, %.0f) px；λ=%.8g nm。截线逐点取自原矩阵，无插值/平滑；mm 轴以矩阵中心为显示原点，不代表已标定的主镜原点。', ...
                obj.Profiles.CameraPixel,lambda);
        end
        function profiles=setSelection(obj,row,column)
            d=obj.DataGetter();if isempty(d),error('Wavefront:NoFile','请先解析 DAT。');end
            validateattributes(row,{'numeric'},{'scalar','integer','>=',1,'<=',size(d.Mask,1)});
            validateattributes(column,{'numeric'},{'scalar','integer','>=',1,'<=',size(d.Mask,2)});
            obj.Row=row;obj.Column=column;obj.refresh();profiles=obj.Profiles;
        end
        function selectCameraPoint(obj,x,y)
            d=obj.DataGetter();if isempty(d),return;end
            col=round(x-d.Meta.PhaseOrigin(1)+1);row=round(y-d.Meta.PhaseOrigin(2)+1);
            if row<1||row>size(d.Mask,1)||col<1||col>size(d.Mask,2),return;end
            obj.setSelection(row,col);
        end
        function setSource(obj,source)
            if strcmp(source,'raw'),obj.C.Source.Value='原始文件';
            elseif strcmp(source,'current')&&~isempty(obj.ResultGetter())
                obj.C.Source.Items={'原始文件','当前处理面形'};obj.C.Source.Value='当前处理面形';
            else,error('Wavefront:ProfileSource','当前处理面形尚未生成。');end
            obj.refresh();
        end
        function setUnits(obj,unit)
            if strcmp(unit,'nm'),obj.C.Unit.Value='nm';
            elseif strcmp(unit,'waves'),obj.C.Unit.Value='λ / wave';
            else,error('Wavefront:ProfileUnit','Use nm or waves.');end
            obj.refresh();
        end
    end
    methods (Access=private)
        function plotLine(obj,ax,p,factor,unit,name,direction)
            cla(ax);v=p.Values_nm*factor;
            plot(ax,p.Coordinate,v,'Color',[.25 1 .1],'LineWidth',1,'Marker','.','MarkerSize',3);
            set(ax,'Color',[0 .015 .015]);grid(ax,'on');ax.GridColor=[.5 .5 .5];
            yline(ax,0,'--','Color',[.7 .7 .7],'HitTest','off','PickableParts','none');
            xlabel(ax,[direction ' (' obj.Profiles.AxisUnit ')']);ylabel(ax,['Height (' unit ')']);
            finite=v(isfinite(v));summary='无有效样点';
            if ~isempty(finite)
                summary=sprintf('N=%d | PV=%.6g | RMS=%.6g %s',numel(finite), ...
                    max(finite)-min(finite),sqrt(mean((finite-mean(finite)).^2)),unit);
            end
            title(ax,{name;summary},'Interpreter','none','FontSize',10);
        end
        function place(~,h,row,col)
            h.Layout.Row=row;h.Layout.Column=col;
        end
    end
end

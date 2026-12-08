classdef WavefrontDistortionPanel < handle
    % 主程序的直接追迹坐标校正页。
    properties (SetAccess=private)
        Corrected=[]
        TraceSessionFile=''
    end
    properties (Access=private)
        Parent
        DataGetter
        C=struct
        AxOriginal
        AxCorrected
        AxRadial
        AxOffset
        Info
        Query
        Markers={}
        MirrorView=eye(2)
    end
    methods
        function obj=WavefrontDistortionPanel(parent,getter)
            obj.Parent=parent;
            obj.DataGetter=getter;
            rootFolder=fileparts(mfilename('fullpath'));
            addpath(fullfile(rootFolder,'pixel_trace_v1_1'),'-begin');
            root=uigridlayout(parent,[1 2]);
            root.ColumnWidth={330,'1x'};
            sidebar=uigridlayout(root,[4 1]);
            sidebar.RowHeight={68,'1x',82,76};
            sidebar.RowSpacing=6;
            sidebar.Padding=[4 4 4 4];

            actions=uigridlayout(sidebar,[2 2]);
            actions.RowHeight={30,30};
            actions.ColumnWidth={'1x','1x'};
            actions.RowSpacing=6;
            actions.Padding=[0 0 0 0];
            obj.C.TracePrepare=obj.button(actions,1,1,'生成追迹请求 TXT','OffnerTracePrepare',@() obj.choosePrepare());
            obj.C.TraceImport=obj.button(actions,1,2,'导入 Zemax 结果','OffnerTraceImport',@() obj.chooseImport());
            obj.C.Format=uidropdown(actions,'Items',{'完整包 / 报告','DAT','标准 ZYGO XYZ','物理点表 XYZ'}, ...
                'Tag','OffnerTraceExportFormat');
            obj.place(obj.C.Format,2,1);
            obj.C.Export=obj.button(actions,2,2,'导出结果…','OffnerTraceExport',@() obj.chooseExport());

            tabs=uitabgroup(sidebar);
            obj.buildTaskTab(tabs);
            obj.buildCalibrationTab(tabs);
            obj.buildOpticsTab(tabs);
            obj.Info=uitextarea(sidebar,'Editable','off','Tag','OffnerTraceStatus');
            obj.Query=uitextarea(sidebar,'Editable','off','Tag','OffnerDefectInfo');

            plots=uigridlayout(root,[2 2]);
            obj.AxOriginal=uiaxes(plots,'Tag','OffnerOriginalAxes');
            obj.AxCorrected=uiaxes(plots,'Tag','OffnerCorrectedAxes');
            obj.AxRadial=uiaxes(plots,'Tag','OffnerMappingAxes');
            obj.AxOffset=uiaxes(plots,'Tag','OffnerClosureAxes');
            obj.resetForData();
        end

        function resetForData(obj)
            obj.TraceSessionFile='';
            obj.clearResult();
            cla(obj.AxOriginal);
            data=obj.DataGetter();
            if isempty(data)
                title(obj.AxOriginal,'原始干涉图');
                obj.Info.Value={'请在主程序打开并解析 DAT 或标准 ZYGO XYZ。'};
                return
            end
            im=imagesc(obj.AxOriginal,data.XCamera_px,data.YCamera_px,data.Height_nm,'AlphaData',data.Mask);
            obj.labelMap(obj.AxOriginal,'原始干涉图（nm）','相机 X / px','相机 Y / px','reverse');
            im.ButtonDownFcn=@(~,e) obj.pick(e,'camera');
            obj.Info.Value={sprintf('当前测量：%d 列 × %d 行，%d 个有效像素。', ...
                numel(data.XCamera_px),numel(data.YCamera_px),nnz(data.Mask & isfinite(data.Height_nm))); ...
                '可直接生成追迹请求；RET 瞳大小由当前 Zemax 模型确定。'};
        end

        function job=preparePixelTrace(obj,directory,maxPixels)
            data=obj.requireData();
            options=obj.readOptions();
            if nargin>=3,options.MaxPixels=maxPixels;end
            job=wfPreparePixelTrace(data,obj.readGeometry(),directory,options);
            obj.clearResult();
            obj.TraceSessionFile=job.SessionFile;
            obj.Info.Value={sprintf('已生成 %d / %d 个像素请求。',height(job.Requests),job.FullValidPixelCount); ...
                job.RequestFile;'在 Zemax 运行本版 OffnerPixelTrace.ZPL，再回到此页导入结果。'};
            if job.Options.ForwardPupilDivisions>0
                obj.Info.Value={sprintf('已生成 %d 个发射瞳采样请求。',height(job.Requests)); ...
                    job.RequestFile;'在 Zemax 运行本版 OffnerPixelTrace.ZPL。'};
            end
        end

        function corrected=importPixelTrace(obj,sessionFile,resultFile)
            options=obj.readOptions();
            corrected=wfImportPixelTraceForData(obj.requireData(),obj.readGeometry(), ...
                sessionFile,resultFile,options);
            if ~any(corrected.Mask(:))
                error('Offner:PixelEmpty','口径内没有成功的追迹点。请检查 RET 面与追迹状态。');
            end
            obj.clearResult();
            obj.Corrected=corrected;
            obj.TraceSessionFile=char(sessionFile);
            obj.renderResult();
            obj.refreshActions();
        end

        function point=queryDefect(obj,x,y,plane)
            if nargin<4,plane='camera';end
            point=wfQueryPixelTraceSample(obj.requireResult(),x,y,plane);
            obj.Query.Value={sprintf('原像素 (%g, %g)，第 %d 行第 %d 列。', ...
                point.Camera_px,point.OriginalRow,point.OriginalColumn); ...
                sprintf('主镜 (%.6g, %.6g) mm；高度 %.6g nm。%s。',point.Mirror_mm,point.Value_nm,point.Meaning); ...
                sprintf('相对近轴偏移 (%.6g, %.6g) mm。',point.NonlinearOffsetFromNearAxis_mm)};
            obj.clearMarkers();
            hold(obj.AxOriginal,'on');
            a=plot(obj.AxOriginal,point.Camera_px(1),point.Camera_px(2),'rx','MarkerSize',10,'LineWidth',2);
            hold(obj.AxOriginal,'off');
            hold(obj.AxCorrected,'on');
            viewPoint=point.Mirror_mm*obj.MirrorView;
            b=plot(obj.AxCorrected,viewPoint(1),viewPoint(2),'rx','MarkerSize',10,'LineWidth',2);
            hold(obj.AxCorrected,'off');
            a.PickableParts='none';b.PickableParts='none';
            obj.Markers={a,b};
        end

        function exportData(obj,directory)
            wfExportPixelTrace(obj.requireResult(),directory);
            obj.Info.Value={['已导出完整包：' char(directory)]};
        end
    end
    methods (Access=private)
        function buildTaskTab(obj,tabs)
            tab=uitab(tabs,'Title','追迹任务','Tag','OffnerPixelTraceTab');
            g=obj.controlGrid(tab,8);
            g.RowHeight={30,30,30,30,30,30,30,70};
            obj.place(uilabel(g,'Text','请求范围'),1,1);
            obj.C.Scope=uidropdown(g,'Items',{'全部有效像素','正向映射网格','200 点预览'},'Tag','OffnerTraceScope');
            obj.place(obj.C.Scope,1,2);
            obj.C.Step=obj.number(g,2,'输出间距 mm','TraceOutputStep',1,[eps Inf],@() obj.updateStep());
            obj.place(uilabel(g,'Text','校正图方向'),3,1);
            obj.C.View=uidropdown(g,'Items',{'主镜原坐标','与相机同向'}, ...
                'Value','与相机同向','Tag','OffnerTraceView', ...
                'ValueChangedFcn',@(~,~) obj.safe(@() obj.changeView()));
            obj.place(obj.C.View,3,2);
            obj.button(g,4,[1 2],'ZPL 宏位置…','OffnerTraceMacro',@() obj.chooseMacroLocation());
            obj.C.GridStep=obj.number(g,5,'网格细度','TraceGridStep',40,[4 256],[]);
            obj.C.GridTolerance=obj.number(g,6,'网格校验阈值 / μm','TraceGridTolerance',5,[eps Inf],[]);
            obj.place(uilabel(g,'Text','DAT / XYZ 导出'),7,1);
            obj.C.OutputSampling=uidropdown(g,'Items',{'原值落格','连续网格（局部补点）'}, ...
                'ItemsData',{'original','continuous'},'Tag','OffnerTraceOutputSampling', ...
                'ValueChangedFcn',@(~,~) obj.updateStep());
            obj.place(obj.C.OutputSampling,7,2);
            note=uilabel(g,'WordWrap','on', ...
                'Text','网格细度越大，Zemax 追迹点越多。输出间距单独决定 DAT 和标准 XYZ 的格点距离。');
            obj.place(note,8,[1 2]);
        end

        function buildCalibrationTab(obj,tabs)
            tab=uitab(tabs,'Title','方向与口径');
            g=obj.controlGrid(tab,6);
            change=@() obj.optionsChanged();
            obj.C.FlipX=uicheckbox(g,'Text','翻转 X','ValueChangedFcn',@(~,~) change());
            obj.C.FlipY=uicheckbox(g,'Text','翻转 Y','Value',true,'ValueChangedFcn',@(~,~) change());
            obj.place(obj.C.FlipX,1,1);
            obj.place(obj.C.FlipY,1,2);
            obj.C.Rotation=obj.number(g,2,'逆时针旋转 / °','Rotation',0,[-Inf Inf],change);
            obj.C.Diameter=obj.number(g,3,'限制主镜直径 / mm','Diameter',0,[0 Inf],change);
            obj.C.MirrorX=obj.number(g,4,'主镜中心 X / mm','MirrorX',0,[-Inf Inf],change);
            obj.C.MirrorY=obj.number(g,5,'主镜中心 Y / mm','MirrorY',0,[-Inf Inf],change);
            g.RowHeight{6}=56;
            note=uilabel(g,'WordWrap','on','Text','限制直径为 0 时，以模型通光范围求 RET 瞳。也可填写实测主镜有效直径。');
            obj.place(note,6,[1 2]);
        end

        function buildOpticsTab(obj,tabs)
            tab=uitab(tabs,'Title','追迹参数');
            g=obj.controlGrid(tab,11);
            change=@() obj.optionsChanged();
            settings={
                '主镜面号','MirrorSurface',6,[1 Inf]
                'RET 面号','RETSurface',11,[1 Inf]
                '光阑面号','StopSurface',6,[1 Inf]
                '波长序号','WavelengthIndex',1,[1 Inf]
                '模型波长 / μm','Wavelength_um',.6328,[eps Inf]
                '配置序号','Configuration',1,[1 Inf]
                '归一化视场 Hx','FieldX',0,[-1 1]
                '归一化视场 Hy','FieldY',0,[-1 1]
                'RET 命中容差 / mm','ToleranceRET_mm',1e-7,[eps Inf]
                '最多迭代轮数','MaxIterations',20,[1 100]
                '近轴参考步长','BaselineStep',1e-4,[eps .009]
            };
            for k=1:size(settings,1)
                name=['Trace' settings{k,2}];
                obj.C.(name)=obj.number(g,k,settings{k,1},name,settings{k,3},settings{k,4},change);
            end
        end

        function options=readOptions(obj)
            fields={'MirrorSurface','RETSurface','StopSurface','WavelengthIndex','Wavelength_um', ...
                'Configuration','ToleranceRET_mm','MaxIterations','BaselineStep'};
            for k=1:numel(fields),options.(fields{k})=obj.C.(['Trace' fields{k}]).Value;end
            options.Field=[obj.C.TraceFieldX.Value obj.C.TraceFieldY.Value];
            options.DifferenceStep=1e-5;
            options.NormalizedRET=true;
            options.MaxPixels=200;
            if strcmp(obj.C.Scope.Value,'全部有效像素'),options.MaxPixels=Inf;end
            if strcmp(obj.C.Scope.Value,'正向映射网格')
                options.MaxPixels=Inf;
                options.ForwardPupilDivisions=obj.C.GridStep.Value;
                options.GridTolerance_mm=obj.C.GridTolerance.Value/1000;
            end
        end

        function config=readGeometry(obj)
            config=wfDistortionDefaults();
            config.Rotation_deg=obj.C.Rotation.Value;
            config.FlipX=obj.C.FlipX.Value;
            config.FlipY=obj.C.FlipY.Value;
            config.MirrorDiameter_mm=obj.C.Diameter.Value;
            config.MirrorCenter_mm=[obj.C.MirrorX.Value obj.C.MirrorY.Value];
            config.OutputStep_mm=obj.C.Step.Value;
            config.OutputSampling=obj.C.OutputSampling.Value;
            config.OutputMode='coordinates';
        end

        function renderResult(obj)
            result=obj.Corrected;
            obj.renderCorrectedView();
            t=result.Diagnostics.RadialTable;
            hold(obj.AxRadial,'on');
            for k=1:4
                fan=t(t.FanIndex==k,:);
                plot(obj.AxRadial,fan.TheoryRadius_mm,fan.ActualRadius_mm-fan.TheoryRadius_mm);
            end
            hold(obj.AxRadial,'off');grid(obj.AxRadial,'on');
            title(obj.AxRadial,'四方向径向偏移');
            xlabel(obj.AxRadial,'近轴理论半径 / mm');ylabel(obj.AxRadial,'实际半径 − 理论半径 / mm');
            legend(obj.AxRadial,{'+Px','+Py','-Px','-Py'},'Location','best');
            p=result.Diagnostics.PixelTable;
            ids=wfSelectSpatialTraceSamples(p.TheoryX_mm,p.TheoryY_mm);
            quiver(obj.AxOffset,p.TheoryX_mm(ids),p.TheoryY_mm(ids),p.DeltaX_mm(ids),p.DeltaY_mm(ids),0);
            axis(obj.AxOffset,'equal');grid(obj.AxOffset,'on');
            title(obj.AxOffset,'相对近轴的二维偏移（按位置均匀抽样）');
            xlabel(obj.AxOffset,'主镜 X / mm');ylabel(obj.AxOffset,'主镜 Y / mm');
            r=result.MappingReport;
            scope='全量';if r.IsSubset,scope='预览';end
            if isfield(r,'GridDivisions')
                obj.Info.Value={sprintf('正向网格：发射 %d 条采样光线，像素覆盖 %.2f%%。',r.RequestCount,100*r.Coverage); ...
                    sprintf('通过单元 %d / %d；最大校验差 %.3g μm。', ...
                    r.PassedGridCells,r.GridCells,1000*r.MaxPassedCheckError_mm)};
            elseif isfield(r,'GridStep_px')
                obj.Info.Value={sprintf('映射网格：追迹 %d / %d，坐标覆盖 %.2f%%。', ...
                    r.RequestCount,r.FullValidPixelCount,100*r.Coverage); ...
                    sprintf('网格通过 %d / %d；直接 %d，插值 %d。', ...
                    r.PassedGridCells,r.GridCells,r.DirectAcceptedCount,r.InterpolatedCount); ...
                    sprintf('通过网格最大校验误差 %.3g μm。',1000*r.MaxPassedCheckError_mm)};
            else
                obj.Info.Value={sprintf('%s：请求 %d，收敛 %d，失败 %d，口径内 %d。', ...
                    scope,r.RequestCount,r.ConvergedCount,r.FailedCount,r.AcceptedCount); ...
                    sprintf('RET 最大命中残差 %.3g mm。',r.MaxResidualRET_mm)};
            end
            obj.Query.Value={'点击原始图或校正图，查看样点的坐标、高度和来源。'};
        end

        function renderCorrectedView(obj)
            result=obj.Corrected;
            transform=eye(2);
            cameraAligned=strcmp(obj.C.View.Value,'与相机同向');
            if cameraAligned
                transform=wfPixelTraceViewTransform(result);
            end
            obj.clearMarkers();
            obj.MirrorView=transform;
            cla(obj.AxCorrected);
            ids=result.Mask;
            viewXY=[result.X_mm(ids),result.Y_mm(ids)]*transform;
            points=scatter(obj.AxCorrected,viewXY(:,1),viewXY(:,2),6,result.Values_nm(ids),'filled');
            points.ButtonDownFcn=@(~,e) obj.pick(e,'mirror');
            heading='校正后原始样点（nm）';
            r=result.MappingReport;
            if isfield(r,'GridDivisions')||isfield(r,'GridStep_px')
                heading=sprintf('网格校正干涉图（覆盖 %.2f%%，nm）',100*r.Coverage);
            elseif r.IsSubset
                heading=sprintf('追迹预览（%d 个有效点，nm）',r.AcceptedCount);
            end
            if cameraAligned
                obj.labelMap(obj.AxCorrected,heading, ...
                    '显示 X / mm','显示 Y / mm','normal');
            else
                obj.labelMap(obj.AxCorrected,heading, ...
                    '主镜 X / mm','主镜 Y / mm','normal');
            end
        end

        function changeView(obj)
            if isempty(obj.Corrected),return;end
            try
                obj.renderCorrectedView();
            catch errorInfo
                obj.C.View.Value='主镜原坐标';
                rethrow(errorInfo);
            end
            obj.Query.Value={'点选显示实际主镜 X、Y。标准 DAT / XYZ 始终按相机方向导出。'};
        end

        function clearResult(obj)
            obj.Corrected=[];
            obj.MirrorView=eye(2);
            obj.C.View.Value='与相机同向';
            obj.clearMarkers();
            cla(obj.AxCorrected);colorbar(obj.AxCorrected,'off');title(obj.AxCorrected,'校正后样点');
            cla(obj.AxRadial);legend(obj.AxRadial,'off');title(obj.AxRadial,'四方向径向偏移');
            cla(obj.AxOffset);title(obj.AxOffset,'相对近轴的二维偏移');
            obj.Query.Value={'导入追迹结果后可查询样点。'};
            obj.refreshActions();
        end

        function clearMarkers(obj)
            for k=1:numel(obj.Markers)
                if isgraphics(obj.Markers{k}),delete(obj.Markers{k});end
            end
            obj.Markers={};
        end

        function refreshActions(obj)
            hasData=~isempty(obj.DataGetter());
            obj.C.TracePrepare.Enable=obj.onOff(hasData);
            obj.C.TraceImport.Enable=obj.onOff(hasData);
            hasResult=~isempty(obj.Corrected);
            obj.C.Format.Enable=obj.onOff(hasResult);
            obj.C.Export.Enable=obj.onOff(hasResult);
            obj.C.View.Enable=obj.onOff(hasResult);
        end

        function optionsChanged(obj)
            obj.clearResult();
            obj.Info.Value={'参数已修改。请生成新请求，或导入参数一致的结果。'};
        end

        function updateStep(obj)
            if ~isempty(obj.Corrected)
                obj.Corrected.Config.OutputStep_mm=obj.C.Step.Value;
                obj.Corrected.Config.OutputSampling=obj.C.OutputSampling.Value;
                obj.Info.Value={'已更新 DAT / 标准 XYZ 导出设置。'};
            end
        end

        function choosePrepare(obj)
            p=uigetdir(pwd,'选择追迹任务父目录');
            if isequal(p,0),return;end
            job=obj.preparePixelTrace(fullfile(p,['pixel_trace_' obj.timestamp()]));
            uialert(ancestor(obj.Parent,'figure'),job.RequestFile,'已生成 Zemax 请求 TXT','Icon','info');
        end

        function chooseImport(obj)
            start=pwd;
            if isfile(obj.TraceSessionFile),start=fileparts(obj.TraceSessionFile);end
            filter='*.results.csv';
            if strcmp(obj.C.Scope.Value,'正向映射网格')
                filter={'forward_grid_requests.txt.results.csv','正向映射网格结果'; ...
                    '*.results.csv','所有 Zemax 追迹结果'};
            end
            [f,p]=uigetfile(filter,'选择 Zemax 追迹结果',start);
            if isequal(f,0),return;end
            resultFile=fullfile(p,f);
            sessionFile=fullfile(p,'pixel_trace_session.mat');
            if ~isfile(sessionFile)
                [f,p]=uigetfile('pixel_trace_session.mat','选择该结果对应的请求会话');
                if isequal(f,0),return;end
                sessionFile=fullfile(p,f);
            end
            obj.importPixelTrace(sessionFile,resultFile);
        end

        function chooseMacroLocation(obj)
            fig=ancestor(obj.Parent,'figure');
            root=fileparts(mfilename('fullpath'));
            group='OffnerPixelTrace';
            key='NormalizedRETMacroPath';
            forward=strcmp(obj.C.Scope.Value,'正向映射网格');
            preferred=getpref(group,key,'');
            [file,valid]=wfResolveTraceMacro(root,preferred,forward);
            if forward&&~valid&&isfile(file)
                [file,valid]=wfResolveTraceMacro(root,'',true);
            end
            if valid
                choice=uiconfirm(fig,file,'当前 ZPL 宏位置', ...
                    'Options',{'打开所在文件夹','更换位置','关闭'}, ...
                    'DefaultOption','打开所在文件夹','CancelOption','关闭','Icon','info');
                switch choice
                    case '打开所在文件夹'
                        winopen(fileparts(file));
                        return
                    case '关闭'
                        return
                end
            else
                message=sprintf('此位置没有可用的本版宏。请重新选择。%s%s',newline,file);
                choice=uiconfirm(fig,message,'ZPL 宏位置需要更新', ...
                    'Options',{'重新选择','关闭'},'DefaultOption','重新选择','CancelOption','关闭');
                if strcmp(choice,'关闭'),return;end
            end
            start=fileparts(file);
            if ~isfolder(start),start=fullfile(root,'normalized_ret');end
            if ~isfolder(start),start=root;end
            [name,folder]=uigetfile('*.zpl','选择与当前追迹模式对应的宏',start);
            if isequal(name,0),return;end
            [file,valid]=wfResolveTraceMacro(root,fullfile(folder,name),forward);
            if ~valid
                error('Offner:MacroProtocol','该 ZPL 与本版归一化 RET 请求不匹配。请选择同版宏。');
            end
            bundled=wfResolveTraceMacro(root,'',forward);
            if strcmpi(file,bundled)
                setpref(group,key,'');
            else
                setpref(group,key,file);
            end
            obj.Info.Value={'已保存 ZPL 宏位置。';file};
        end

        function chooseExport(obj)
            result=obj.requireResult();
            format=obj.C.Format.Value;
            if strcmp(format,'完整包 / 报告')
                p=uigetdir(pwd,'选择输出父目录');
                if ~isequal(p,0),obj.exportData(fullfile(p,['offner_' obj.timestamp()]));end
                return
            end
            switch format
                case 'DAT',name='corrected_surface.dat';
                case '标准 ZYGO XYZ',name='corrected_surface.xyz';
                otherwise,name='corrected_points_mm.xyz';
            end
            [~,~,ext]=fileparts(name);
            [f,p]=uiputfile(['*' ext],['导出 ' format],name);
            if isequal(f,0),return;end
            target=fullfile(p,f);
            if strcmp(format,'物理点表 XYZ')
                info=wfExportCorrectedXYZ(result,target);
                obj.Info.Value={sprintf('已导出 %d 个物理样点（mm）。',info.PointCount);target};
            else
                [~,~,actualExt]=fileparts(target);
                if ~strcmpi(actualExt,ext),error('Wavefront:WriteExtension','请使用 %s 扩展名。',ext);end
                info=wfExportCorrectedZygo(result,target);
                obj.Info.Value={sprintf('%s 回读通过，保留 %d 个有效像素。',format,info.ValidCount);target};
            end
        end

        function data=requireData(obj)
            data=obj.DataGetter();
            if isempty(data),error('Offner:NoData','请先在主程序载入测量文件。');end
        end

        function result=requireResult(obj)
            result=obj.Corrected;
            if isempty(result),error('Offner:NoCorrection','请先导入当前测量的逐像素追迹结果。');end
        end

        function pick(obj,event,plane)
            if isempty(obj.Corrected),return;end
            xy=reshape(event.IntersectionPoint(1:2),1,2);
            if strcmp(plane,'mirror'),xy=xy*obj.MirrorView.';end
            try
                obj.queryDefect(xy(1),xy(2),plane);
            catch errorInfo
                obj.Query.Value={errorInfo.message};
            end
        end

        function safe(obj,callback)
            try
                callback();
            catch errorInfo
                obj.Info.Value={errorInfo.message};
                uialert(ancestor(obj.Parent,'figure'),errorInfo.message,'坐标校正');
            end
        end

        function button=button(obj,parent,row,col,label,tag,callback)
            button=uibutton(parent,'Text',label,'Tag',tag,'ButtonPushedFcn',@(~,~) obj.safe(callback));
            obj.place(button,row,col);
        end

        function control=number(obj,parent,row,label,tag,value,limits,callback)
            obj.place(uilabel(parent,'Text',label,'FontSize',11),row,1);
            control=uieditfield(parent,'numeric','Value',value,'Limits',limits,'Tag',['Offner' tag], ...
                'ValueChangedFcn',[]);
            if ~isempty(callback),control.ValueChangedFcn=@(~,~) callback();end
            obj.place(control,row,2);
        end
    end
    methods (Static,Access=private)
        function grid=controlGrid(tab,rows)
            grid=uigridlayout(tab,[rows 2]);
            grid.RowHeight=repmat({30},1,rows);
            grid.ColumnWidth={138,'1x'};
            grid.Scrollable='on';
            grid.Padding=[6 6 6 6];
        end
        function place(control,row,col)
            control.Layout.Row=row;control.Layout.Column=col;
        end
        function labelMap(ax,heading,x,y,direction)
            axis(ax,'image');set(ax,'YDir',direction);
            title(ax,heading);xlabel(ax,x);ylabel(ax,y);colorbar(ax);
        end
        function value=onOff(flag)
            value='off';if flag,value='on';end
        end
        function value=timestamp()
            value=char(datetime('now','Format','yyyyMMdd_HHmmss_SSS'));
        end
    end
end


classdef WavefrontApp < matlab.apps.AppBase
    %WAVEFRONTAPP App Designer component-based programmatic MATLAB app.
    % Run: app = WavefrontApp; or app = WavefrontApp(fullpathToDat);
    % Base MATLAB only; R2020b+ recommended. Source remains editable .m.
    properties (SetAccess = private)
        UIFigure
        Data = []
        Result = []
        Filename = ''
        CalculationHistory = {}
        EvaluationMask = []
        MaskDefinition = struct('Rules',{{}})
        Distortion = []
        Profile = []
    end
    properties
        % Standard Noll j, unit-disk RMS normalization. Noll spherical = Z11.
        % Legacy Sequence and all existing function/callback names are retained.
        % Empty on startup AND each import/reparse; removal requires selection.
        removedZernikeIdx = []
    end
    properties (Access = private)
        C
        AxOriginal
        AxProcessed
        Ax3D
        AxResidual
        AxCoefficients
        AxIntensity
        CoefficientTable
        MetadataText
        StatusText
        MetricsText
        AxBeforeRemoval
        AxAfterRemoval
        DisplayEvent = '执行重建'
        MaskEditor = []
        SavedPupilSettings = []
        MaskModeWasActive = false
    end
    methods
        function set.removedZernikeIdx(app,indices)
            if ~isempty(indices)
                validateattributes(indices,{'numeric'},{'vector','real','finite','integer','positive'});
            end
            indices=unique(indices(:).');
            if any(~ismember(indices,[4 5 6 7 8 11]))
                error('Wavefront:RemovalIndex','标准 Noll 可选项为 [4 5 6 7 8 11]；Z9 不是球差。');
            end
            % Power has priority, including programmatic selection changes.
            if ~isempty(app.C) && isfield(app.C,'Defocus') && app.C.Defocus.Value
                indices(indices==4)=[];
            end
            app.removedZernikeIdx=indices;
            if ~isempty(app.C) && isfield(app.C,'RemovalChecks')
                allowed=[4 5 6 7 8 11];
                for k=1:6, app.C.RemovalChecks{k}.Value=ismember(allowed(k),indices); end
                app.markDirty();
            end
        end
        function app = WavefrontApp(filename)
            app.buildUI(); registerApp(app,app.UIFigure);
            if nargin > 0
                try
                    app.loadFile(filename); app.runReconstruction();
                catch err
                    app.showError(err);
                end
            end
            if nargout == 0, clear app; end
        end
        function delete(app)
            app.closeMaskEditor();
            if ~isempty(app.UIFigure) && isvalid(app.UIFigure), delete(app.UIFigure); end
        end
        function loadFile(app,filename)
            % Public entry point also supports repeatable automated validation.
            app.Filename = char(filename); app.Data = []; app.Result = [];
            app.resetMaskState();
            app.resetRemovalState();
            app.clearViews(); app.C.Reconstruct.Enable = 'off'; app.C.Export.Enable = 'off';
            app.C.RemovalRecalculate.Enable='off'; app.C.RemovalDisplay.Enable='off';
            app.C.ApplyDiameter.Enable='off'; app.C.EvaluationDiameter.Value=0;
            app.C.File.Value = app.Filename;
            app.MetadataText.Value = {'正在解析所选文件；旧元数据已清除。'};
            app.StatusText.Text = '正在解析文件…'; drawnow;
            choices = {'auto','ieee-be','ieee-le'};
            choice = find(strcmp(app.C.Endian.Value,app.C.Endian.Items),1);
            data = wfReadSurfaceFile(app.Filename,choices{choice});
            app.Data = data;
            if ~isempty(app.Distortion),app.Distortion.resetForData();end
            if ~isempty(app.Profile),app.Profile.refresh(true);end
            app.C.Wavelength.Value = data.Meta.Wavelength_m*1e9;
            p = data.Meta.CameraResolution_m*1e3;
            if ~isfinite(p) || p<=0, p = 0; end
            app.C.PixelSize.Value = p;
            app.C.AutoPupil.Value = true;
            [row,col] = find(data.Mask);
            app.C.CenterX.Value = (min(col)+max(col))/2;
            app.C.CenterY.Value = (min(row)+max(row))/2;
            app.C.Radius.Value = max(hypot(col-app.C.CenterX.Value,row-app.C.CenterY.Value));
            meta = data.Meta;
            formatText=sprintf('MetroPro format %d | header %d bytes',meta.HeaderFormat,meta.HeaderBytes);
            if isfield(meta,'InputFormat'),formatText=sprintf('%s | %d header lines',meta.InputFormat,meta.XYZHeaderLines);end
            app.MetadataText.Value = { ...
                formatText, ...
                sprintf('相位：%d 行 × %d 列；有效点 %d',meta.PhaseHeight,meta.PhaseWidth,nnz(data.Mask)), ...
                sprintf('相位窗口原点 (camera x,y)：(%d,%d)',meta.PhaseOrigin), ...
                sprintf('强度：%d×%d×%d；%s',meta.IntensityHeight,meta.IntensityWidth,max(1,meta.IntensityBuckets),meta.IntensityEndian), ...
                sprintf('λ=%.8f nm；S=%.8g；O=%.8g；R=%d',meta.Wavelength_m*1e9,meta.ScaleFactor,meta.ObliquityFactor,meta.CountsPerFringe), ...
                sprintf('Wrapped=%d；Sign=%d（保留，未再次反号）',meta.WrappedFlag,meta.DataSign), ...
                sprintf('物方采样 CameraRes=%.9g mm/pixel',meta.CameraResolution_m*1e3), ...
                sprintf('传感器像元宽/高=%.9g/%.9g µm',meta.PixelWidth_m*1e6,meta.PixelHeight_m*1e6), ...
                sprintf('软件日期：%s；测量 Unix timestamp=%u',meta.SoftwareDate,meta.TimestampUnix), ...
                sprintf('备注：%s；尾随字节：%d',meta.Comment,meta.TrailingBytes)};
            [~,pixelLines]=wfWavefrontPixelInfo(data);
            app.MetadataText.Value=[app.MetadataText.Value;pixelLines(3:min(6,numel(pixelLines)))];
            cla(app.AxOriginal);
            imagesc(app.AxOriginal,data.XCamera_px,data.YCamera_px,data.Height_nm, ...
                'AlphaData',data.Mask); axis(app.AxOriginal,'image');
            set(app.AxOriginal,'YDir','reverse','Color',[.88 .88 .88]);
            s=wfSurfaceStats(data.Height_nm,data.Meta.Wavelength_m*1e9);
            colorbar(app.AxOriginal); title(app.AxOriginal, ...
                wfMetricTitle('原始文件高度 (nm)，相机坐标',s), ...
                'Interpreter','none','FontSize',11);
            xlabel(app.AxOriginal,'camera X (pixel)'); ylabel(app.AxOriginal,'camera Y (pixel)');
            cla(app.AxIntensity);
            if ~isempty(data.Intensity)
                imagesc(app.AxIntensity,double(data.Intensity(:,:,1)));
                axis(app.AxIntensity,'image'); colorbar(app.AxIntensity);
            end
            title(app.AxIntensity,'原始强度，第 1 帧');
            app.C.Reconstruct.Enable = 'on';
            app.C.RemovalRecalculate.Enable='on';
            app.C.ApplyDiameter.Enable='on';
            app.syncPupilControls();
            app.StatusText.Text = '解析完成。几何像差与去 Power 均未勾选；参数设置后执行重建。';
        end
        function result = runReconstruction(app)
            if isempty(app.Data), error('Wavefront:NoFile','请先解析文件。'); end
            app.C.Export.Enable = 'off'; app.Result = [];
            app.clearProcessedViews(); app.showHistory('正在计算当前参数…');
            app.StatusText.Text = '正在拟合与重建…'; drawnow;
            options = app.getOptions(); result = wfReconstruct(app.Data,options);
            app.C.RemovalDisplay.Value='剔除前'; app.C.RemovalDisplay.Enable='off';
            app.DisplayEvent='执行重建';
            app.Result = result; app.renderResult(); app.C.Export.Enable = 'on';
            result=app.Result;
            app.StatusText.Text = sprintf('完成；径向阶数 %d，共 %d 项；未插值或平滑。', ...
                options.RadialOrder,height(result.Coefficients));
        end
        function result = recalculateSurface(app)
            % Rebuild the SAME legacy baseline, then remove ONLY selected Noll terms.
            % This makes selection changes reversible; no cumulative subtraction.
            if isempty(app.Data), error('Wavefront:NoFile','请先解析文件。'); end
            app.Result=[]; app.C.Export.Enable='off'; app.clearProcessedViews();
            app.showHistory('正在剔除指定几何像差并重算…');
            app.StatusText.Text='正在剔除几何像差并重算…'; drawnow;
            baseline=wfReconstruct(app.Data,app.getOptions());
            result=wfRemoveZernike(baseline,app.removedZernikeIdx);
            app.C.RemovalDisplay.Value='剔除后'; app.C.RemovalDisplay.Enable='on';
            app.DisplayEvent='剔除像差后重算';
            if isempty(result.removedZernikeIdx),app.DisplayEvent='重算（未剔除几何像差）';end
            app.Result=result;
            app.renderResult(); app.C.Export.Enable='on'; result=app.Result;
            app.StatusText.Text=['重算完成；标准 Noll 剔除项 ' mat2str(app.removedZernikeIdx) '；单位 nm。'];
        end
        function exportResults(app,outputDirectory)
            if isempty(app.Result), error('Wavefront:NoResult','请先重建当前参数。'); end
            wfExport(app.Data,app.Result,outputDirectory);
            fid=fopen(fullfile(outputDirectory,'calculation_history.txt'),'w','n','UTF-8');
            if fid<0, error('Wavefront:ExportWrite','不能写入计算历史。'); end
            cleanup=onCleanup(@() fclose(fid)); 
            fprintf(fid,'%s\n',app.CalculationHistory{:});
            app.StatusText.Text = ['已导出：' char(outputDirectory)];
        end
        function result = recalculateWithDiameter(app,diameter_mm)
            % Explicit evaluation mask ONLY. No smoothing, spike clipping or scaling.
            % 0 restores legacy automatic enclosing pupil; positive D uses D/(2*p).
            if isempty(app.Data), error('Wavefront:NoFile','请先解析文件。'); end
            validateattributes(diameter_mm,{'numeric'},{'scalar','real','finite','nonnegative'});
            if app.isCustomMaskActive()
                app.C.UseMask.Value=false; app.syncPupilControls();
            end
            if diameter_mm>0
                pixel=app.C.PixelSize.Value;
                if pixel<=0
                    error('Wavefront:DiameterCalibration','使用 mm 口径需要正的物方采样 mm/px。');
                end
                app.C.AutoPupil.Value=false;
                app.C.Radius.Value=diameter_mm/(2*pixel);
            else
                app.C.AutoPupil.Value=true;
            end
            app.C.EvaluationDiameter.Value=diameter_mm;
            app.markDirty();
            result=app.recalculateSurface();
        end
        function setEvaluationMask(app,mask,definition)
            if isempty(app.Data),error('Wavefront:NoFile','请先解析文件。');end
            mask=wfValidateMask(mask,size(app.Data.Mask));
            if ~any(mask(:)&app.Data.Mask(:)),error('Wavefront:MaskEmpty','掩膜内没有有效相位点。');end
            n=app.C.Order.Value;minimum=max(6,(n+1)*(n+2)/2);
            if nnz(mask&app.Data.Mask)<minimum
                error('Wavefront:MaskTooSmall','当前阶数至少需要%d个有效点，请扩大掩膜或降低阶数。',minimum);
            end
            if nargin<3,definition=struct('Rules',{{}},'Source','logical matrix');end
            app.EvaluationMask=mask; app.MaskDefinition=definition;
            app.C.UseMask.Value=true; app.C.UseMask.Enable='on'; app.markDirty();
        end
        function setMaskShape(app,shape,geometry,operation)
            if nargin<4,operation='replace';end
            if isempty(app.Data),error('Wavefront:NoFile','请先解析文件。');end
            next=wfShapeMask(size(app.Data.Mask),shape,geometry);
            current=app.EvaluationMask;if isempty(current),current=true(size(next));end
            next=wfCombineMasks(current,next,operation);
            definition=app.MaskDefinition;
            rule=struct('Shape',char(shape),'Geometry',geometry,'Operation',char(operation));
            if strcmp(operation,'replace'),definition.Rules={rule};
            else,definition.Rules{end+1}=rule;end
            app.setEvaluationMask(next,definition);
        end
        function clearEvaluationMask(app)
            app.closeMaskEditor();
            app.C.UseMask.Value=false; app.syncPupilControls();
            app.EvaluationMask=[];app.MaskDefinition=struct('Rules',{{}});
            app.C.UseMask.Enable='off';app.markDirty();
        end
        function editor=openMaskEditor(app)
            if isempty(app.Data),error('Wavefront:NoFile','请先解析文件。');end
            if ~isempty(app.MaskEditor)&&isvalid(app.MaskEditor)
                editor=app.MaskEditor;editor.UIFigure.Visible='on';return
            end
            app.MaskEditor=WavefrontMaskEditor(app.Data,app.EvaluationMask,app.MaskDefinition, ...
                @(mask,definition,recalculate) app.acceptEditorMask(mask,definition,recalculate));
            editor=app.MaskEditor;
        end
    end
    methods (Access = private)
        function buildUI(app)
            app.UIFigure = uifigure('Name','干涉仪波前分析 · DAT / XYZ', ...
                'Position',[80 60 1360 900],'Visible','off');
            app.UIFigure.CloseRequestFcn = @(~,~) delete(app);
            outer = uigridlayout(app.UIFigure,[1 2]); outer.ColumnWidth = {340,'1x'};
            panel = uipanel(outer,'Title','文件、参数与评价');
            g = uigridlayout(panel,[31 2]); g.ColumnWidth = {170,'1x'};
            g.RowHeight = {30,32,30,30,30,30,30,30,30,30,30,30,30, ...
                30,30,30,30,32,40,30,32,100,95,30,30,30,30,32,30,32,55};
            g.Scrollable = 'on'; g.RowSpacing = 5; g.Padding = [8 8 8 8];
            app.C.File = uieditfield(g,'text','Editable','off');
            app.place(app.C.File,1,[1 2]);
            app.C.Open = uibutton(g,'Text','打开文件','ButtonPushedFcn',@(~,~) app.openCallback());
            app.place(app.C.Open,2,1);
            app.C.Parse = uibutton(g,'Text','解析 / 重新解析','ButtonPushedFcn',@(~,~) app.parseCallback());
            app.place(app.C.Parse,2,2);
            app.label(g,3,'强度字节序');
            app.C.Endian = uidropdown(g,'Items',{'自动探测','大端','小端'}, ...
                'ValueChangedFcn',@(~,~) app.endianChanged()); app.place(app.C.Endian,3,2);
            app.label(g,4,'评价量'); app.C.Quantity = uidropdown(g, ...
                'Items',{'文件高度 / 面形','转换波前 OPD'},'ValueChangedFcn',@(~,~) app.markDirty());
            app.place(app.C.Quantity,4,2);
            app.C.OPDFactor = app.number(g,5,'高度→OPD 倍率',2,[eps Inf]);
            app.C.Wavelength = app.number(g,6,'波长 (nm)',632.8,[eps Inf]);
            app.C.Wavelength.Tag = 'WavelengthField';
            app.C.PixelSize = app.number(g,7,'物方采样 mm/px；0=px',0,[0 Inf]);
            app.label(g,8,'解包裹'); app.C.Unwrap = uidropdown(g, ...
                'Items',{'按头信息自动','关闭','强制开启'},'ValueChangedFcn',@(~,~) app.markDirty());
            app.place(app.C.Unwrap,8,2);
            app.C.Order = app.number(g,9,'Zernike 径向阶数 n',6,[0 10]);
            app.C.Order.RoundFractionalValues = 'on';
            app.C.Piston = app.check(g,10,'去活塞（Piston）',true);
            app.C.Tilt = app.check(g,11,'去倾斜（联合低阶拟合）',true);
            app.C.Defocus = app.check(g,12,'去 Power（离焦）',false);
            app.C.Defocus.Tooltip='联合拟合勾选的低阶项。与几何 Z4 离焦互斥：勾选后清除并禁用 Z4；每次解析 DAT 自动取消。';
            app.C.AutoPupil = app.check(g,13,'自动包围有效点的圆瞳',true);
            app.C.CenterX = app.number(g,14,'圆心 X（局部列，1 起）',1,[-Inf Inf]);
            app.C.CenterY = app.number(g,15,'圆心 Y（局部行，1 起）',1,[-Inf Inf]);
            app.C.Radius = app.number(g,16,'半径（pixel）',1,[eps Inf]);
            app.label(g,17,'评价直径 mm；0=自动');
            app.C.EvaluationDiameter=uieditfield(g,'numeric','Value',0,'Limits',[0 Inf], ...
                'Tag','EvaluationDiameterField','ValueDisplayFormat','%.3f', ...
                'ValueChangedFcn',@(~,~) app.diameterChanged());
            app.place(app.C.EvaluationDiameter,17,2);
            app.C.EvaluationDiameter.Tooltip='启用手绘掩膜时，只读显示自动归一化圆的直径；实际掩膜可以是非圆形，Size X/Y按有效点计算。';
            app.C.ApplyDiameter=uibutton(g,'Text','应用口径并重算','Enable','off', ...
                'Tag','ApplyEvaluationDiameterButton','ButtonPushedFcn',@(~,~) app.diameterRecalculateCallback());
            app.place(app.C.ApplyDiameter,18,[1 2]);
            note=uilabel(g,'Text','直径与半径联动；0=自动。更改后需重算。','WordWrap','on','FontSize',11);
            app.place(note,19,[1 2]);
            note = uilabel(g,'Text','OPD 倍率 2 仅适用已确认的反射光路。','FontSize',11);
            app.place(note,20,[1 2]);
            app.C.Reconstruct = uibutton(g,'Text','执行重建','Enable','off', ...
                'ButtonPushedFcn',@(~,~) app.reconstructCallback()); app.place(app.C.Reconstruct,21,1);
            app.C.Export = uibutton(g,'Text','导出结果','Enable','off', ...
                'ButtonPushedFcn',@(~,~) app.exportCallback()); app.place(app.C.Export,21,2);
            app.MetricsText = uitextarea(g,'Editable','off','Value',{'尚无重建结果'});
            app.place(app.MetricsText,22,[1 2]);
            app.MetadataText = uitextarea(g,'Editable','off','Value',{'请选择 MetroPro DAT 文件。'});
            app.place(app.MetadataText,23,[1 2]);
            app.StatusText = uilabel(g,'Text','就绪','WordWrap','on'); app.place(app.StatusText,24,[1 2]);
            note = uilabel(g,'Text','RMS = 有效点相对均值的均方根','FontSize',11); app.place(note,25,[1 2]);
            note = uilabel(g,'Text','Sequence 保留原序；新增 NollIndex 映射','FontSize',11); app.place(note,26,[1 2]);
            note = uilabel(g,'Text','仅 3D 显示降采样；计算使用全部有效点','FontSize',11); app.place(note,27,[1 2]);
            % Append first, then insert these four rows next to diameter without
            % changing any existing Tag or callback name.
            children=g.Children;
            for k=1:numel(children)
                if children(k).Layout.Row>=19,children(k).Layout.Row=children(k).Layout.Row+4;end
            end
            app.C.MaskEdit=uibutton(g,'Text','在完整图上编辑掩膜','Tag','EditMaskButton','Enable','off', ...
                'ButtonPushedFcn',@(~,~) app.openMaskEditorCallback());app.place(app.C.MaskEdit,19,[1 2]);
            app.C.UseMask=uicheckbox(g,'Text','启用手绘掩膜（替代直径）','Value',false,'Enable','off', ...
                'Tag','UseCustomMask','ValueChangedFcn',@(~,~) app.markDirty());app.place(app.C.UseMask,20,[1 2]);
            c=uibutton(g,'Text','清除手绘掩膜','Tag','ClearMaskButton', ...
                'ButtonPushedFcn',@(~,~) app.clearEvaluationMask());app.place(c,21,[1 2]);
            app.C.MaskStatus=uilabel(g,'Text','未启用手绘掩膜；使用评价直径。','WordWrap','on','FontSize',11);
            app.place(app.C.MaskStatus,22,[1 2]);
            g.RowHeight={30,32,30,30,30,30,30,30,30,30,30,30,30,30,30,30,30,32,32,30,30,55,35,30,32,100,95,30,30,30,30};
            normalizationRowHeights=g.RowHeight;
            children=g.Children;
            for k=1:numel(children)
                if children(k).Layout.Row>=18,children(k).Layout.Row=children(k).Layout.Row+1;end
            end
            g.RowHeight=[normalizationRowHeights(1:17),{30},normalizationRowHeights(18:end)];
            app.label(g,18,'归一化圆瞳');
            app.C.PupilNormalization=uidropdown(g,'Items',{'当前选区自动','原始完整口径固定'}, ...
                'Tag','NormalizationPupilMode','ValueChangedFcn',@(~,~) app.markDirty());
            app.place(app.C.PupilNormalization,18,2);
            app.C.PupilNormalization.Tooltip='只决定Zernike坐标参考圆。固定完整口径时，改变掩膜不改变归一化圆，也不会扩大掩膜。';
            app.organizeSidebar(g);
            tabs = uitabgroup(outer);
            mapsTab = uitab(tabs,'Title','干涉图'); firstGrid=uigridlayout(mapsTab,[2 2]);
            firstGrid.ColumnWidth={'1x',350};firstGrid.RowHeight={280,'1x'};
            app.AxProcessed=uiaxes(firstGrid);app.place(app.AxProcessed,[1 2],1);
            app.AxOriginal=uiaxes(firstGrid);app.place(app.AxOriginal,2,2);
            resultsPanel=uipanel(firstGrid,'Title','Results / 结果','Tag','ResultsPanel');
            app.place(resultsPanel,1,2);
            resultsGrid=uigridlayout(resultsPanel,[7 2]); resultsGrid.ColumnWidth={52,'1x'};
            resultsGrid.RowHeight={38,40,40,40,22,22,'1x'};
            resultsGrid.Padding=[6 6 6 6];resultsGrid.RowSpacing=2;resultsGrid.ColumnSpacing=4;
            app.C.ResultContext=uilabel(resultsGrid,'Text','尚无重建结果','WordWrap','on','FontSize',10);
            app.place(app.C.ResultContext,1,[1 2]);
            metrics={'Power','PV','RMS','Size X','Size Y'};
            tags={'Power','PV','RMS','SizeX','SizeY'};
            app.C.ResultValues=cell(1,5);
            for k=1:5
                c=uilabel(resultsGrid,'Text',metrics{k},'FontWeight','bold'); app.place(c,k+1,1);
                c=uilabel(resultsGrid,'Text','—','FontSize',11,'WordWrap','on', ...
                    'Tag',['Result' tags{k} 'Value']); app.place(c,k+1,2);
                app.C.ResultValues{k}=c;
            end
            app.C.ResultValues{1}.Tooltip='Power 是原始面形的联合二次曲率拟合值 C3*R有效^2，带正负号；与活塞不同，且不随剔除项归零。';
            for k=4:5
                app.C.ResultValues{k}.Tooltip='当前有效像素中心的包围尺寸：(最大索引-最小索引)*物方采样；不是理论圆瞳直径。';
            end
            c=uilabel(resultsGrid,'Text','Power：剔除前曲率\nPV/RMS：当前显示\nSize：有效点尺寸', ...
                'WordWrap','on','VerticalAlignment','top','FontSize',9);
            c.Text='Power：剔除前；PV/RMS：当前图；Size：有效点尺寸';app.place(c,7,[1 2]);
            tab = uitab(tabs,'Title','三维'); app.Ax3D = uiaxes(uigridlayout(tab,[1 1]));
            tab=uitab(tabs,'Title','面型截线','Tag','SurfaceProfileTab');
            app.Profile=WavefrontProfilePanel(tab,@() app.Data,@() app.Result);
            % Add a tab; original controls, Tags, layout rows and callbacks stay intact.
            tab=uitab(tabs,'Title','几何像差剔除'); rg=uigridlayout(tab,[2 1]);
            rg.RowHeight={160,'1x'};
            controls=uigridlayout(rg,[4 4]); controls.RowHeight={30,30,30,45};
            controls.ColumnWidth={'1x','1x','1x',180};
            controls.RowSpacing=5; controls.Padding=[5 5 5 5];
            allowed=[4 5 6 7 8 11];
            labels={'Z4 离焦','Z5 像散（sin）','Z6 像散（cos）', ...
                'Z7 彗差（sin）','Z8 彗差（cos）','Z11 球差'};
            app.C.RemovalChecks=cell(1,6);
            for k=1:6
                c=uicheckbox(controls,'Text',labels{k}, ...
                    'Value',ismember(allowed(k),app.removedZernikeIdx), ...
                    'Tag',sprintf('RemoveNoll%d',allowed(k)), ...
                    'ValueChangedFcn',@(~,~) app.removalSelectionChanged());
                app.place(c,ceil(k/3),mod(k-1,3)+1); app.C.RemovalChecks{k}=c;
            end
            app.C.RemovalRecalculate=uibutton(controls,'Text','剔除所选项并重算', ...
                'Tag','RecalculateRemovalButton','Enable','off', ...
                'ButtonPushedFcn',@(~,~) app.removalRecalculateCallback());
            app.place(app.C.RemovalRecalculate,[1 2],4);
            app.label(controls,3,'当前面型显示');
            app.C.RemovalDisplay=uidropdown(controls, ...
                'Items',{'剔除前','剔除后','差值（前-后）'},'Value','剔除前', ...
                'Tag','RemovalDisplayMode','Enable','off', ...
                'ValueChangedFcn',@(~,~) app.removalDisplayChanged());
            app.place(app.C.RemovalDisplay,3,[2 4]);
            note=uilabel(controls,'Text', ...
                '标准 Noll 编号；单位圆 RMS 归一化；单位 nm。Z9/Z10 是三叶，球差是 Z11。仅减去勾选项，未选项保持不变。', ...
                'WordWrap','on'); app.place(note,4,[1 4]);
            maps=uigridlayout(rg,[1 2]);
            app.AxBeforeRemoval=uiaxes(maps,'Tag','RemovalBeforeAxes');
            app.AxAfterRemoval=uiaxes(maps,'Tag','RemovalAfterAxes');
            tab = uitab(tabs,'Title','zernike系数'); cg = uigridlayout(tab,[2 1]);
            cg.RowHeight = {'1x','1x'}; app.AxCoefficients = uiaxes(cg);
            app.CoefficientTable = uitable(cg);
            tab = uitab(tabs,'Title','强度图'); app.AxIntensity = uiaxes(uigridlayout(tab,[1 1]));
            tab = uitab(tabs,'Title','拟合残差'); app.AxResidual = uiaxes(uigridlayout(tab,[1 1]));
            tab=uitab(tabs,'Title','坐标畸变校正','Tag','OffnerDistortionTab');
            app.Distortion=WavefrontDistortionPanel(tab,@() app.Data);
            app.UIFigure.Visible = 'on';
            app.syncPupilControls();
        end
        function organizeSidebar(app,g)
            % 文件入口和执行按钮固定；参数按用途分页，避免长距离滚动。
            items=g.Children;
            shell=uigridlayout(g.Parent,[5 1]);shell.RowHeight={72,'1x',36,58,30};shell.Padding=[6 6 6 6];shell.RowSpacing=6;
            files=uigridlayout(shell,[2 2]);files.RowHeight={28,32};files.RowSpacing=6;files.Padding=[0 0 0 0];
            tabs=uitabgroup(shell);
            a=uitab(tabs,'Title','分析');analysis=uigridlayout(a,[11 2]);analysis.ColumnWidth={170,'1x'};analysis.RowHeight=repmat({30},1,11);analysis.Scrollable='on';
            a=uitab(tabs,'Title','口径');pupil=uigridlayout(a,[14 2]);pupil.ColumnWidth={170,'1x'};pupil.RowHeight=repmat({30},1,14);pupil.RowHeight{11}=55;pupil.Scrollable='on';
            a=uitab(tabs,'Title','文件信息');info=uigridlayout(a,[2 1]);info.RowHeight={'1x',130};
            actions=uigridlayout(shell,[1 2]);actions.Padding=[0 0 0 0];
            analysisRows=[4:12 25];pupilRows=[13:24 31 32];
            for k=1:numel(items)
                h=items(k);r=h.Layout.Row;col=h.Layout.Column;
                if r<=2,h.Parent=files;h.Layout.Row=r;h.Layout.Column=col;
                elseif r==26,h.Parent=actions;h.Layout.Row=1;h.Layout.Column=col;
                elseif r==28,h.Parent=info;h.Layout.Row=1;h.Layout.Column=1;
                elseif r==27,h.Parent=info;h.Layout.Row=2;h.Layout.Column=1;
                elseif r==29,h.Parent=shell;h.Layout.Row=4;h.Layout.Column=1;
                elseif r==30,h.Parent=shell;h.Layout.Row=5;h.Layout.Column=1;
                elseif r==3,h.Parent=analysis;h.Layout.Row=11;h.Layout.Column=col;
                elseif any(analysisRows==r),h.Parent=analysis;h.Layout.Row=find(analysisRows==r);h.Layout.Column=col;
                elseif any(pupilRows==r),h.Parent=pupil;h.Layout.Row=find(pupilRows==r);h.Layout.Column=col;
                end
            end
            app.C.Open.Text='打开 DAT / XYZ';app.C.Parse.Text='重新读取';
            app.C.Reconstruct.Text='计算 / 更新';app.C.Reconstruct.FontWeight='bold';
            delete(g);
        end
        function label(app,parent,row,text) 
            c = uilabel(parent,'Text',text); app.place(c,row,1);
        end
        function c = number(app,parent,row,text,value,limits)
            app.label(parent,row,text);
            c = uieditfield(parent,'numeric','Value',value,'Limits',limits, ...
                'ValueChangedFcn',@(~,~) app.markDirty()); app.place(c,row,2);
        end
        function c = check(app,parent,row,text,value)
            c = uicheckbox(parent,'Text',text,'Value',value, ...
                'ValueChangedFcn',@(~,~) app.markDirty()); app.place(c,row,[1 2]);
        end
        function place(~,component,row,col)
            component.Layout.Row = row; component.Layout.Column = col;
        end
        function options = getOptions(app)
            modes = {'auto','off','on'};
            q = 'height'; if strcmp(app.C.Quantity.Value,'转换波前 OPD'), q = 'opd'; end
            index = find(strcmp(app.C.Unwrap.Value,app.C.Unwrap.Items),1);
            options = struct('RadialOrder',app.C.Order.Value, ...
                'RemovePiston',app.C.Piston.Value,'RemoveTilt',app.C.Tilt.Value, ...
                'RemoveDefocus',app.C.Defocus.Value,'UnwrapMode',modes{index}, ...
                'Quantity',q,'OPDFactor',app.C.OPDFactor.Value, ...
                'Wavelength_nm',app.C.Wavelength.Value,'PixelSize_mm',app.C.PixelSize.Value,'Pupil',[]);
            options.PupilNormalization='selected';
            if strcmp(app.C.PupilNormalization.Value,'原始完整口径固定'),options.PupilNormalization='full';end
            if ~app.C.AutoPupil.Value
                options.Pupil = [app.C.CenterX.Value app.C.CenterY.Value app.C.Radius.Value];
            end
            if app.isCustomMaskActive()
                options.EvaluationMask=app.EvaluationMask;options.Pupil=[];
            end
        end
        function markDirty(app)
            % All existing parameter callbacks still enter here. Manual radius
            % and calibration edits update the sole diameter input consistently.
            if isfield(app.C,'RemovalChecks')
                if app.C.Defocus.Value && ismember(4,app.removedZernikeIdx)
                    app.removedZernikeIdx=app.removedZernikeIdx(app.removedZernikeIdx~=4);
                    return % Setter re-enters once with Z4 removed, preserving this callback.
                end
                app.C.RemovalChecks{1}.Enable='on';
                if app.C.Defocus.Value,app.C.RemovalChecks{1}.Enable='off';end
                app.C.RemovalChecks{1}.Tooltip='与左侧去 Power 互斥；Power 启用时此项取消并禁用，不自动恢复。';
            end
            if isfield(app.C,'EvaluationDiameter')
                app.syncPupilControls();
                if app.isCustomMaskActive()
                    % Read-only diameter shows enclosing normalization circle.
                elseif app.C.AutoPupil.Value
                    app.C.EvaluationDiameter.Value=0;
                else
                    app.C.EvaluationDiameter.Value=2*app.C.Radius.Value*app.C.PixelSize.Value;
                end
            end
            app.Result = []; app.C.Export.Enable = 'off';
            app.C.RemovalDisplay.Enable='off';
            app.clearProcessedViews();
            app.showHistory('参数已变更，请重新执行重建或剔除重算。');
            app.StatusText.Text = '参数已变更。';
        end
        function syncPupilControls(app)
            active=app.isCustomMaskActive();
            app.C.MaskEdit.Enable='off';if ~isempty(app.Data),app.C.MaskEdit.Enable='on';end
            if active && ~app.MaskModeWasActive
                app.SavedPupilSettings=[app.C.AutoPupil.Value app.C.CenterX.Value app.C.CenterY.Value app.C.Radius.Value];
            elseif ~active && app.MaskModeWasActive && ~isempty(app.SavedPupilSettings)
                previous=app.SavedPupilSettings;
                app.C.AutoPupil.Value=logical(previous(1)); app.C.CenterX.Value=previous(2);
                app.C.CenterY.Value=previous(3); app.C.Radius.Value=previous(4);
            end
            app.MaskModeWasActive=active;
            app.C.AutoPupil.Enable='on';
            if active
                selected=app.Data.Mask&app.EvaluationMask;
                reference=selected;
                if strcmp(app.C.PupilNormalization.Value,'原始完整口径固定'),reference=app.Data.Mask;end
                [row,col]=find(reference);cx=(min(col)+max(col))/2;cy=(min(row)+max(row))/2;
                radius=max(hypot(col-cx,row-cy));
                app.C.AutoPupil.Value=true;app.C.AutoPupil.Enable='off';
                app.C.CenterX.Value=cx;app.C.CenterY.Value=cy;app.C.Radius.Value=max(radius,eps);
                app.C.CenterX.Enable='off';app.C.CenterY.Enable='off';app.C.Radius.Enable='off';
                app.C.EvaluationDiameter.Value=2*radius*app.C.PixelSize.Value;
                app.C.EvaluationDiameter.Enable='off';app.C.ApplyDiameter.Enable='off';
                app.C.MaskStatus.Text=sprintf('手绘掩膜已替代直径：%d 个有效点；归一化：%s。',nnz(selected),app.C.PupilNormalization.Value);
                return
            end
            app.C.MaskStatus.Text='未启用手绘掩膜；使用评价直径。';
            manual=~app.C.AutoPupil.Value;
            state='off'; if manual, state='on'; end
            app.C.CenterX.Enable=state; app.C.CenterY.Enable=state; app.C.Radius.Enable=state;
            if ~manual && ~isempty(app.Data)
                [row,col]=find(app.Data.Mask);
                cx=(min(col)+max(col))/2; cy=(min(row)+max(row))/2;
                app.C.CenterX.Value=cx; app.C.CenterY.Value=cy;
                app.C.Radius.Value=max(hypot(col-cx,row-cy));
            end
            state='off'; if app.C.PixelSize.Value>0, state='on'; end
            app.C.EvaluationDiameter.Enable=state;
            if isempty(app.Data), app.C.ApplyDiameter.Enable='off';
            else, app.C.ApplyDiameter.Enable=state; end
        end
        function endianChanged(app)
            app.markDirty(); app.Data = []; app.C.Reconstruct.Enable = 'off';
            app.resetMaskState();
            app.C.RemovalRecalculate.Enable='off';
            app.C.ApplyDiameter.Enable='off';
            app.clearViews(); app.StatusText.Text = '字节序已变更，请重新解析文件。';
            app.MetadataText.Value = {'字节序已变更；请重新解析以更新元数据。'};
        end
        function openCallback(app)
            [file,folder] = uigetfile({'*.dat;*.xyz','ZYGO DAT / XYZ (*.dat, *.xyz)';'*.dat','MetroPro DAT (*.dat)';'*.xyz','ZYGO XYZ Format 1 (*.xyz)'},'打开干涉仪数据');
            if isequal(file,0), return; end
            app.Filename = fullfile(folder,file); app.C.File.Value = app.Filename;
            app.Data = []; app.Result = []; app.clearViews();
            app.resetMaskState();
            app.resetRemovalState();
            app.C.Reconstruct.Enable = 'off'; app.C.Export.Enable = 'off';
            app.C.RemovalRecalculate.Enable='off'; app.C.RemovalDisplay.Enable='off';
            app.C.ApplyDiameter.Enable='off';
            app.MetadataText.Value = {'已选择文件，点击“解析 / 重新解析”。'};
            app.StatusText.Text = '文件已选择。';
        end
        function parseCallback(app)
            if isempty(app.Filename), app.openCallback(); end
            if isempty(app.Filename), return; end
            try app.loadFile(app.Filename); catch err, app.showError(err); end
        end
        function reconstructCallback(app)
            try app.runReconstruction(); catch err, app.showError(err); end
        end
        function removalSelectionChanged(app)
            allowed=[4 5 6 7 8 11]; chosen=false(1,6);
            for k=1:6, chosen(k)=app.C.RemovalChecks{k}.Value; end
            app.removedZernikeIdx=allowed(chosen);
        end
        function resetRemovalState(app)
            % Never carry geometry/Power removal to a newly parsed DAT.
            % Piston/tilt alignment choices are deliberately retained.
            app.C.Defocus.Value=false;
            app.removedZernikeIdx=[];
            app.C.RemovalDisplay.Value='剔除前';
        end
        function removalRecalculateCallback(app)
            try app.recalculateSurface(); catch err, app.showError(err); end
        end
        function diameterRecalculateCallback(app)
            try app.recalculateWithDiameter(app.C.EvaluationDiameter.Value); catch err, app.showError(err); end
        end
        function diameterChanged(app)
            diameter=app.C.EvaluationDiameter.Value;
            if diameter>0 && app.C.PixelSize.Value<=0
                app.C.EvaluationDiameter.Value=0;
                app.showError(MException('Wavefront:DiameterCalibration','使用 mm 口径需要正的物方采样 mm/px。'));
                return
            end
            app.C.AutoPupil.Value=(diameter==0);
            if diameter>0, app.C.Radius.Value=diameter/(2*app.C.PixelSize.Value); end
            app.markDirty();
        end
        function removalDisplayChanged(app)
            if isempty(app.Result), return; end
            app.DisplayEvent='切换显示'; app.renderResult();
        end
        function exportCallback(app)
            folder = uigetdir(pwd,'选择导出结果的父目录');
            if isequal(folder,0), return; end
            [~,base] = fileparts(app.Filename);
            output = fullfile(folder,[base '_result_' datestr(now,'yyyymmdd_HHMMSS_FFF')]);
            try app.exportResults(output); catch err, app.showError(err); end
        end
        function showError(app,err)
            app.StatusText.Text = ['失败：' err.message];
            uialert(app.UIFigure,err.message,'数据处理错误');
        end
        function clearProcessedViews(app)
            if ~isempty(app.Profile),app.Profile.refresh();end
            axes = {app.AxProcessed,app.Ax3D,app.AxResidual,app.AxCoefficients, ...
                app.AxBeforeRemoval,app.AxAfterRemoval};
            for i=1:numel(axes), cla(axes{i}); end
            app.CoefficientTable.Data = table;
            if isfield(app.C,'ResultValues')
                for k=1:5, app.C.ResultValues{k}.Text='—'; end
                app.C.ResultContext.Text='参数已变更或尚未重算';
            end
        end
        function clearViews(app)
            app.clearProcessedViews(); cla(app.AxOriginal); cla(app.AxIntensity);
            if ~isempty(app.Distortion),app.Distortion.resetForData();end
            app.showHistory('尚无当前重建结果；计算历史保留。');
        end
        function renderResult(app)
            r = app.Result;
            if strcmp(r.Options.Quantity,'height'), label = '文件高度 / 面形';
            else, label = sprintf('转换波前 OPD（倍率 %.6g）',r.Options.OPDFactor); end
            wfPlotMap(app.AxOriginal,r,r.Original_nm,[label '：原始 (nm)']);
            applied=isfield(r,'RemovalApplied') && r.RemovalApplied;
            shown=r.Processed_nm; displayName='剔除前'; coefficient=r.Coefficients.Processed_nm;
            shownResidual=r.Residual_nm; removed=[];
            if applied
                removed=r.removedZernikeIdx;
                if strcmp(app.C.RemovalDisplay.Value,'剔除后')
                    shown=r.AfterRemoval_nm; displayName='剔除后';
                    coefficient=r.Coefficients.AfterRemovalCoefficient_nm;
                    shownResidual=r.AfterRemovalResidual_nm;
                elseif strcmp(app.C.RemovalDisplay.Value,'差值（前-后）')
                    shown=r.Difference_nm; displayName='差值（前-后）';
                    coefficient=r.Coefficients.GeometricRemoved_nm;
                    shownResidual=r.Difference_nm; shownResidual(r.Mask)=0;
                end
            end
            b=wfSurfaceStats(shown,r.Options.Wavelength_nm);
            r.Coefficients.NollIndex=wfNollIndex([r.Coefficients.n,r.Coefficients.m]);
            r.Displayed_nm=shown; r.DisplayedSurface=displayName; r.DisplayedStatistics=b;
            r.CustomMask=struct('Active',app.isCustomMaskActive(), ...
                'Policy','Custom mask replaces diameter; normalization reference independently selectable', ...
                'PupilNormalization',r.Options.PupilNormalization, ...
                'Coordinates','local phase pixels [column,row], 1-based; rows downward', ...
                'Definition',app.MaskDefinition);
            r.ResultsModule=wfResultsModule(r,shown,displayName);
            app.Result=r;
            if ~isempty(app.Profile),app.Profile.refresh();end
            app.refreshResultsModule(r.ResultsModule,label);
            wfPlotMap(app.AxProcessed,r,shown,[label '：' displayName ' (nm)']);
            app.AxOriginal.Title.FontSize=9; app.AxProcessed.Title.FontSize=11;
            wfPlotMap(app.AxResidual,r,shownResidual,'当前面型的 Zernike 拟合残差 (nm)');
            wfPlotMap(app.AxBeforeRemoval,r,r.Processed_nm,'几何像差剔除前 (nm)');
            wfPlotMap(app.AxAfterRemoval,r,shown,['当前显示：' displayName ' (nm)']);
            step = max(1,ceil(max(size(r.Processed_nm))/160));
            iy = 1:step:numel(r.Y); ix = 1:step:numel(r.X);
            [xx,yy] = meshgrid(r.X(ix),r.Y(iy)); cla(app.Ax3D);
            surf(app.Ax3D,xx,yy,shown(iy,ix),'EdgeColor','none');
            view(app.Ax3D,35,30); axis(app.Ax3D,'tight'); colorbar(app.Ax3D);
            xlabel(app.Ax3D,['X (' r.AxisUnit ')']); ylabel(app.Ax3D,['Y (' r.AxisUnit ')']);
            zlabel(app.Ax3D,'nm'); title(app.Ax3D,wfMetricTitle([label '：' displayName ' 3D'],b), ...
                'Interpreter','none','FontSize',11);
            cla(app.AxCoefficients); bar(app.AxCoefficients, ...
                r.Coefficients.Sequence,coefficient);
            xlabel(app.AxCoefficients,'序号：n 递增；m=-n:2:n'); ylabel(app.AxCoefficients,'系数 (nm)');
            app.CoefficientTable.Data = r.Coefficients;
            a = r.Statistics.Original; c=wfSurfaceStats(shownResidual,r.Options.Wavelength_nm);
            terms='无'; if ~isempty(removed), terms=strjoin(arrayfun(@(j) sprintf('Z%d',j),removed,'UniformOutput',false),', '); end
            entry={['[' datestr(now,'yyyy-mm-dd HH:MM:SS') '] ' app.DisplayEvent], ...
                [label '；当前显示：' displayName], ['输入文件：' app.Filename], ...
                ['已剔除项（标准 Noll）：' terms], ...
                sprintf('低阶预处理：去活塞=%d；去倾斜=%d；去 Power=%d（与几何 Z4 互斥）', ...
                    r.Options.RemovePiston,r.Options.RemoveTilt,r.Options.RemoveDefocus), ...
                '归一化：单位圆 RMS 归一化；计算单位：nm', ...
                sprintf('评价波长 λ = %.8f nm；波数 = nm / λ',r.Options.Wavelength_nm), ...
                sprintf('当前面型：PV = %.3f nm, RMS = %.3f nm',b.PV_nm,b.RMS_nm), ...
                sprintf('当前面型：PV = %.6f λ, RMS = %.6f λ',b.PV_waves,b.RMS_waves), ...
                sprintf('有效点 %d；原始 PV / RMS = %.6f / %.6f nm',b.Count,a.PV_nm,a.RMS_nm), ...
                sprintf('当前面型 PV / RMS = %.6f / %.6f nm',b.PV_nm,b.RMS_nm), ...
                sprintf('当前面型 PV / RMS = %.8f / %.8f 波',b.PV_waves,b.RMS_waves), ...
                sprintf('拟合残差 PV / RMS = %.6f / %.6f nm',c.PV_nm,c.RMS_nm), ...
                sprintf('解包裹 %d；拟合条件数 %.4g',r.Unwrap.Applied,r.FitCondition)};
            if isfield(r,'SkippedRemovalIdx') && ismember(4,r.SkippedRemovalIdx)
                entry=[entry(:);{'已跳过 Z4：去 Power 已启用，防止再次扣除离焦。'}];
            end
            entry=[entry(:);{sprintf('评价圆瞳：[cx cy R] = [%.6f %.6f %.6f] pixel',r.Pupil); ...
                ['归一化选项：' app.C.PupilNormalization.Value]; ...
                ['口径来源：' r.PupilSource]; ...
                '有效点掩膜用于全部拟合与 PV/RMS；未平滑、未自动剔除尖峰。'}];
            if r.CustomMask.Active
                entry=[entry;{'手绘掩膜：启用并替代评价直径；归一化按左侧选项确定，不扩大实际选区。'}];
            end
            s=r.ResultsModule;
            entry=[entry;{sprintf('Power（剔除前曲率）= %.6f nm = %.8f λ',s.Power_nm,s.Power_waves); ...
                sprintf('Size X / Size Y = %.6f / %.6f %s（有效点中心包围尺寸）',s.SizeX,s.SizeY,s.SizeUnit)}];
            if r.Options.PixelSize_mm>0
                entry=[entry;{sprintf('评价圆瞳直径 = %.6f mm；物方采样 = %.9f mm/px', ...
                    2*r.Pupil(3)*r.Options.PixelSize_mm,r.Options.PixelSize_mm)}];
            end
            if applied
                p=r.Statistics.BeforeRemoval; q=r.Statistics.AfterRemoval;
                entry=[entry(:);{sprintf('剔除前：PV = %.3f nm, RMS = %.3f nm',p.PV_nm,p.RMS_nm); ...
                    sprintf('剔除前：PV = %.6f λ, RMS = %.6f λ',p.PV_waves,p.RMS_waves); ...
                    sprintf('剔除后：PV = %.3f nm, RMS = %.3f nm',q.PV_nm,q.RMS_nm); ...
                    sprintf('剔除后：PV = %.6f λ, RMS = %.6f λ',q.PV_waves,q.RMS_waves)}];
            end
            app.CalculationHistory=[app.CalculationHistory(:);{'----------------------------------------'};entry(:)];
            app.showHistory('');
        end
        function showHistory(app,status)
            value=app.CalculationHistory(:);
            if ~isempty(status), value=[value;{status}]; end
            if isempty(value), value={'尚无重建结果'}; end
            app.MetricsText.Value=value;
            % Base MATLAB R2020b+; show the latest entry without discarding history.
            if ismethod(app.MetricsText,'scroll'), scroll(app.MetricsText,'bottom'); end
        end
        function refreshResultsModule(app,s,quantity)
            mode='当前选区';if strcmp(s.PupilNormalization,'full'),mode='完整口径固定';end
            app.C.ResultContext.Text=sprintf('%s | %s\nλ=%.5f nm | %d 点\n归一化：%s', ...
                quantity,s.DisplayedSurface,s.Wavelength_nm,s.Count,mode);
            if isfinite(s.Power_nm)
                app.C.ResultValues{1}.Text=sprintf('%s\n%.3f nm',s.DisplayText.Power,s.Power_nm);
            else
                app.C.ResultValues{1}.Text='无法拟合';
            end
            app.C.ResultValues{2}.Text=sprintf('%s\n%.3f nm',s.DisplayText.PV,s.PV_nm);
            app.C.ResultValues{3}.Text=sprintf('%s\n%.3f nm',s.DisplayText.RMS,s.RMS_nm);
            app.C.ResultValues{4}.Text=sprintf('%.3f %s',s.SizeX,s.SizeUnit);
            app.C.ResultValues{5}.Text=sprintf('%.3f %s',s.SizeY,s.SizeUnit);
        end
        function active=isCustomMaskActive(app)
            active=~isempty(app.EvaluationMask)&&isfield(app.C,'UseMask')&&app.C.UseMask.Value&&~isempty(app.Data);
        end
        function closeMaskEditor(app)
            if ~isempty(app.MaskEditor)&&isvalid(app.MaskEditor),delete(app.MaskEditor);end
            app.MaskEditor=[];
        end
        function resetMaskState(app)
            app.closeMaskEditor();app.EvaluationMask=[];app.MaskDefinition=struct('Rules',{{}});
            app.SavedPupilSettings=[];app.MaskModeWasActive=false;
            app.C.UseMask.Value=false;app.C.UseMask.Enable='off';app.C.MaskEdit.Enable='off';
            app.C.AutoPupil.Enable='on';app.C.MaskStatus.Text='未启用手绘掩膜；使用评价直径。';
        end
        function openMaskEditorCallback(app)
            try app.openMaskEditor();catch err,app.showError(err);end
        end
        function acceptEditorMask(app,mask,definition,recalculate)
            app.setEvaluationMask(mask,definition);
            if recalculate,app.recalculateSurface();end
        end
    end
end

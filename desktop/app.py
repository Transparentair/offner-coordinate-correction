"""Offner Desktop standalone Windows application."""
import os
os.environ.setdefault("OPENBLAS_NUM_THREADS","4")
os.environ.setdefault("QT_API","pyside6")

from datetime import datetime
from pathlib import Path
import sys

import numpy as np
from PySide6.QtCore import QObject, QRunnable, QSettings, Qt, QThreadPool, Signal
from PySide6.QtGui import QDesktopServices, QImage, QPainter
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (QApplication,QCheckBox,QComboBox,QDialog,QDialogButtonBox,QDoubleSpinBox,QFileDialog,QFormLayout,
    QGridLayout,QGroupBox,QHBoxLayout,QHeaderView,QLabel,QMainWindow,QMessageBox,QPushButton,
    QScrollArea,QSpinBox,QSplitter,QStatusBar,QTabWidget,QTableWidget,QTableWidgetItem,QVBoxLayout,QWidget)

from analysis import Options, aperture, export_analysis, metrics, reconstruct
from formats import read_measurement
from grid_sag import export_corrected_sag, export_measurement_sag
from tracing import Settings, export_result, import_result, prepare
from surface_view import SurfaceView
from views import MapView, Plot, corrected_image


VERSION="2.0.4"
ROOT=Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parent.parent))


class WorkSignals(QObject):
    done=Signal(object,object)


class Work(QRunnable):
    def __init__(self, func):
        super().__init__();self.func=func;self.signals=WorkSignals()

    def run(self):
        try:
            self.signals.done.emit(self.func(),None)
        except Exception as error:
            self.signals.done.emit(None,error)


def combo(*items):
    box=QComboBox()
    for item in items:
        if isinstance(item,tuple):
            box.addItem(*item)
        else:
            box.addItem(item,item)
    return box


def number(value,lo,hi,decimals=None,step=None):
    box=QSpinBox() if decimals is None else QDoubleSpinBox()
    if decimals is not None:
        box.setDecimals(decimals)
    box.setRange(lo,hi);box.setValue(value)
    if step is not None:
        box.setSingleStep(step)
    box.setKeyboardTracking(False)
    return box


def button(text,callback,primary=False):
    b=QPushButton(text);b.clicked.connect(callback)
    b.setProperty("primary",primary)
    return b


def card(text,child):
    box=QGroupBox(text); layout=QVBoxLayout(box);layout.addWidget(child)
    return box


def scroll(widget):
    area=QScrollArea();area.setWidgetResizable(True);area.setWidget(widget)
    return area


def new_path(parent,prefix):
    return Path(parent)/(prefix+datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3])


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"Offner · 干涉图分析与坐标校正 {VERSION}")
        self.resize(1410,890)
        self.preferences=QSettings("Offner","Desktop")
        self.data=None;self.result=None;self.correction=None;self.roi=None;self.task=None
        self.busy=False;self.work=None;self.corrected_display=None
        self.main=QTabWidget();self.setCentralWidget(self.main)
        self.setStatusBar(QStatusBar())
        self.wavefront_page();self.trace_page()
        self.statusBar().showMessage("打开 MetroPro DAT 或标准 ZYGO XYZ")

    def submit(self,caption,func,done):
        if self.busy:
            self.statusBar().showMessage("上一项计算仍在运行")
            return
        self.busy=True;self.statusBar().showMessage(caption)
        self.orientation.setEnabled(False)
        self.work=Work(func)
        self.work_done=done
        self.work.signals.done.connect(self.finish_work,Qt.ConnectionType.QueuedConnection)
        QThreadPool.globalInstance().start(self.work)

    def finish_work(self,result,error):
        self.busy=False; self.work=None
        self.orientation.setEnabled(True)
        if error is None:
            try:
                self.work_done(result)
                return
            except Exception as problem:
                error=problem
        self.statusBar().showMessage(str(error));QMessageBox.warning(self,"Offner",str(error))

    def split_tab(self,name,left,right):
        split=QSplitter(); pane=scroll(left);pane.setMinimumWidth(315);pane.setMaximumWidth(440)
        split.addWidget(pane);split.addWidget(right);split.setSizes([350,1060]);split.setStretchFactor(1,1)
        self.main.addTab(split,name)

    def wavefront_page(self):
        sidebar=QWidget();side=QVBoxLayout(sidebar)
        row=QHBoxLayout();row.addWidget(button("打开 DAT / XYZ",self.open_file,True));row.addWidget(button("重新读取",self.reload));side.addLayout(row)
        self.filename=QLabel("尚未打开文件");self.filename.setWordWrap(True);side.addWidget(self.filename)
        options=QTabWidget();side.addWidget(options)
        general=QWidget();form=QFormLayout(general)
        self.endian=combo(("自动","auto"),("大端","big"),("小端","little"));form.addRow("强度字节序",self.endian)
        self.quantity=combo(("文件高度 / 面形",False),("转换波前 OPD",True));form.addRow("评价量",self.quantity)
        self.factor=number(2,.00001,1000,5,.1);form.addRow("高度 → OPD 倍率",self.factor)
        self.wavelength=number(632.8,.01,100000,8,.1);form.addRow("波长 / nm",self.wavelength)
        self.pitch=number(0,0,1000,9,.01);form.addRow("物方采样 / mm·px⁻¹",self.pitch)
        self.unwrap=combo(("按文件头","auto"),("关闭","off"),("强制开启","on"));form.addRow("解包裹",self.unwrap)
        self.order=number(6,0,10);form.addRow("Zernike 径向阶数",self.order)
        self.remove={}
        for text,key,default in [("去活塞","piston",True),("去倾斜","tilt",True),("去离焦（Power）","defocus",False)]:
            check=QCheckBox(text);check.setChecked(default);form.addRow(check);self.remove[key]=check
        options.addTab(general,"分析")
        aperture_box=QWidget();form=QFormLayout(aperture_box)
        self.pupil_x=number(0,-200000,200000,3);self.pupil_y=number(0,-200000,200000,3)
        self.pupil_size=number(0,0,100000,5,.5)
        form.addRow("评价圆心 X / 原相机 px",self.pupil_x);form.addRow("评价圆心 Y / 原相机 px",self.pupil_y)
        form.addRow("评价直径 / mm（0 自动）",self.pupil_size)
        self.normalization=combo(("当前选区自动",False),("固定原始口径",True));form.addRow("归一化圆",self.normalization)
        self.roi_shape=combo(("平移 / 点选",None),("圆形","circle"),("矩形","rectangle"),("椭圆","ellipse"),("多边形","polygon"),("自由手绘","free"))
        self.roi_operation=combo(("替换当前掩膜","replace"),("加选区域","add"),("只保留交集","intersect"),("剔除区域","subtract"))
        form.addRow("在原始图绘制",self.roi_shape);form.addRow("掩膜操作",self.roi_operation)
        form.addRow(button("清除手绘掩膜",self.clear_roi));options.addTab(aperture_box,"口径 / 掩膜")
        self.info=QLabel();self.info.setWordWrap(True);side.addWidget(self.info)
        row=QHBoxLayout();row.addWidget(button("计算 / 更新",self.run_analysis,True));row.addWidget(button("导出分析",self.save_analysis));side.addLayout(row)
        side.addWidget(button("导出 Zemax Grid Sag…",self.save_grid_sag))
        self.stats=QLabel("等待测量数据");self.stats.setWordWrap(True);side.addWidget(self.stats);side.addStretch()
        tabs=QTabWidget()
        map_page=QWidget();g=QGridLayout(map_page)
        self.raw=MapView();self.processed=MapView();self.fitted=MapView();self.residual=MapView()
        for i,(title,view) in enumerate(zip(("原始干涉图","当前面形","拟合面形","拟合残差"),(self.raw,self.processed,self.fitted,self.residual))):
            g.addWidget(card(title,view),i//2,i%2)
        tabs.addTab(map_page,"干涉图")
        self.surface=SurfaceView();tabs.addTab(self.surface,"三维")
        profile=QWidget();pl=QVBoxLayout(profile);self.profile_label=QLabel("点击干涉图中的位置，显示水平与垂直截线");pl.addWidget(self.profile_label)
        row=QHBoxLayout();self.profile_row=number(1,1,100000);self.profile_col=number(1,1,100000)
        row.addWidget(QLabel("相位窗口行"));row.addWidget(self.profile_row);row.addWidget(QLabel("列"));row.addWidget(self.profile_col)
        self.profile_mode=combo(("原始干涉图","raw"),("当前面形","shown"));row.addWidget(self.profile_mode);pl.addLayout(row)
        split=QSplitter();self.profile_map=MapView();self.profile=Plot()
        split.addWidget(self.profile_map);split.addWidget(self.profile);split.setSizes([460,540]);split.setStretchFactor(0,1);split.setStretchFactor(1,1)
        pl.addWidget(split,1);tabs.addTab(profile,"面形截线")
        self.profile_data=None;self.profile_map.selected.connect(self.raw_pick)
        self.profile_mode.currentIndexChanged.connect(self.update_profile)
        for spin in (self.profile_row,self.profile_col):spin.valueChanged.connect(self.update_profile)
        geom=QWidget();gl=QVBoxLayout(geom);row=QHBoxLayout();self.noll={}
        for j,title in [(4,"离焦"),(5,"像散1"),(6,"像散2"),(7,"彗差1"),(8,"彗差2"),(11,"球差")]:
            ck=QCheckBox(f"Z{j} {title}");self.noll[j]=ck;row.addWidget(ck)
        row.addWidget(button("按勾选项重算",self.run_analysis));gl.addLayout(row)
        self.shown=combo("处理后","剔除后","剔除差值","原始");gl.addWidget(self.shown);self.shown.currentIndexChanged.connect(self.update_analysis_views)
        self.geometry=MapView();gl.addWidget(self.geometry,1);tabs.addTab(geom,"几何像差剔除")
        self.coeff=QTableWidget(0,9);self.coeff.setHorizontalHeaderLabels(["序号","Noll","n","m","原系数 nm","低阶去除","处理后","几何去除","最终系数"])
        self.coeff.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch);tabs.addTab(self.coeff,"Zernike 系数")
        intensity=QWidget();il=QVBoxLayout(intensity);self.intensity_frame=number(1,1,1);il.addWidget(self.intensity_frame);self.intensity_frame.valueChanged.connect(self.show_intensity)
        self.intensity=MapView();il.addWidget(self.intensity);tabs.addTab(intensity,"强度图")
        tabs.currentChanged.connect(self.update_analysis_detail)
        self.analysis_tabs=tabs
        self.roi_shape.currentIndexChanged.connect(self.change_roi_mode)
        self.raw.selected.connect(self.raw_pick);self.raw.roi_edited.connect(self.edit_roi)
        self.split_tab("干涉图分析",sidebar,tabs)

    def open_file(self):
        path,_=QFileDialog.getOpenFileName(self,"打开干涉图",self.preferences.value("lastFolder",""),"干涉数据 (*.dat *.xyz)")
        if path:self.load(Path(path))

    def reload(self):
        if hasattr(self,"last_file"):
            self.load(self.last_file)

    def load(self,path):
        self.last_file=path;endian=self.endian.currentData()
        self.submit("正在读取测量文件…",lambda:read_measurement(path,endian),self.loaded)

    def loaded(self,data):
        self.data=data;self.result=None;self.correction=None;self.roi=None;self.corrected_display=None;self.task=None
        self.preferences.setValue("lastFolder",str(data.path.parent))
        self.filename.setText(data.path.name)
        h,w=data.height.shape;valid=int(data.mask.sum())
        header=data.meta or {}
        self.info.setText(f"{header.get('format','')} · {w} × {h} · {valid:,} 有效点\n相位窗口 ({data.origin[0]}, {data.origin[1]}) px · λ {data.wavelength:.6g} nm\n比例因子 {data.scale:g} · 物方采样 {data.pitch:.8g} mm")
        self.wavelength.setValue(data.wavelength);self.pitch.setValue(max(0,data.pitch));self.pupil_size.setValue(0)
        x,y,_=aperture(data.mask);self.pupil_x.setValue(x+data.origin[0]);self.pupil_y.setValue(y+data.origin[1])
        self.profile_row.setMaximum(h);self.profile_col.setMaximum(w);self.profile_row.setValue(h//2+1);self.profile_col.setValue(w//2+1)
        for ck in self.noll.values():ck.setChecked(False)
        axes=self.camera_axes()
        self.raw.set_data(data.height,axes=axes);self.trace_original.set_data(data.height,axes=axes)
        self.profile_data=None
        for view in (self.processed,self.fitted,self.residual,self.geometry,self.trace_corrected,self.profile_map):view.set_data(None)
        self.coeff.setRowCount(0);self.surface.set_data(None);self.radial.plot(lambda f:None);self.displacement.plot(lambda f:None)
        self.orientation.setCurrentIndex(0);self.trace_status.setText(f"{valid:,} 个有效测量像素")
        self.intensity_frame.setMaximum(data.intensity.shape[0] if data.intensity is not None else 1)
        self.show_intensity();self.update_profile();self.show_metrics(data.height)
        self.statusBar().showMessage(f"已读取 {data.path.name}")

    def show_intensity(self):
        if self.data is None:return
        raw=self.data.intensity
        origin=(self.data.meta or {}).get('intensity_origin',(0,0))
        self.intensity.set_data(None if raw is None else raw[self.intensity_frame.value()-1].astype(float),grayscale=True,
                                axes=(*origin,1.,1.,'X / px','Y / px'),unit='counts')

    def camera_axes(self):
        return (*self.data.origin,1.,1.,'X / px','Y / px')

    def clear_roi(self):
        self.raw.cancel_roi()
        self.roi=None
        if self.data is not None:self.raw.set_data(self.data.height,reset=False)

    def edit_roi(self,path):
        if self.data is None:return
        h,w=self.data.height.shape; bitmap=QImage(w,h,QImage.Format.Format_Grayscale8);bitmap.fill(0)
        painter=QPainter(bitmap);painter.fillPath(path,Qt.GlobalColor.white);painter.end()
        selection=np.frombuffer(bitmap.bits(),dtype=np.uint8,count=bitmap.sizeInBytes()).reshape(h,bitmap.bytesPerLine())[:,:w]>0
        how=self.roi_operation.currentData()
        if how=="add" and self.roi is not None:selection|=self.roi
        elif how=="intersect":selection&=self.data.mask if self.roi is None else self.roi
        elif how=="subtract":selection=(self.data.mask if self.roi is None else self.roi)&~selection
        self.roi=selection
        self.raw.set_data(np.where(selection,self.data.height,np.nan),limits=self.raw.range,reset=False)
        self.statusBar().showMessage(f"掩膜有效点 {np.count_nonzero(selection&self.data.mask):,}，点击计算 / 更新应用")

    def change_roi_mode(self,*_):
        self.raw.cancel_roi()
        self.raw.roi_mode=self.roi_shape.currentData()

    def raw_pick(self,x,y):
        if self.data is None:return
        if 0<=x<self.data.height.shape[1] and 0<=y<self.data.height.shape[0]:
            for control,index in [(self.profile_row,int(y)),(self.profile_col,int(x))]:
                control.blockSignals(True);control.setValue(index+1);control.blockSignals(False)
            if self.analysis_tabs.currentIndex()!=2:
                self.analysis_tabs.setCurrentIndex(2)
            else:self.update_profile()

    def run_analysis(self):
        if self.data is None:return
        data=self.data; pitch=self.pitch.value();diameter=self.pupil_size.value();pupil=None
        if diameter>0 and pitch<=0:
            QMessageBox.warning(self,"口径","按毫米设置直径前请填写物方采样间距。");return
        if diameter>0:pupil=(self.pupil_x.value()-data.origin[0],self.pupil_y.value()-data.origin[1],diameter/(2*pitch))
        opt=Options(order=self.order.value(),unwrap=self.unwrap.currentData(),opd=self.quantity.currentData(),opd_factor=self.factor.value(),
                    wavelength=self.wavelength.value(),pitch=pitch,pupil=pupil,fixed_normalization=self.normalization.currentData(),
                    remove=tuple(j for j,c in self.noll.items() if c.isChecked()),**{k:v.isChecked() for k,v in self.remove.items()})
        roi=self.roi
        self.submit("正在重建面形和拟合 Zernike…",lambda:reconstruct(data,opt,roi),self.analysis_ready)

    def analysis_ready(self,result):
        self.result=result
        self.coeff.setRowCount(len(result["coeff"]))
        for r,line in enumerate(result["coeff"]):
            for c,value in enumerate(line):self.coeff.setItem(r,c,QTableWidgetItem(f"{value:.8g}"))
        self.shown.setCurrentText("剔除后" if result["actual_remove"] else "处理后")
        self.update_analysis_views();self.statusBar().showMessage("面形计算完成")

    def selected_surface(self):
        return self.result["maps"][self.shown.currentData()] if self.result is not None else self.data.height

    def update_analysis_views(self):
        if self.result is None:return
        z=self.selected_surface()
        unit='mm' if self.result['pitch'] else 'px'
        axes=(self.result['axis_x'][0],self.result['axis_y'][0],self.result['pitch'] or 1,-(self.result['pitch'] or 1),f'X / {unit}',f'Y / {unit}')
        self.processed.set_data(z,reset=False,axes=axes);self.geometry.set_data(z,reset=False,axes=axes)
        residual=self.result["maps"]["拟合残差"]
        fitted=self.result["maps"]["拟合"]
        if self.shown.currentData()=="剔除后":fitted=fitted-self.result["maps"]["剔除差值"]
        if self.shown.currentData()=="剔除差值":fitted=z;residual=np.where(np.isfinite(z),0,np.nan)
        if self.shown.currentData()=="原始":fitted=fitted+self.result["maps"]["已去低阶"]
        self.fitted.set_data(fitted,reset=False,axes=axes);self.residual.set_data(residual,reset=False,axes=axes)
        self.show_metrics(z);self.update_analysis_detail()

    def update_analysis_detail(self,*_):
        if self.data is None:return
        if self.analysis_tabs.currentIndex()==1:
            self.surface.set_data(self.selected_surface(),self.pitch.value())
        if self.analysis_tabs.currentIndex()==2:self.update_profile()

    def show_metrics(self,z):
        s=metrics(z,self.wavelength.value());r,c=np.where(np.isfinite(z));p=self.pitch.value() or 1
        power=f"\nPower {self.result['power_nm']:.3f} nm" if self.result is not None else ""
        self.stats.setText(f"{s['count']:,} 点 · PV {s['pv_nm']:.3f} nm ({s['pv_waves']:.5g} λ)\n"
                           f"RMS {s['rms_nm']:.3f} nm ({s['rms_waves']:.5g} λ){power}\n"
                           f"有效跨度 {np.ptp(c)*p:.3f} × {np.ptp(r)*p:.3f} {'mm' if self.pitch.value() else 'px'}")

    def update_profile(self,*_):
        if self.data is None or self.analysis_tabs.currentIndex()!=2:return
        r,c=self.profile_row.value()-1,self.profile_col.value()-1
        z=self.data.height if self.profile_mode.currentData()=='raw' else self.selected_surface()
        pitch=self.pitch.value()
        if r>=z.shape[0] or c>=z.shape[1]:return
        self.profile_label.setText(f"原相机坐标 ({self.data.origin[0]+c}, {self.data.origin[1]+r}) px")
        if self.profile_data is not z:
            self.profile_map.set_data(z,reset=self.profile_data is None,axes=self.camera_axes());self.profile_data=z
        self.profile_map.mark(c+.5,r+.5,cross=True)
        def plot(figure):
            h=figure.add_subplot(211);v=figure.add_subplot(212)
            if pitch>0:
                x=(np.arange(z.shape[1])-(z.shape[1]-1)/2)*pitch
                y=((z.shape[0]-1)/2-np.arange(z.shape[0]))*pitch
            else:
                x=np.arange(z.shape[1])+self.data.origin[0];y=np.arange(z.shape[0])+self.data.origin[1]
            h.plot(x,z[r,:]);h.set(xlabel=f"X ({'mm' if pitch else 'px'})",ylabel="Z (nm)")
            v.plot(y,z[:,c]);v.set(xlabel=f"Y ({'mm' if pitch else 'px'})",ylabel="Z (nm)")
        self.profile.plot(plot)

    def save_analysis(self):
        if self.result is None:return
        folder=QFileDialog.getExistingDirectory(self,"选择输出父目录")
        if folder:
            dest=new_path(folder,"wavefront_");data,result=self.data,self.result
            self.submit("正在导出面形分析…",lambda:export_analysis(dest,data,result),lambda _:self.statusBar().showMessage(str(dest)))

    def save_grid_sag(self, corrected=False):
        if self.data is None or self.busy:
            return
        data, result = self.data, self.correction
        if corrected and (result is None or result.report['mode']=='preview'):
            QMessageBox.information(self,'Zemax Grid Sag','请先导入全像素或正向映射网格的校正结果。')
            return
        dialog=QDialog(self);dialog.setWindowTitle('导出 Zemax Grid Sag')
        form=QFormLayout(dialog)
        note=QLabel('校正后导出使用主镜原坐标。' if corrected else '原始网格以数组几何中心为坐标基准，默认列向右为 +X、行向下为 −Y。')
        note.setWordWrap(True);form.addRow(note)
        step=number(self.trace_step.value() if corrected else self.pitch.value(),0,10000,9,.1)
        gain=number(1,-1000,1000,8,.1)
        form.addRow('物方采样间距 / mm',step);form.addRow('文件高度 → 矢高系数',gain)
        hint=QLabel('已是表面矢高用 1；近法向反射 OPD 转面形可用 0.5。若 Zemax 局部 +Z 与测量正号相反，用负系数。')
        hint.setWordWrap(True);form.addRow(hint)
        if not corrected:
            cx=number(0,-100000,100000,8);cy=number(0,-100000,100000,8)
            flip_x=QCheckBox();flip_y=QCheckBox()
            form.addRow('网格中心 X / mm',cx);form.addRow('网格中心 Y / mm',cy)
            form.addRow('翻转 X',flip_x);form.addRow('翻转 Y',flip_y)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);form.addRow(buttons)
        if dialog.exec()!=QDialog.DialogCode.Accepted:
            return
        spacing, height_gain=step.value(),gain.value()
        if spacing<=0 or height_gain==0:
            QMessageBox.warning(self,'Zemax Grid Sag','物方采样间距必须为正，高度系数不能为零。');return
        name=data.path.with_name(f"{data.path.stem}_{'mirror_' if corrected else ''}grid_sag.dat")
        file,_=QFileDialog.getSaveFileName(self,'保存 Zemax 网格矢高',str(name),'Zemax Grid Sag (*.dat)')
        if not file:
            return
        path=Path(file)
        if not path.suffix:
            path=path.with_suffix('.dat')
        if corrected:
            continuous=self.sampling.currentData()
            run=lambda:export_corrected_sag(path,result,spacing,continuous,gain=height_gain)
        else:
            center=(cx.value(),cy.value());fx,fy=flip_x.isChecked(),flip_y.isChecked()
            run=lambda:export_measurement_sag(path,data,spacing,center,gain=height_gain,flip_x=fx,flip_y=fy)
        self.submit('正在生成 Zemax Grid Sag…',run,
                    lambda sizes:self.statusBar().showMessage(f'{path} · {sizes[0]} × {sizes[1]} · {sizes[2]:,} 有效点'))

    def trace_page(self):
        side_widget=QWidget();side=QVBoxLayout(side_widget)
        row=QHBoxLayout();row.addWidget(button("生成追迹请求 TXT",self.prepare_trace,True));row.addWidget(button("导入 Zemax 结果",self.load_trace));side.addLayout(row)
        row=QHBoxLayout();self.export_kind=combo(("完整包 / 报告","bundle"),("DAT","dat"),("标准 ZYGO XYZ","zygo"),("物理点表 XYZ","points"),("Zemax Grid Sag","grid_sag"))
        row.addWidget(self.export_kind);row.addWidget(button("导出结果",self.save_trace));side.addLayout(row)
        controls=QTabWidget();side.addWidget(controls);self.trace_params={}
        basic=QWidget();form=QFormLayout(basic)
        self.trace_mode=combo(("全部有效像素","full"),("正向映射网格","grid"),("200 点预览","preview"));form.addRow("请求范围",self.trace_mode)
        self.trace_params["divisions"]=number(40,4,256);form.addRow("网格细度",self.trace_params["divisions"])
        self.trace_params["grid_tolerance"]=number(5,.0001,100000,4,.5);form.addRow("网格校验阈值 / μm",self.trace_params["grid_tolerance"])
        self.trace_step=number(1,.001,10000,6,.1);form.addRow("输出间距 / mm",self.trace_step)
        self.sampling=combo(("原值落格",False),("连续网格（局部补点）",True));form.addRow("DAT / XYZ 导出",self.sampling)
        self.orientation=combo(("与相机同向",True),("主镜原坐标",False));form.addRow("校正图方向",self.orientation)
        self.orientation.currentIndexChanged.connect(self.change_view)
        form.addRow(button("ZPL 宏位置…",self.macro_location));controls.addTab(basic,"追迹任务")
        optics=QWidget();form=QFormLayout(optics)
        for key,label,value,lo,hi,decimals in [
            ("mirror","主镜面号",6,1,10000,None),("ret","RET 面号",11,2,10000,None),("stop","光阑面号",6,1,10000,None),
            ("wave","波长序号",1,1,10000,None),("wavelength","模型波长 / μm",.6328,.000001,10000,10),
            ("config","配置序号",1,1,10000,None),("hx","归一化视场 Hx",0,-1,1,8),("hy","归一化视场 Hy",0,-1,1,8),
            ("tolerance","RET 命中容差 / mm",1e-7,1e-12,1,12),("iterations","最多迭代轮数",20,1,100,None),
            ("near","近轴参考步长",1e-4,1e-9,.009999,9)]:
            self.trace_params[key]=number(value,lo,hi,decimals);form.addRow(label,self.trace_params[key])
        controls.addTab(optics,"追迹参数")
        geometry=QWidget();form=QFormLayout(geometry)
        self.flip_x=QCheckBox("翻转 X");self.flip_y=QCheckBox("翻转 Y");self.flip_y.setChecked(True)
        row=QHBoxLayout();row.addWidget(self.flip_x);row.addWidget(self.flip_y);form.addRow(row)
        for key,label,lo,hi in [("angle","逆时针旋转 / °",-36000,36000),("diameter","限制主镜直径 / mm",0,100000),
                                ("center_x","主镜中心 X / mm",-100000,100000),("center_y","主镜中心 Y / mm",-100000,100000)]:
            self.trace_params[key]=number(0,lo,hi,7);form.addRow(label,self.trace_params[key])
        controls.addTab(geometry,"方向与口径")
        self.trace_status=QLabel("等待测量数据");self.trace_status.setWordWrap(True);side.addWidget(self.trace_status)
        self.probe=QLabel("点选原图或校正图以核对源像素与主镜 XY");self.probe.setWordWrap(True);side.addWidget(self.probe);side.addStretch()
        plots=QWidget();g=QGridLayout(plots)
        self.trace_original=MapView();self.trace_corrected=MapView();self.radial=Plot();self.displacement=Plot()
        for i,(label,widget) in enumerate(zip(("原始干涉图 · 相机像素","校正图 · 主镜尺寸", "四方向径向偏移","相对近轴的二维偏移"),
                                              (self.trace_original,self.trace_corrected,self.radial,self.displacement))):
            g.addWidget(card(label,widget),i//2,i%2)
        self.trace_original.selected.connect(self.pick_camera);self.trace_corrected.selected.connect(self.pick_mirror)
        self.split_tab("坐标畸变校正",side_widget,plots)

    def get_trace_settings(self):
        fields={name:widget.value() for name,widget in self.trace_params.items()}
        fields["grid_tolerance"]/=1000
        return Settings(**fields,flip_x=self.flip_x.isChecked(),flip_y=self.flip_y.isChecked())

    def macro_location(self):
        suggested=Path(self.preferences.value("macroPath",str(ROOT/"normalized_ret"/"OffnerPixelTrace.ZPL")))
        if not suggested.is_file():suggested=ROOT/"normalized_ret"/"OffnerPixelTrace.ZPL"
        box=QMessageBox(self);box.setWindowTitle("ZPL 宏位置");box.setText(str(suggested))
        folder=box.addButton("打开目录",QMessageBox.ButtonRole.ActionRole)
        replace=box.addButton("更换位置",QMessageBox.ButtonRole.ActionRole)
        box.addButton("关闭",QMessageBox.ButtonRole.RejectRole);box.exec()
        if box.clickedButton()==folder:QDesktopServices.openUrl(QUrl.fromLocalFile(str(suggested.parent)))
        elif box.clickedButton()==replace:
            path,_=QFileDialog.getOpenFileName(self,"选择 OffnerPixelTrace.ZPL",str(suggested.parent),"ZPL (*.zpl)")
            if path:
                raw=Path(path).read_bytes();text=raw.decode("utf-16" if raw.startswith((b"\xff\xfe",b"\xfe\xff")) else "utf-8",errors="replace")
                if "OffnerForwardGrid-4" not in text or "OffnerPixelTrace-normalized-RET-3" not in text:
                    QMessageBox.warning(self,"宏版本","请选择同时支持逐像素与正向网格的新版宏。")
                else:self.preferences.setValue("macroPath",path)

    def prepare_trace(self):
        if self.data is None:
            self.main.setCurrentIndex(0);return
        folder=QFileDialog.getExistingDirectory(self,"追迹任务父目录")
        if folder:
            data=self.data;settings=self.get_trace_settings();mode=self.trace_mode.currentData();dest=new_path(folder,"pixel_trace_")
            self.submit("正在生成请求…",lambda:prepare(data,settings,mode,dest),self.trace_prepared)

    def trace_prepared(self,item):
        path,count=item;self.task=path.parent
        self.trace_status.setText(f"已生成 {count:,} 条请求\n{path}\n在 Zemax 运行 OffnerPixelTrace.ZPL 并选择此 TXT。")
        self.statusBar().showMessage(str(path))

    def load_trace(self):
        if self.data is None:
            self.main.setCurrentIndex(0);return
        mode=self.trace_mode.currentData()
        dirname=str(self.task or self.data.path.parent)
        pattern="正向网格 (forward_grid_requests.txt.results.csv);;所有结果 (*.results.csv)" if mode=="grid" else "逐像素结果 (*.results.csv)"
        path,_=QFileDialog.getOpenFileName(self,"导入 Zemax 结果",dirname,pattern)
        if not path:return
        self.import_trace(Path(path))

    def import_trace(self,path):
        data=self.data;settings=self.get_trace_settings();mode=self.trace_mode.currentData();aligned=self.orientation.currentData()
        def run():
            result=import_result(data,path,mode,settings.grid_tolerance,settings)
            return result,corrected_image(result,aligned)
        self.submit("正在验收光线并计算主镜坐标…",run,self.trace_ready)

    def trace_ready(self,output):
        self.correction,view=output
        self.task=Path(self.correction.report['result_file']).parent
        self.display_correction(view)
        info=self.correction.report
        name={"grid":"正向网格","preview":"200 点预览","full":"逐像素"}[info['mode']]
        check=f"\n通过网格 {info['passed_cells']:,}/{info['total_cells']:,} · 最大抽查差 {info['max_check_um']:.3g} μm" if info['mode']=="grid" else ""
        self.trace_status.setText(f"{name} · Zemax 请求 {info['requests']:,}\n校正 {info['mapped']:,}/{info['input_pixels']:,} · {info['coverage']:.2%}{check}")
        self.update_trace_plots()
        self.statusBar().showMessage("坐标校正完成")

    def change_view(self,*_):
        if self.correction is None:return
        aligned=self.orientation.currentData();current=self.correction
        self.submit("正在缓存校正图…",lambda:corrected_image(current,aligned),self.display_correction)

    def display_correction(self,view):
        image,self.corrected_extent,self.pick_tree,self.view_matrix=view
        self.corrected_display=image
        self.pixels=np.column_stack(np.where(self.correction.mask))
        x,y,step=self.corrected_extent
        self.trace_corrected.set_data(image,self.trace_original.range,axes=(x,y,step,-step,'X / mm','Y / mm'))

    def update_trace_plots(self):
        result=self.correction;base=result.baseline
        if base is None:
            for widget in (self.radial,self.displacement):
                widget.plot(lambda fig:fig.text(.5,.5,"Near-axis reference unavailable",ha="center"))
            return
        rc,mc,L=base;ref=result.references;rays=result.rays
        def radial(fig):
            ax=fig.add_subplot(111)
            for j,label in enumerate(("+Px","+Py","-Px","-Py")):
                r=ref[9+j*101:9+(j+1)*101];v=(r['valid']==1)
                U=np.column_stack((r['ret_x_mm'],r['ret_y_mm']));M=np.column_stack((r['mirror_x_mm'],r['mirror_y_mm']))
                ideal=np.linalg.norm((U-rc)@L,axis=1);actual=np.linalg.norm(M-mc,axis=1)
                ax.plot(ideal[v],(actual-ideal)[v],label=label)
            ax.set(xlabel="Paraxial radius (mm)",ylabel="Radial shift (mm)");ax.legend();ax.grid(alpha=.2)
        def arrows(fig):
            ax=fig.add_subplot(111);r=rays[rays['valid']==1]
            U=np.column_stack((r['ret_x_mm'],r['ret_y_mm']));actual=np.column_stack((r['mirror_x_mm'],r['mirror_y_mm']))
            ideal=(U-rc)@L+mc;delta=actual-ideal
            span=np.ptp(ideal,axis=0);bins=np.clip(np.floor((ideal-ideal.min(axis=0))/np.maximum(span,1e-12)*27),0,26).astype(int)
            _,index=np.unique(bins[:,0]+27*bins[:,1],return_index=True)
            ax.quiver(*ideal[index].T,*delta[index].T,angles='xy',scale_units='xy',scale=1)
            ax.set(aspect="equal",xlabel="Mirror X (mm)",ylabel="Mirror Y (mm)");ax.grid(alpha=.2)
        self.radial.plot(radial);self.displacement.plot(arrows)

    def pick_camera(self,x,y):
        if self.correction is None:return
        r,c=int(np.floor(y)),int(np.floor(x))
        if r<0 or c<0 or r>=self.correction.mask.shape[0] or c>=self.correction.mask.shape[1] or not self.correction.mask[r,c]:
            self.probe.setText("该像素没有有效主镜坐标");return
        self.show_pair(r,c)

    def pick_mirror(self,x,y):
        if self.corrected_display is None:return
        left,top,spacing=self.corrected_extent
        distance,idx=self.pick_tree.query([left+(x-.5)*spacing,top-(y-.5)*spacing])
        if distance>spacing*2:self.probe.setText("该位置没有可靠的源像素");return
        self.show_pair(*self.pixels[int(idx)])

    def show_pair(self,r,c):
        result=self.correction;x,y=result.x[r,c],result.y[r,c];u,v=result.ret[r,c]
        ox,oy=result.source.origin
        self.trace_original.mark(c+.5,r+.5)
        left,top,spacing=self.corrected_extent;tx,ty=np.array([x,y])@self.view_matrix
        self.trace_corrected.mark((tx-left)/spacing+.5,(top-ty)/spacing+.5)
        self.probe.setText(f"相机 ({ox+c}, {oy+r}) px · 第 {r+1} 行 {c+1} 列\nRET ({u:.5f}, {v:.5f}) mm\n"
                           f"主镜 ({x:.6f}, {y:.6f}) mm · {result.source.height[r,c]:.4f} nm\n"
                           f"{'直接追迹' if result.direct[r,c] else '通过校验的网格映射'}")

    def save_trace(self):
        if self.correction is None:return
        kind=self.export_kind.currentData()
        if kind=="grid_sag":
            return self.save_grid_sag(corrected=True)
        if kind=="bundle":
            folder=QFileDialog.getExistingDirectory(self,"选择完整包输出父目录")
            path=new_path(folder,"offner_") if folder else None
        else:
            suffix="dat" if kind=="dat" else "xyz"
            name="corrected_points_mm" if kind=="points" else "corrected_surface"
            p,_=QFileDialog.getSaveFileName(self,"导出校正结果",f"{name}.{suffix}",f"{suffix.upper()} (*.{suffix})")
            path=Path(p) if p else None
        if path:
            result=self.correction;step=self.trace_step.value();continuous=self.sampling.currentData()
            self.submit("正在写出并回读验证…",lambda:export_result(result,path,kind,step,continuous),lambda _:self.statusBar().showMessage(str(path)))


STYLE="""
QMainWindow, QScrollArea, QWidget { background: #f6f8fb; color: #192b42; font-size: 13px; }
QGroupBox { background: white; border: 1px solid #d2dce9; border-radius: 7px; margin-top: 12px; padding-top: 12px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 4px; color: #24456b; }
QTabBar::tab { padding: 9px 13px; color: #415773; }
QTabBar::tab:selected { color: #115e72; background: #e0f0f3; border-bottom: 2px solid #16839a; }
QPushButton, QComboBox, QSpinBox, QDoubleSpinBox { background: white; border: 1px solid #bdccdb; border-radius: 5px; padding: 5px 8px; min-height: 20px; }
QPushButton:hover { background: #e7f1f9; }
QPushButton[primary="true"] { color: white; background: #146c80; border-color: #146c80; font-weight: 600; }
QPushButton[primary="true"]:hover { background: #1d8295; }
QTableWidget { background: white; gridline-color: #d9e2ee; }
QStatusBar { background: #e7eef6; }
"""


def main():
    app=QApplication(sys.argv);app.setApplicationName("Offner Desktop");app.setStyle("Fusion");app.setStyleSheet(STYLE)
    window=MainWindow()
    if "--self-test" in sys.argv:
        from standalone_check import self_test
        return self_test(app,window,sys.argv[sys.argv.index("--self-test")+1:])
    if "--surface-test" in sys.argv:
        from standalone_check import surface_test
        return surface_test(app,window,sys.argv[sys.argv.index("--surface-test")+1:])
    window.show()
    if len(sys.argv)>1 and Path(sys.argv[1]).suffix.lower() in (".dat",".xyz"):
        window.load(Path(sys.argv[1]))
    return app.exec()


if __name__=="__main__":
    sys.exit(main())

"""Offner Desktop standalone Windows application."""
import os
os.environ.setdefault("OPENBLAS_NUM_THREADS","4")
os.environ.setdefault("QT_API","pyside6")

from datetime import datetime
from pathlib import Path
import sys

import numpy as np
from PySide6.QtCore import QObject, QRunnable, QSettings, Qt, QThreadPool, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QImage, QPainter
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (QApplication,QCheckBox,QComboBox,QDialog,QDialogButtonBox,QDoubleSpinBox,QFileDialog,QFormLayout,
    QFrame,QGridLayout,QHBoxLayout,QHeaderView,QLabel,QMainWindow,QMessageBox,QPushButton,
    QScrollArea,QSizePolicy,QSpinBox,QSplitter,QStatusBar,QTabWidget,QTableWidget,QTableWidgetItem,QVBoxLayout,QWidget)

from analysis import Options, aperture, export_analysis, metrics, reconstruct
from formats import read_measurement
from grid_sag import export_corrected_sag, export_measurement_sag, preview_corrected_coverage
from tracing import Settings, export_result, import_result, prepare
from surface_view import SurfaceView
from theme import COLORS, apply_google_theme, build_stylesheet
from views import MapView, Plot, corrected_image


VERSION="2.0.5"
ROOT=Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parent.parent))
ICON=ROOT/"desktop"/"assets"/"offner.ico"


def app_icon():
    """Application icon; call after QApplication exists."""
    return QIcon(str(ICON)) if ICON.is_file() else QIcon()


def set_windows_app_id():
    if sys.platform=="win32":
        try:  # own taskbar group so Windows shows our icon instead of python.exe's
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Offner.Desktop")
        except Exception:
            pass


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
    box.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
    box.setCursor(Qt.CursorShape.PointingHandCursor)
    for item in items:
        if isinstance(item,tuple):
            box.addItem(*item)
        else:
            box.addItem(item,item)
    return box


def number(value,lo,hi,decimals=None,step=None):
    box=QSpinBox() if decimals is None else QDoubleSpinBox()
    box.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
    if decimals is not None:
        box.setDecimals(decimals)
    box.setRange(lo,hi);box.setValue(value)
    if step is not None:
        box.setSingleStep(step)
    box.setKeyboardTracking(False)
    return box


def button(text,callback,primary=False,variant=None,compact=False):
    b=QPushButton(text);b.clicked.connect(callback)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if primary:
        b.setProperty("primary",True)
    elif variant:
        b.setProperty("variant",variant)
    if compact:
        b.setProperty("compact",True)
    return b


def card(text,child):
    box=QFrame();box.setObjectName("card")
    layout=QVBoxLayout(box);layout.setContentsMargins(12,10,12,10);layout.setSpacing(6)
    title=QLabel(text);title.setObjectName("cardTitle")
    layout.addWidget(title);layout.addWidget(child,1)
    return box


def info_card(object_name,*widgets,spacing=4):
    box=QFrame();box.setObjectName(object_name)
    layout=QVBoxLayout(box);layout.setContentsMargins(12,10,12,10);layout.setSpacing(spacing)
    for w in widgets:
        layout.addWidget(w)
    return box


def styled_form(parent):
    form=QFormLayout(parent)
    form.setContentsMargins(10,10,10,10)
    form.setHorizontalSpacing(12)
    form.setVerticalSpacing(8)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
    form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
    form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
    return form


def scroll(widget):
    area=QScrollArea();area.setWidgetResizable(True);area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    area.setObjectName("sidebarScroll");area.setWidget(widget)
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
        self.main=QTabWidget();self.main.setObjectName("mainTabs");self.main.setDocumentMode(True)
        self.setCentralWidget(self.main)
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
        left.setObjectName("sidebarContainer")
        workspace=QWidget();workspace.setObjectName("workspaceContainer")
        wl=QVBoxLayout(workspace);wl.setContentsMargins(14,10,14,14);wl.setSpacing(0);wl.addWidget(right,1)
        split=QSplitter();split.setHandleWidth(4)
        pane=scroll(left);pane.setMinimumWidth(335);pane.setMaximumWidth(450)
        split.addWidget(pane);split.addWidget(workspace);split.setSizes([368,1042]);split.setStretchFactor(1,1)
        self.main.addTab(split,name)

    def wavefront_page(self):
        sidebar=QWidget();side=QVBoxLayout(sidebar);side.setContentsMargins(14,14,14,14);side.setSpacing(10)
        row=QHBoxLayout();row.setSpacing(8)
        row.addWidget(button("打开 DAT / XYZ",self.open_file,primary=True),3)
        row.addWidget(button("重新读取",self.reload),2)
        side.addLayout(row)
        self.filename=QLabel("尚未打开文件");self.filename.setProperty("role","filename");self.filename.setWordWrap(True)
        self.info=QLabel("支持 MetroPro DAT 与标准 ZYGO XYZ");self.info.setProperty("role","muted");self.info.setWordWrap(True)
        side.addWidget(info_card("infoCard",self.filename,self.info,spacing=4))
        options=QTabWidget();options.setObjectName("sidebarTabs");options.setDocumentMode(True);side.addWidget(options)
        general=QWidget();general.setObjectName("formPage");form=styled_form(general)
        self.endian=combo(("自动","auto"),("大端","big"),("小端","little"));form.addRow("强度字节序",self.endian)
        self.quantity=combo(("文件高度 / 面形",False),("转换波前 OPD",True));form.addRow("评价量",self.quantity)
        self.factor=number(2,.00001,1000,5,.1);form.addRow("高度 → OPD 倍率",self.factor)
        self.wavelength=number(632.8,.01,100000,8,.1);form.addRow("波长 / nm",self.wavelength)
        self.pitch=number(0,0,1000,9,.01);form.addRow("物方采样 / mm·px⁻¹",self.pitch)
        self.unwrap=combo(("按文件头","auto"),("关闭","off"),("强制开启","on"));form.addRow("解包裹",self.unwrap)
        self.order=number(6,0,10);form.addRow("Zernike 径向阶数",self.order)
        self.remove={}
        for text,key,default in [("去活塞","piston",True),("去倾斜","tilt",True),("去离焦（Power）","defocus",False)]:
            check=QCheckBox(text);check.setChecked(default);check.setCursor(Qt.CursorShape.PointingHandCursor)
            form.addRow(check);self.remove[key]=check
        options.addTab(general,"分析")
        aperture_box=QWidget();aperture_box.setObjectName("formPage");form=styled_form(aperture_box)
        self.pupil_x=number(0,-200000,200000,3);self.pupil_y=number(0,-200000,200000,3)
        self.pupil_size=number(0,0,100000,5,.5)
        form.addRow("评价圆心 X / 原相机 px",self.pupil_x);form.addRow("评价圆心 Y / 原相机 px",self.pupil_y)
        form.addRow("评价直径 / mm（0 自动）",self.pupil_size)
        self.normalization=combo(("当前选区自动",False),("固定原始口径",True));form.addRow("归一化圆",self.normalization)
        self.roi_shape=combo(("平移 / 点选",None),("圆形","circle"),("矩形","rectangle"),("椭圆","ellipse"),("多边形","polygon"),("自由手绘","free"))
        self.roi_operation=combo(("替换当前掩膜","replace"),("加选区域","add"),("只保留交集","intersect"),("剔除区域","subtract"))
        form.addRow("在原始图绘制",self.roi_shape);form.addRow("掩膜操作",self.roi_operation)
        form.addRow(button("清除手绘掩膜",self.clear_roi,variant="subtle"));options.addTab(aperture_box,"口径 / 掩膜")
        row=QHBoxLayout();row.setSpacing(8)
        row.addWidget(button("计算 / 更新",self.run_analysis,primary=True),3)
        row.addWidget(button("导出分析",self.save_analysis,variant="tonal"),2)
        side.addLayout(row)
        side.addWidget(button("导出 Zemax Grid Sag…",lambda:self.save_grid_sag(corrected=False)))
        stats_title=QLabel("面形指标");stats_title.setProperty("role","section")
        self.stats=QLabel("等待测量数据");self.stats.setProperty("role","mono");self.stats.setWordWrap(True)
        side.addWidget(info_card("metricsCard",stats_title,self.stats,spacing=5));side.addStretch()
        tabs=QTabWidget();tabs.setObjectName("contentTabs");tabs.setDocumentMode(True)
        map_page=QWidget();g=QGridLayout(map_page);g.setContentsMargins(0,2,0,0);g.setSpacing(12)
        self.raw=MapView();self.processed=MapView();self.fitted=MapView();self.residual=MapView()
        for i,(title,view) in enumerate(zip(("原始干涉图","当前面形","拟合面形","拟合残差"),(self.raw,self.processed,self.fitted,self.residual))):
            g.addWidget(card(title,view),i//2,i%2)
        tabs.addTab(map_page,"干涉图")
        self.surface=SurfaceView();tabs.addTab(self.surface,"三维")
        profile=QWidget();pl=QVBoxLayout(profile);pl.setContentsMargins(0,2,0,0);pl.setSpacing(10)
        profile_bar=QFrame();profile_bar.setObjectName("toolbarCard")
        pbl=QVBoxLayout(profile_bar);pbl.setContentsMargins(14,10,14,10);pbl.setSpacing(8)
        self.profile_label=QLabel("点击干涉图中的位置，显示水平与垂直截线");self.profile_label.setProperty("role","muted")
        pbl.addWidget(self.profile_label)
        row=QHBoxLayout();row.setSpacing(8)
        self.profile_row=number(1,1,100000);self.profile_row.setFixedWidth(92)
        self.profile_col=number(1,1,100000);self.profile_col.setFixedWidth(92)
        row.addWidget(QLabel("相位窗口行"));row.addWidget(self.profile_row);row.addWidget(QLabel("列"));row.addWidget(self.profile_col)
        self.profile_mode=combo(("原始干涉图","raw"),("当前面形","shown"));self.profile_mode.setFixedWidth(140)
        row.addWidget(self.profile_mode);row.addStretch()
        pbl.addLayout(row);pl.addWidget(profile_bar)
        split=QSplitter();split.setHandleWidth(8);self.profile_map=MapView();self.profile=Plot()
        split.addWidget(card("截线定位图",self.profile_map));split.addWidget(card("水平与垂直截线",self.profile))
        split.setSizes([460,540]);split.setStretchFactor(0,1);split.setStretchFactor(1,1)
        pl.addWidget(split,1);tabs.addTab(profile,"面形截线")
        self.profile_data=None;self.profile_map.selected.connect(self.raw_pick)
        self.profile_mode.currentIndexChanged.connect(self.update_profile)
        for spin in (self.profile_row,self.profile_col):spin.valueChanged.connect(self.update_profile)
        geom=QWidget();gl=QVBoxLayout(geom);gl.setContentsMargins(0,2,0,0);gl.setSpacing(10)
        geom_bar=QFrame();geom_bar.setObjectName("toolbarCard")
        gbl=QGridLayout(geom_bar);gbl.setContentsMargins(14,10,14,10);gbl.setSpacing(10);self.noll={}
        for j,title in [(4,"离焦"),(5,"像散1"),(6,"像散2"),(7,"彗差1"),(8,"彗差2"),(11,"球差")]:
            ck=QCheckBox(f"Z{j} {title}");ck.setCursor(Qt.CursorShape.PointingHandCursor);self.noll[j]=ck
            index=len(self.noll)-1;gbl.addWidget(ck,index//3,index%3)
        self.shown=combo("处理后","剔除后","剔除差值","原始");self.shown.setFixedWidth(124)
        self.shown.currentIndexChanged.connect(self.update_analysis_views)
        gbl.addWidget(self.shown,0,3)
        gbl.addWidget(button("按勾选项重算",self.run_analysis,primary=True,compact=True),1,3)
        gl.addWidget(geom_bar)
        self.geometry=MapView();gl.addWidget(card("像差剔除面形预览",self.geometry),1);tabs.addTab(geom,"几何像差剔除")
        self.coeff=QTableWidget(0,9);self.coeff.setHorizontalHeaderLabels(["序号","Noll","n","m","原系数 nm","低阶去除","处理后","几何去除","最终系数"])
        self.coeff.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.coeff.verticalHeader().setVisible(False);self.coeff.verticalHeader().setDefaultSectionSize(30)
        self.coeff.setAlternatingRowColors(True);self.coeff.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.coeff.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        tabs.addTab(self.coeff,"Zernike 系数")
        intensity=QWidget();il=QVBoxLayout(intensity);il.setContentsMargins(0,2,0,0);il.setSpacing(10)
        int_bar=QFrame();int_bar.setObjectName("toolbarCard")
        ibl=QHBoxLayout(int_bar);ibl.setContentsMargins(14,10,14,10);ibl.setSpacing(10)
        ibl.addWidget(QLabel("强度帧序号"));self.intensity_frame=number(1,1,1);self.intensity_frame.setFixedWidth(100)
        self.intensity_frame.valueChanged.connect(self.show_intensity)
        ibl.addWidget(self.intensity_frame);ibl.addStretch();il.addWidget(int_bar)
        self.intensity=MapView();il.addWidget(card("原始强度图",self.intensity),1);tabs.addTab(intensity,"强度图")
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
            h.plot(x,z[r,:],color=COLORS["primary"],linewidth=1.7)
            h.set(title="水平截线",xlabel=f"X ({'mm' if pitch else 'px'})",ylabel="Z (nm)")
            v.plot(y,z[:,c],color="#1E8E3E",linewidth=1.7)
            v.set(title="垂直截线",xlabel=f"Y ({'mm' if pitch else 'px'})",ylabel="Z (nm)")
        self.profile.plot(plot)

    def save_analysis(self):
        if self.result is None:return
        folder=QFileDialog.getExistingDirectory(self,"选择输出父目录")
        if folder:
            dest=new_path(folder,"wavefront_");data,result=self.data,self.result
            self.submit("正在导出面形分析…",lambda:export_analysis(dest,data,result),lambda _:self.statusBar().showMessage(str(dest)))

    def save_grid_sag(self, *, corrected=False):
        if self.data is None or self.busy:
            return
        data, result, analysis_result = self.data, self.correction, self.result
        if corrected and (result is None or result.report['mode']=='preview'):
            QMessageBox.information(self,'Zemax Grid Sag','请先导入全像素或正向映射网格的校正结果。')
            return
        dialog=QDialog(self);dialog.setWindowTitle('导出 Zemax Grid Sag');dialog.setMinimumWidth(510)
        root=QVBoxLayout(dialog);root.setContentsMargins(20,18,20,18);root.setSpacing(12)

        header=data.meta or {}
        wrapped_tag='是（包裹相位）' if data.wrapped else '否'
        ny_raw,nx_raw=data.height.shape
        summary_lines=[
            f"{data.path.name} · {header.get('format','测量文件')} · {nx_raw} × {ny_raw}",
            f"文件头：比例因子 {data.scale:g} · 倾斜因子 {data.obliquity:g} · λ {data.wavelength:.6g} nm · 包裹：{wrapped_tag}",
        ]
        coverage_warning=None
        if corrected:
            cov=preview_corrected_coverage(result)
            summary_lines.append(
                f"点云初筛范围：X [{cov['x_range_mm'][0]:.2f}, {cov['x_range_mm'][1]:.2f}] · "
                f"Y [{cov['y_range_mm'][0]:.2f}, {cov['y_range_mm'][1]:.2f}] mm · "
                f"8 扇区最小外缘 {cov['min_sector_outer_radius_mm']:.2f} mm · 名义半口径 {cov['nominal_radius_mm']:.2f} mm"
            )
            if cov['shortfall_mm']>1e-6:
                coverage_warning=(
                    f"点云初筛提醒：原始主镜点云范围（矩形或 8 方位扇区外缘）小于名义半口径 {cov['nominal_radius_mm']:.2f} mm"
                    f"（最大缺口 {cov['shortfall_mm']:.2f} mm）；导出落格后将按最终网格再次核验口径圆内有效率。"
                )
        info_title=QLabel('文件头与坐标基准（校正后主镜局部 XY）' if corrected else '文件头与导出基准（数组几何中心对齐）')
        info_title.setProperty('role','section')
        info_body=QLabel('\n'.join(summary_lines));info_body.setProperty('role','muted');info_body.setWordWrap(True)
        root.addWidget(info_card('infoCard',info_title,info_body,spacing=4))

        warn_label=QLabel();warn_label.setProperty('role','warning');warn_label.setWordWrap(True)
        warn_label.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Minimum)
        warn_box=info_card('warningCard',warn_label,spacing=2)
        warn_box.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Minimum)
        root.addWidget(warn_box)

        form_widget=QWidget();form=styled_form(form_widget);form.setContentsMargins(0,2,0,2);form.setVerticalSpacing(9)
        source_kind=None
        if not corrected:
            source_kind=combo(('原始文件高度（不含去低阶 / ROI / 解包裹）','raw'))
            if analysis_result is not None:
                shown_name=self.shown.currentText()
                source_kind.addItem(f'当前分析面形（{shown_name}，含掩膜 / 去低阶 / 解包裹）','processed')
            form.addRow('数据来源',source_kind)
            if analysis_result is None:
                tip=QLabel('如需导出解包裹、去低阶或手绘掩膜后的面形，请先点击「计算 / 更新」。')
                tip.setProperty('role','muted');tip.setWordWrap(True);form.addRow(tip)

        init_step=self.trace_step.value() if corrected else self.pitch.value()
        step_x=number(init_step,0,10000,9,.1)
        step_y=number(init_step,0,10000,9,.1)
        equal_step=QCheckBox('X / Y 等步长');equal_step.setChecked(True);equal_step.setCursor(Qt.CursorShape.PointingHandCursor)
        step_y.setEnabled(False)
        form.addRow('物方采样 X / mm',step_x)
        y_row=QHBoxLayout();y_row.setSpacing(8);y_row.addWidget(step_y,1);y_row.addWidget(equal_step)
        form.addRow('物方采样 Y / mm',y_row)

        gain=number(1,-1000,1000,8,.1)
        form.addRow('高度 → 矢高系数',gain)
        hint=QLabel('已是表面矢高用 1；近法向反射 OPD 转面形可用 0.5；快镜或斜入射需核对法向与轴向投影 δn ≈ n_z·δz；Zemax 局部 +Z 反向时取负值。导出将同步写出 .grid_sag.json 验收记录（核对 SSAG 时请比较「SSAG(有网格) − SSAG(名义基底)」）。')
        hint.setProperty('role','muted');hint.setWordWrap(True);form.addRow(hint)

        aggregate_box=None
        align_pupil=None
        manual_center=[0.0,0.0]
        updating_auto=[False]
        proc_init_step=(float(analysis_result['pitch']) if (analysis_result is not None and float(analysis_result['pitch'])>0)
                        else self.pitch.value())
        source_steps={'raw':[self.pitch.value(),self.pitch.value()],'processed':[proc_init_step,proc_init_step]}
        active_src=['raw']
        if corrected:
            aggregate_box=combo(
                ('反距离加权平均（推荐，保留多点碰撞信息）','weighted'),
                ('最近源点原值（与标准 DAT 导出一致）','nearest'),
            )
            form.addRow('落格碰撞策略',aggregate_box)
            sampling_note=QLabel(f"当前补点模式：{self.sampling.currentText()}（沿用侧栏「DAT / XYZ 导出」设置）")
            sampling_note.setProperty('role','muted');sampling_note.setWordWrap(True);form.addRow(sampling_note)
        else:
            cx=number(0,-100000,100000,8);cy=number(0,-100000,100000,8)
            flip_x=QCheckBox('翻转 X');flip_y=QCheckBox('翻转 Y')
            flip_x.setCursor(Qt.CursorShape.PointingHandCursor);flip_y.setCursor(Qt.CursorShape.PointingHandCursor)
            align_pupil=QCheckBox('按分析图坐标原点对齐（与二维图坐标一致）')
            align_pupil.setChecked(True);align_pupil.setCursor(Qt.CursorShape.PointingHandCursor)
            align_pupil.setVisible(analysis_result is not None)
            align_pupil.setEnabled(False)
            form.addRow('',align_pupil)
            form.addRow('网格中心 X / mm',cx);form.addRow('网格中心 Y / mm',cy)
            flip_row=QHBoxLayout();flip_row.setSpacing(14);flip_row.addWidget(flip_x);flip_row.addWidget(flip_y);flip_row.addStretch()
            form.addRow('坐标方向',flip_row)

            def remember_manual_center(*_):
                if not updating_auto[0] and cx.isEnabled():
                    manual_center[0]=cx.value();manual_center[1]=cy.value()
            cx.valueChanged.connect(remember_manual_center)
            cy.valueChanged.connect(remember_manual_center)

        def sync_pupil_center(*_):
            if corrected or align_pupil is None:
                return
            is_proc=(source_kind.currentData()=='processed') and (analysis_result is not None)
            align_pupil.setEnabled(is_proc)
            updating_auto[0]=True
            try:
                if is_proc and align_pupil.isChecked():
                    pcx,pcy,_=analysis_result['pupil']
                    dx_val=step_x.value()
                    dy_val=dx_val if equal_step.isChecked() else step_y.value()
                    xdec=((nx_raw-1)/2.0-pcx)*dx_val*(-1.0 if flip_x.isChecked() else 1.0)
                    ydec=(pcy-(ny_raw-1)/2.0)*dy_val*(-1.0 if flip_y.isChecked() else 1.0)
                    cx.setValue(xdec);cy.setValue(ydec)
                    cx.setEnabled(False);cy.setEnabled(False)
                    info_title.setText('文件头与导出基准（按分析图坐标原点对齐）')
                else:
                    cx.setValue(manual_center[0]);cy.setValue(manual_center[1])
                    cx.setEnabled(True);cy.setEnabled(True)
                    info_title.setText('文件头与导出基准（数组几何中心对齐）')
            finally:
                updating_auto[0]=False

        def sync_steps(*_):
            same=equal_step.isChecked()
            step_y.setEnabled(not same)
            if same:
                step_y.blockSignals(True);step_y.setValue(step_x.value());step_y.blockSignals(False)
            if not corrected:
                source_steps[active_src[0]]=[step_x.value(),step_y.value()]
            sync_pupil_center()

        step_x.valueChanged.connect(sync_steps)
        step_y.valueChanged.connect(sync_steps)
        equal_step.toggled.connect(sync_steps)
        if not corrected:
            flip_x.toggled.connect(sync_pupil_center)
            flip_y.toggled.connect(sync_pupil_center)
            align_pupil.toggled.connect(sync_pupil_center)

        def update_warnings(*_):
            notes=[]
            if coverage_warning:
                notes.append(coverage_warning)
            selected_src='corrected' if corrected else source_kind.currentData()
            if selected_src=='raw':
                if data.wrapped:
                    notes.append('警告：原文件头标记为包裹相位（wrapped），直接导出原始高度可能含 2π 跳变；建议先在分析页解包裹后改选「当前分析面形」。')
                if abs(data.scale-0.5)<1e-6:
                    notes.append('提示：文件头比例因子已为 0.5（读取时已换算），若确认原数据已是表面矢高，系数请保持 1，勿重复乘 0.5。')
            elif selected_src=='processed' and analysis_result is not None:
                if data.wrapped and not analysis_result['unwrap']:
                    notes.append('警告：原文件头标记为包裹相位，但当前分析结果未启用解包裹，导出面形可能含 2π 跳变。')
                if analysis_result['opd']:
                    opd_f=float(analysis_result.get('opd_factor',self.factor.value()))
                    inv_hint=f'（例如近法向反射常需乘 {1.0/opd_f:.6g}）' if opd_f>0 else ''
                    if abs(data.scale-0.5)<1e-6:
                        notes.append(f'提示：原文件头比例因子为 0.5（读入已换算），分析页又乘以 OPD 倍率 {opd_f:g}；导出表面矢高时请核对总倍率{inv_hint}。')
                    else:
                        notes.append(f'提示：当前分析面形已按 OPD 倍率 {opd_f:g} 换算，导出表面矢高时请核对系数{inv_hint}。')
                elif abs(data.scale-0.5)<1e-6:
                    notes.append('提示：文件头比例因子已为 0.5（读取时已换算），若确认已是表面矢高，系数请保持 1，勿重复乘 0.5。')
                res_pitch=float(analysis_result['pitch'])
                if res_pitch<=0:
                    notes.append('注意：上次分析未设置物方采样（纯像素坐标），导出前请手动核对物方采样 X / Y（mm）。')
                elif abs(res_pitch-self.pitch.value())>1e-9:
                    notes.append(f'注意：侧栏物方采样（{self.pitch.value():g} mm）与上次分析计算时（{res_pitch:g} mm）不同，已默认载入分析时的采样步长。')
            elif selected_src=='corrected':
                if data.wrapped:
                    notes.append('警告：原文件头标记为包裹相位（wrapped），坐标校正不会执行解包裹，导出主镜 Grid Sag 可能含 2π 跳变。')
                if abs(data.scale-0.5)<1e-6:
                    notes.append('提示：文件头比例因子已为 0.5（读取时已换算），若确认已是面形高度，系数请保持 1，勿重复乘 0.5。')
            if notes:
                warn_label.setText('\n'.join(notes));warn_box.setVisible(True)
                content_w=warn_box.contentsRect().width()-24 if warn_box.contentsRect().width()>80 else max(dialog.minimumWidth()-68,420)
                warn_label.setMinimumHeight(warn_label.heightForWidth(content_w))
            else:
                warn_box.setVisible(False);warn_label.setMinimumHeight(0)
            if dialog.isVisible():
                warn_box.updateGeometry();root.activate();dialog.adjustSize()

        def on_source_changed(*_):
            if source_kind is None:
                return
            source_steps[active_src[0]]=[step_x.value(),step_y.value()]
            new_src=source_kind.currentData()
            active_src[0]=new_src
            saved_x,saved_y=source_steps[new_src]
            step_x.blockSignals(True);step_y.blockSignals(True)
            step_x.setValue(saved_x)
            step_y.setValue(saved_x if equal_step.isChecked() else saved_y)
            step_x.blockSignals(False);step_y.blockSignals(False)
            sync_pupil_center()
            update_warnings()

        if source_kind is not None:
            source_kind.currentIndexChanged.connect(on_source_changed)
        sync_pupil_center()
        update_warnings()

        root.addWidget(form_widget)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        ok_btn=buttons.button(QDialogButtonBox.StandardButton.Ok)
        cancel_btn=buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if ok_btn:
            ok_btn.setText('导出');ok_btn.setProperty('primary',True);ok_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        if cancel_btn:
            cancel_btn.setText('取消');cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);root.addWidget(buttons)
        if dialog.exec()!=QDialog.DialogCode.Accepted:
            return
        dx, dy, height_gain = step_x.value(), (step_x.value() if equal_step.isChecked() else step_y.value()), gain.value()
        if dx<=0 or dy<=0 or height_gain==0:
            QMessageBox.warning(self,'Zemax Grid Sag','物方采样间距必须为正，高度系数不能为零。');return
        src_mode='corrected' if corrected else source_kind.currentData()
        tag='mirror_' if corrected else ('processed_' if src_mode=='processed' else '')
        name=data.path.with_name(f"{data.path.stem}_{tag}grid_sag.dat")
        file,_=QFileDialog.getSaveFileName(self,'保存 Zemax 网格矢高',str(name),'Zemax Grid Sag (*.dat)')
        if not file:
            return
        path=Path(file)
        if not path.suffix:
            path=path.with_suffix('.dat')
        if corrected:
            continuous=self.sampling.currentData()
            aggregate=aggregate_box.currentData()
            run=lambda:export_corrected_sag(path,result,(dx,dy),continuous,aggregate=aggregate,gain=height_gain)
        else:
            center=(cx.value(),cy.value());fx,fy=flip_x.isChecked(),flip_y.isChecked()
            if src_mode=='processed' and analysis_result is not None:
                shown_label=self.shown.currentText()
                surface=np.array(analysis_result['maps'][self.shown.currentData()],dtype=float,copy=True)
                extra_meta=dict(
                    map=shown_label,
                    opd=bool(analysis_result['opd']),
                    opd_factor=float(analysis_result.get('opd_factor',self.factor.value())),
                    unwrap=bool(analysis_result['unwrap']),
                    wavelength_nm=float(analysis_result['wavelength']),
                    analyzed_pitch_mm=float(analysis_result['pitch']),
                    pupil_px=list(analysis_result['pupil']),
                    origin_alignment='analysis_pupil' if align_pupil.isChecked() else 'manual_or_array_center',
                    actual_remove=list(analysis_result['actual_remove']),
                    has_roi=analysis_result['user_mask'] is not None,
                )
                run=lambda:export_measurement_sag(
                    path,data,(dx,dy),center,height_nm=surface,source_label=f'processed:{shown_label}',
                    extra_meta=extra_meta,gain=height_gain,flip_x=fx,flip_y=fy,
                )
            else:
                run=lambda:export_measurement_sag(path,data,(dx,dy),center,gain=height_gain,flip_x=fx,flip_y=fy)
        def finished(stats):
            msg=f'{path} · {stats[0]} × {stats[1]} · {stats[2]:,} 有效点（含 .grid_sag.json）'
            self.statusBar().showMessage(msg)
            cov_warn=(stats.meta.get('aperture_coverage') or {}).get('warning')
            if cov_warn:
                QMessageBox.information(self,'Zemax Grid Sag 导出完成（口径提醒）',f'{msg}\n\n{cov_warn}')
        self.submit('正在生成 Zemax Grid Sag…',run,finished)

    def trace_page(self):
        side_widget=QWidget();side=QVBoxLayout(side_widget);side.setContentsMargins(14,14,14,14);side.setSpacing(10)
        row=QHBoxLayout();row.setSpacing(8)
        row.addWidget(button("生成追迹请求 TXT",self.prepare_trace,primary=True),3)
        row.addWidget(button("导入 Zemax 结果",self.load_trace,variant="tonal"),2)
        side.addLayout(row)
        row=QHBoxLayout();row.setSpacing(8)
        self.export_kind=combo(("完整包 / 报告","bundle"),("DAT","dat"),("标准 ZYGO XYZ","zygo"),("物理点表 XYZ","points"),("Zemax Grid Sag","grid_sag"))
        row.addWidget(self.export_kind,3);row.addWidget(button("导出结果",self.save_trace),2);side.addLayout(row)
        controls=QTabWidget();controls.setObjectName("sidebarTabs");controls.setDocumentMode(True);side.addWidget(controls);self.trace_params={}
        basic=QWidget();basic.setObjectName("formPage");form=styled_form(basic)
        self.trace_mode=combo(("全部有效像素","full"),("正向映射网格","grid"),("200 点预览","preview"));form.addRow("请求范围",self.trace_mode)
        self.trace_params["divisions"]=number(40,4,256);form.addRow("网格细度",self.trace_params["divisions"])
        self.trace_params["grid_tolerance"]=number(5,.0001,100000,4,.5);form.addRow("网格校验阈值 / μm",self.trace_params["grid_tolerance"])
        self.trace_step=number(1,.001,10000,6,.1);form.addRow("输出间距 / mm",self.trace_step)
        self.sampling=combo(("原值落格",False),("连续网格（局部补点）",True));form.addRow("DAT / XYZ 导出",self.sampling)
        self.orientation=combo(("与相机同向",True),("主镜原坐标",False));form.addRow("校正图方向",self.orientation)
        self.orientation.currentIndexChanged.connect(self.change_view)
        form.addRow(button("ZPL 宏位置…",self.macro_location,variant="subtle"));controls.addTab(basic,"追迹任务")
        optics=QWidget();optics.setObjectName("formPage");form=styled_form(optics)
        for key,label,value,lo,hi,decimals in [
            ("mirror","主镜面号",6,1,10000,None),("ret","RET 面号",11,2,10000,None),("stop","光阑面号",6,1,10000,None),
            ("wave","波长序号",1,1,10000,None),("wavelength","模型波长 / μm",.6328,.000001,10000,10),
            ("config","配置序号",1,1,10000,None),("hx","归一化视场 Hx",0,-1,1,8),("hy","归一化视场 Hy",0,-1,1,8),
            ("tolerance","RET 命中容差 / mm",1e-7,1e-12,1,12),("iterations","最多迭代轮数",20,1,100,None),
            ("near","近轴参考步长",1e-4,1e-9,.009999,9)]:
            self.trace_params[key]=number(value,lo,hi,decimals);form.addRow(label,self.trace_params[key])
        controls.addTab(optics,"追迹参数")
        geometry=QWidget();geometry.setObjectName("formPage");form=styled_form(geometry)
        self.flip_x=QCheckBox("翻转 X");self.flip_y=QCheckBox("翻转 Y");self.flip_y.setChecked(True)
        self.flip_x.setCursor(Qt.CursorShape.PointingHandCursor);self.flip_y.setCursor(Qt.CursorShape.PointingHandCursor)
        row=QHBoxLayout();row.addWidget(self.flip_x);row.addWidget(self.flip_y);row.addStretch();form.addRow(row)
        for key,label,lo,hi in [("angle","逆时针旋转 / °",-36000,36000),("diameter","限制主镜直径 / mm",0,100000),
                                ("center_x","主镜中心 X / mm",-100000,100000),("center_y","主镜中心 Y / mm",-100000,100000)]:
            self.trace_params[key]=number(0,lo,hi,7);form.addRow(label,self.trace_params[key])
        controls.addTab(geometry,"方向与口径")
        trace_title=QLabel("追迹状态");trace_title.setProperty("role","section")
        self.trace_status=QLabel("等待测量数据");self.trace_status.setProperty("role","mono");self.trace_status.setWordWrap(True)
        side.addWidget(info_card("infoCard",trace_title,self.trace_status,spacing=5))
        probe_title=QLabel("坐标点选核对");probe_title.setProperty("role","section")
        self.probe=QLabel("点选原图或校正图以核对源像素与主镜 XY");self.probe.setProperty("role","muted");self.probe.setWordWrap(True)
        side.addWidget(info_card("metricsCard",probe_title,self.probe,spacing=5));side.addStretch()
        plots=QWidget();g=QGridLayout(plots);g.setContentsMargins(0,2,0,0);g.setSpacing(12)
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
            ax.set(xlabel="Paraxial radius (mm)",ylabel="Radial shift (mm)");ax.legend();ax.grid(True)
        def arrows(fig):
            ax=fig.add_subplot(111);r=rays[rays['valid']==1]
            U=np.column_stack((r['ret_x_mm'],r['ret_y_mm']));actual=np.column_stack((r['mirror_x_mm'],r['mirror_y_mm']))
            ideal=(U-rc)@L+mc;delta=actual-ideal
            span=np.ptp(ideal,axis=0);bins=np.clip(np.floor((ideal-ideal.min(axis=0))/np.maximum(span,1e-12)*27),0,26).astype(int)
            _,index=np.unique(bins[:,0]+27*bins[:,1],return_index=True)
            ax.quiver(*ideal[index].T,*delta[index].T,angles='xy',scale_units='xy',scale=1,color=COLORS["primary"])
            ax.set(aspect="equal",xlabel="Mirror X (mm)",ylabel="Mirror Y (mm)");ax.grid(True)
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


STYLE=build_stylesheet("Noto Sans SC","Cascadia Mono")


def main():
    set_windows_app_id()
    app=QApplication(sys.argv);app.setApplicationName("Offner Desktop");app.setWindowIcon(app_icon());apply_google_theme(app)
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

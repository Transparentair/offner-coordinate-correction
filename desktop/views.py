"""Cached image viewing, with camera-mask editing and plot widgets."""
import numpy as np
from matplotlib import colormaps
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QGraphicsScene, QGraphicsView
from scipy.spatial import cKDTree


def corrected_image(result, camera_aligned):
    points=result.points()
    R=result.camera_transform() if camera_aligned else np.eye(2)
    xy=points[:,:2]@R
    lo=xy.min(axis=0); hi=xy.max(axis=0)
    spacing=max(((hi-lo)/max(result.source.height.shape)).max(),.001)
    w,h=np.ceil((hi-lo)/spacing).astype(int)+1
    rows,cols=np.indices((h,w))
    query=np.column_stack((lo[0]+cols.ravel()*spacing,hi[1]-rows.ravel()*spacing))
    tree=cKDTree(xy)
    distance,index=tree.query(query,workers=2)
    usable=distance<=spacing*.83
    image=np.full(len(query),np.nan);image[usable]=points[index[usable],2]
    return image.reshape(h,w),(lo[0],hi[1],spacing),tree,R


class MapView(QGraphicsView):
    selected=Signal(float,float)
    roi_edited=Signal(object)

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setTransformationAnchor(self.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(self.ViewportAnchor.AnchorViewCenter)
        self.setMinimumSize(180,175)
        self.setBackgroundBrush(QColor("#e9edf3"))
        self.setToolTip("拖动平移 · 滚轮缩放 · 双击适应窗口")
        self.drag=None
        self.roi_mode=None
        self.stroke=None
        self.pixmap_item=None
        self.outline=None
        self.shape=None

    def set_data(self, z, limits=None, reset=True, grayscale=False):
        if z is None:
            self.scene().clear();self.pixmap_item=None;self.shape=None;self.outline=None
            return
        h,w=z.shape
        mask=np.isfinite(z)
        if limits is None:
            limits=np.percentile(z[mask],[1,99]) if mask.any() else [0,1]
        lo,hi=map(float,limits)
        self.range=(lo,hi)
        if hi<=lo:
            hi=lo+1
        levels=np.where(mask,np.clip((z-lo)/(hi-lo),0,1),0)
        color=np.ascontiguousarray(colormaps['gray' if grayscale else 'turbo'](levels,bytes=True))
        color[~mask]=[232,236,241,255]
        image=QImage(color.data,w,h,4*w,QImage.Format.Format_RGBA8888).copy()
        pixmap=QPixmap.fromImage(image)
        if self.pixmap_item is None:
            self.pixmap_item=self.scene().addPixmap(pixmap)
        else:
            self.pixmap_item.setPixmap(pixmap)
        size_changed=self.shape!=z.shape
        self.shape=z.shape
        self.setSceneRect(QRectF(0,0,w,h))
        if reset or size_changed:
            self.fit()

    def mark(self,x,y):
        if self.outline is not None:
            self.scene().removeItem(self.outline);self.outline=None
        if self.shape is None:
            return
        pen=QPen(QColor("#fff3a3"));pen.setWidth(2);pen.setCosmetic(True)
        self.outline=self.scene().addEllipse(x-5,y-5,10,10,pen)

    def fit(self):
        if self.shape is not None:
            self.fitInView(self.sceneRect(),Qt.AspectRatioMode.KeepAspectRatio)

    def wheelEvent(self,event):
        if self.shape is None:
            return
        scale=1.18 if event.angleDelta().y()>0 else 1/1.18
        if .03<abs(self.transform().m11()*scale)<100:
            self.scale(scale,scale)
        event.accept()

    def mousePressEvent(self,event):
        if self.shape is None:
            return super().mousePressEvent(event)
        p=event.position().toPoint()
        if self.roi_mode and event.button()==Qt.MouseButton.LeftButton:
            if self.roi_mode=="polygon" and self.stroke is not None:
                self.stroke.append(self.mapToScene(p));self.preview.setPath(self.roi_path())
            else:
                if self.stroke is not None:self.cancel_roi()
                self.stroke=[self.mapToScene(p)]
                self.preview=self.scene().addPath(QPainterPath(),QPen(QColor("#ffffff"),1))
        else:
            self.drag=(p,p)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        event.accept()

    def mouseMoveEvent(self,event):
        p=event.position().toPoint()
        if self.stroke is not None:
            if self.roi_mode!="polygon":
                self.stroke.append(self.mapToScene(p));self.preview.setPath(self.roi_path())
        elif self.drag is not None:
            start,last=self.drag; d=p-last
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value()-d.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value()-d.y())
            self.drag=(start,p)
        else:
            return super().mouseMoveEvent(event)
        event.accept()

    def mouseReleaseEvent(self,event):
        p=event.position().toPoint()
        if self.stroke is not None:
            if self.roi_mode!="polygon":
                self.stroke.append(self.mapToScene(p));self.finish_roi()
        elif self.drag is not None:
            if (self.drag[0]-p).manhattanLength()<=3:
                xy=self.mapToScene(p)
                self.selected.emit(xy.x(),xy.y())
            self.drag=None
            self.unsetCursor()
        event.accept()

    def mouseDoubleClickEvent(self,event):
        if self.roi_mode=="polygon" and self.stroke is not None:
            self.finish_roi()
        else:self.fit()
        event.accept()

    def keyPressEvent(self,event):
        if self.stroke is not None and event.key()==Qt.Key.Key_Escape:
            self.cancel_roi();event.accept()
        elif self.roi_mode=="polygon" and self.stroke is not None and event.key() in (Qt.Key.Key_Enter,Qt.Key.Key_Return):
            self.finish_roi();event.accept()
        else:super().keyPressEvent(event)

    def cancel_roi(self):
        if self.stroke is not None:
            self.scene().removeItem(self.preview);self.stroke=None

    def finish_roi(self):
        if self.roi_mode=="polygon" and len(self.stroke)<3:return
        area=self.roi_path();self.cancel_roi();self.roi_edited.emit(area)

    def roi_path(self):
        path=QPainterPath()
        box=QRectF(self.stroke[0],self.stroke[-1]).normalized()
        if self.roi_mode=="circle":
            center=self.stroke[0];edge=self.stroke[-1]
            r=np.hypot(edge.x()-center.x(),edge.y()-center.y())
            path.addEllipse(center,r,r)
        elif self.roi_mode=="rectangle":
            path.addRect(box)
        elif self.roi_mode=="ellipse":
            path.addEllipse(box)
        else:
            path.addPolygon(QPolygonF(self.stroke));path.closeSubpath()
        return path


class Plot(FigureCanvasQTAgg):
    def __init__(self):
        figure=Figure(figsize=(4,3),layout="constrained",facecolor="#f6f8fb")
        super().__init__(figure)
        self.setMinimumSize(200,160)

    def plot(self, how):
        self.figure.clear()
        how(self.figure)
        self.draw_idle()

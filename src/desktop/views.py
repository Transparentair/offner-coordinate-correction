"""Cached image viewing, with camera-mask editing and plot widgets."""
import numpy as np
from matplotlib import colormaps
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QFrame, QGraphicsScene, QGraphicsView
from scipy.spatial import cKDTree
from plot_annotations import INK, PAPER, SPINE, annotation_font, draw_colorbar, tick_text, tick_values
from theme import COLORS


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
        self.setViewportUpdateMode(self.ViewportUpdateMode.FullViewportUpdate)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMinimumSize(180,175)
        self.setBackgroundBrush(PAPER)
        self.setToolTip("拖动平移 · 滚轮缩放 · 双击适应窗口")
        self.drag=None
        self.roi_mode=None
        self.stroke=None
        self.pixmap_item=None
        self.outline=None
        self.shape=None
        self.axes=(0.,0.,1.,1.,"X / px","Y / px")
        self.palette="turbo";self.value_unit="nm"

    def set_data(self, z, limits=None, reset=True, grayscale=False, axes=None, unit="nm"):
        if z is None:
            self.scene().clear();self.pixmap_item=None;self.shape=None;self.outline=None
            return
        h,w=z.shape
        mask=np.isfinite(z)
        if limits is None:
            limits=np.percentile(z[mask],[1,99]) if mask.any() else [0,1]
        lo,hi=map(float,limits)
        self.range=(lo,hi)
        self.palette="gray" if grayscale else "turbo";self.value_unit=unit
        if axes is not None:
            self.axes=axes
        if hi<=lo:
            hi=lo+1
        levels=np.where(mask,np.clip((z-lo)/(hi-lo),0,1),0)
        color=np.ascontiguousarray(colormaps[self.palette](levels,bytes=True))
        color[~mask]=list(COLORS["map_invalid_rgba"])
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

    def mark(self,x,y,cross=False):
        if self.outline is not None:
            self.scene().removeItem(self.outline);self.outline=None
        if self.shape is None:
            return
        pen=QPen(QColor("#fff3a3"));pen.setWidth(2);pen.setCosmetic(True)
        if cross:
            path=QPainterPath();path.moveTo(0,y);path.lineTo(self.shape[1],y)
            path.moveTo(x,0);path.lineTo(x,self.shape[0]);self.outline=self.scene().addPath(path,pen)
        else:
            self.outline=self.scene().addEllipse(x-5,y-5,10,10,pen)

    def fit(self):
        if self.shape is not None:
            h,w=self.shape
            vp=self.viewport()
            scale=max(.01,min((vp.width()-115)/w,(vp.height()-54)/h))
            plot=QRectF(-47/scale,-17/scale,w+115/scale,h+54/scale)
            self.setSceneRect(plot)
            self.fitInView(plot,Qt.AspectRatioMode.KeepAspectRatio)

    def drawForeground(self,painter,rect):
        if self.shape is None:
            return
        w,h=self.viewport().width(),self.viewport().height()
        if w<140 or h<105:
            return
        transform=self.viewportTransform()
        first=transform.map(QPointF(.5,.5));last=transform.map(QPointF(self.shape[1]-.5,self.shape[0]-.5))
        scale=transform.m11()
        left=max(43.,first.x()-.5*scale);right=min(w-64.,last.x()+.5*scale)
        top=max(13.,first.y()-.5*scale);bottom=min(h-33.,last.y()+.5*scale)
        if right-left<50 or bottom-top<45:
            return
        x0,y0,dx,dy,xlabel,ylabel=self.axes
        painter.save();painter.resetTransform();painter.setClipping(False)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing,True)
        painter.setFont(annotation_font(painter))
        painter.fillRect(QRectF(0,0,left,h),PAPER)
        painter.fillRect(QRectF(0,bottom,right,h-bottom),PAPER)
        painter.fillRect(QRectF(right,0,w-right,h),PAPER)
        painter.fillRect(QRectF(left,0,right-left,top),PAPER)
        painter.setPen(QPen(SPINE,1))
        painter.drawLine(QPointF(left,top),QPointF(left,bottom));painter.drawLine(QPointF(left,bottom),QPointF(right,bottom))
        for horizontal, low,high,lo,delta,start in [
            (True,max(left,first.x()),min(right,last.x()),x0,dx,first.x()),
            (False,max(top,first.y()),min(bottom,last.y()),y0,dy,first.y())]:
            if high<low or not delta:
                continue
            for tick in tick_values(lo+(low-start)/scale*delta,lo+(high-start)/scale*delta,4):
                pos=start+(tick-lo)/delta*scale
                if horizontal:
                    painter.setPen(QPen(SPINE,1))
                    painter.drawLine(QPointF(pos,bottom),QPointF(pos,bottom+4))
                    painter.setPen(QPen(INK,1))
                    painter.drawText(QRectF(pos-27,bottom+4,54,13),Qt.AlignmentFlag.AlignHCenter,tick_text(tick))
                else:
                    painter.setPen(QPen(SPINE,1))
                    painter.drawLine(QPointF(left-4,pos),QPointF(left,pos))
                    painter.setPen(QPen(INK,1))
                    painter.drawText(QRectF(1,pos-7,left-7,14),Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter,tick_text(tick))
        painter.setPen(QPen(INK,1))
        painter.drawText(QRectF(left,bottom+17,right-left,15),Qt.AlignmentFlag.AlignHCenter,xlabel)
        painter.drawText(QRectF(max(1,left-42),max(0,top-16),38,15),Qt.AlignmentFlag.AlignRight,ylabel)
        draw_colorbar(painter,QRectF(right+7,max(top,24),9,bottom-max(top,24)),self.range,self.value_unit,self.palette)
        painter.restore()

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
        figure=Figure(figsize=(4,3),layout="constrained",facecolor=COLORS["surface"])
        super().__init__(figure)
        self.setMinimumSize(200,160)

    def plot(self, how):
        self.figure.clear()
        how(self.figure)
        self.draw_idle()

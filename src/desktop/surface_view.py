"""GPU-backed height surface. The mesh is rebuilt only when the data changes."""
import numpy as np
from matplotlib import colormaps
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QMatrix4x4, QPainter, QPen, QSurfaceFormat, QVector3D
from PySide6.QtOpenGL import QOpenGLBuffer, QOpenGLShader, QOpenGLShaderProgram, QOpenGLVertexArrayObject
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QStackedLayout, QVBoxLayout, QWidget
from plot_annotations import INK, PAPER, SPINE, annotation_font, draw_colorbar, tick_text, tick_values
from theme import COLORS


VERTEX_SHADER="""#version 330 core
layout(location=0) in vec3 position;
layout(location=1) in vec3 color;
uniform mat4 view_projection;
out vec3 surface_color;
void main() {
    gl_Position = view_projection * vec4(position, 1.0);
    surface_color = color;
}
"""
FRAGMENT_SHADER="""#version 330 core
in vec3 surface_color;
out vec4 fragment;
void main() {
    fragment = vec4(surface_color, 1.0);
}
"""


def surface_geometry(height, pitch, limit=230):
    """Make a colored mesh from neighboring finite samples, preserving holes."""
    h,w=height.shape
    step=max(1,(max(h,w)-1+limit-2)//(limit-1))
    r=np.r_[np.arange(0,h-1,step),h-1];c=np.r_[np.arange(0,w-1,step),w-1]
    sampled=height[np.ix_(r,c)]
    good=np.isfinite(sampled)
    if not good.any():
        return np.empty((0,6),np.float32),None
    finite=height[np.isfinite(height)]
    low,high=np.percentile(finite,[1,99])
    span=max(high-low,np.finfo(float).eps)
    zmin,zmax=finite.min(),finite.max()
    zspan=max(zmax-zmin,np.finfo(float).eps)
    x,y=np.meshgrid((c-(w-1)/2)/max(w-1,h-1,1)*2,((h-1)/2-r)/max(w-1,h-1,1)*2)
    level=np.where(good,np.clip((sampled-low)/span,0,1),0)
    z=np.where(good,((sampled-zmin)/zspan-.5)*.85,0)
    color=colormaps["turbo"](level)[...,:3]
    samples=np.concatenate((np.dstack((x,y,z)),color),axis=2)
    # Traverse each quad by two triangles. Never draw a triangle through NaNs.
    ids=np.arange(sampled.size).reshape(sampled.shape)
    a=ids[:-1,:-1];b=ids[:-1,1:];c=ids[1:,:-1];d=ids[1:,1:]
    tris=np.stack((a,b,d,a,d,c),axis=-1).reshape(-1,3)
    tris=tris[good.ravel()[tris].all(axis=1)]
    surface=samples.reshape(-1,6)[tris.ravel()]
    # Fine, neutral reference grid under the surface.
    grey=COLORS["gl_grid_rgb"]
    lines=[]
    for v in np.linspace(-1,1,9):
        lines.extend(((v,-1,-.96,*grey),(v,1,-.96,*grey),(-1,v,-.96,*grey),(1,v,-.96,*grey)))
    unit="mm" if pitch>0 else "px"
    scale=pitch if pitch>0 else 1
    axis=dict(half=((w-1)/max(w-1,h-1,1),(h-1)/max(w-1,h-1,1)),
              spans=((w-1)*scale,(h-1)*scale),height=(float(zmin),float(zmax)),color=(float(low),float(high)),unit=unit)
    return np.ascontiguousarray(np.vstack((lines,surface)),dtype=np.float32),axis


class SurfaceCanvas(QOpenGLWidget):
    view_changed=Signal()

    def __init__(self):
        super().__init__()
        fmt=QSurfaceFormat();fmt.setVersion(3,3);fmt.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
        fmt.setDepthBufferSize(24);fmt.setSwapInterval(1)
        self.setFormat(fmt)
        self.setMinimumSize(240,200)
        self.mesh=np.empty((0,6),dtype=np.float32)
        self.program=None;self.buffer=None;self.frame_count=0;self.upload_count=0
        self.heading=-35.;self.incline=36.;self.magnification=1.;self.offset=[0.,0.]
        self.pending=True;self.drag=None
        self.axes=None

    def reset(self):
        self.heading=-35.;self.incline=36.;self.magnification=1.;self.offset=[0.,0.];self.redraw()

    def update_mesh(self,mesh,axes=None):
        self.mesh=mesh;self.axes=axes;self.pending=True;self.redraw()

    def redraw(self):
        self.update();self.view_changed.emit()

    def initializeGL(self):
        self.gl=self.context().functions();self.gl.initializeOpenGLFunctions()
        self.program=QOpenGLShaderProgram(self)
        stages=[(QOpenGLShader.ShaderTypeBit.Vertex,VERTEX_SHADER),(QOpenGLShader.ShaderTypeBit.Fragment,FRAGMENT_SHADER)]
        if not all(self.program.addShaderFromSourceCode(kind,source) for kind,source in stages) or not self.program.link():
            raise RuntimeError(self.program.log())
        self.buffer=QOpenGLBuffer();self.buffer.create()
        self.vao=QOpenGLVertexArrayObject(self);self.vao.create()
        self.context().aboutToBeDestroyed.connect(self.release_gl)
        self.pending=True

    def release_gl(self):
        self.makeCurrent()
        self.vao.destroy();self.buffer.destroy()
        self.doneCurrent();self.program=None

    def paintGL(self):
        if self.program is None:
            return
        gl=self.gl
        gl.glClearColor(*COLORS["gl_clear_rgba"])
        gl.glEnable(0x0B71)  # GL_DEPTH_TEST
        gl.glClear(0x4000|0x0100)  # GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT
        self.vao.bind();self.program.bind()
        if self.pending:
            self.buffer.bind();self.buffer.allocate(self.mesh.tobytes(),self.mesh.nbytes)
            for index in (0,1):
                self.program.enableAttributeArray(index)
                self.program.setAttributeBuffer(index,0x1406,index*12,3,24)  # GL_FLOAT
            self.buffer.release();self.pending=False;self.upload_count+=1
        self.program.setUniformValue("view_projection",self.view_matrix())
        if self.mesh.size:
            gl.glDrawArrays(0x0001,0,36)  # GL_LINES
            gl.glDrawArrays(0x0004,36,len(self.mesh)-36)  # GL_TRIANGLES
        self.program.release();self.vao.release();self.frame_count+=1

    def view_matrix(self):
        aspect=max(self.width(),1)/max(self.height(),1)
        half=1.82/self.magnification
        width=half*max(1,aspect);height=half*max(1,1/aspect)
        projection=QMatrix4x4();projection.ortho(-width,width,-height,height,-15,15)
        model=QMatrix4x4();model.translate(self.offset[0]-.075*width,self.offset[1],0.0)
        model.rotate(-self.incline,1,0,0);model.rotate(self.heading,0,0,1)
        return projection*model

    def mousePressEvent(self,event):
        self.drag=(event.position(),event.button());self.setCursor(Qt.CursorShape.ClosedHandCursor);event.accept()

    def mouseMoveEvent(self,event):
        if self.drag is None:
            return
        point,button=self.drag
        new=event.position();d=new-point
        if button==Qt.MouseButton.LeftButton and not event.modifiers()&Qt.KeyboardModifier.ShiftModifier:
            self.heading=(self.heading+d.x()*.45)%360
            self.incline=max(-89.,min(89.,self.incline+d.y()*.45))
        else:
            unit=3.64/(max(1,min(self.width(),self.height()))*self.magnification)
            self.offset[0]+=d.x()*unit;self.offset[1]-=d.y()*unit
        self.drag=(new,button);self.redraw();event.accept()

    def mouseReleaseEvent(self,event):
        self.drag=None;self.unsetCursor();event.accept()

    def mouseDoubleClickEvent(self,event):
        self.reset();event.accept()

    def wheelEvent(self,event):
        self.magnification=np.clip(self.magnification*1.17**(event.angleDelta().y()/120),.18,25.)
        self.redraw();event.accept()


class SurfaceAxes(QWidget):
    """Paint labels above the OpenGL layer without intercepting mouse events."""
    def __init__(self,canvas):
        super().__init__()
        self.canvas=canvas
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        canvas.view_changed.connect(self.update)

    def paintEvent(self,event):
        axes=self.canvas.axes;w,h=self.width(),self.height()
        if axes is None or w<240 or h<180:return
        matrix=self.canvas.view_matrix()
        def screen(point):
            p=matrix.map(QVector3D(*point))
            return QPointF((p.x()+1)*w/2,(1-p.y())*h/2)
        painter=QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing,True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing,True)
        painter.setFont(annotation_font(painter))
        painter.setPen(QPen(INK,1))
        sx,sy=axes['spans'];hx,hy=axes['half'];zlo,zhi=axes['height'];floor=-.96
        specifications=[
            (f"X / {axes['unit']}",-sx/2,sx/2,lambda t:(2*hx*t-hx,-hy,floor),QPointF(0,14)),
            (f"Y / {axes['unit']}",-sy/2,sy/2,lambda t:(-hx,2*hy*t-hy,floor),QPointF(-13,5)),
            ('Z / nm',zlo,zhi,lambda t:(-hx,-hy,.85*t-.425),QPointF(-15,0))]
        for title,lo,hi,loc,offset in specifications:
            if hi<=lo:continue
            painter.setPen(QPen(SPINE,1))
            painter.drawLine(screen(loc(0)),screen(loc(1)))
            for tick in tick_values(lo,hi,5):
                point=screen(loc((tick-lo)/(hi-lo)))
                painter.setPen(QPen(SPINE,1))
                painter.drawLine(point,point+offset*.3)
                painter.setPen(QPen(INK,1))
                box=QRectF(point.x()+offset.x()-24,point.y()+offset.y()-7,48,14)
                painter.drawText(box,Qt.AlignmentFlag.AlignHCenter,tick_text(tick))
            painter.setPen(QPen(INK,1))
            tail=screen(loc(1));label_x=min(max(tail.x()+offset.x()-35,0),w-138)
            label_y=min(max(tail.y()+offset.y()-21,0),h-19)
            box=QRectF(label_x,label_y,70,16)
            painter.drawText(box,Qt.AlignmentFlag.AlignHCenter,title)
        painter.fillRect(QRectF(w-68,0,68,h),PAPER)
        draw_colorbar(painter,QRectF(w-61,44,12,max(40,h-91)),axes['color'],'nm')
        painter.end()


class SurfaceView(QWidget):
    def __init__(self):
        super().__init__()
        self.source=None
        self.pitch=0
        self.canvas=SurfaceCanvas()
        self.legend=QLabel("等待有效高度数据")
        bar=QFrame();bar.setObjectName("toolbarCard")
        toolbar=QHBoxLayout(bar);toolbar.setContentsMargins(14,10,14,10);toolbar.setSpacing(10)
        toolbar.addWidget(self.legend);toolbar.addStretch()
        hint=QLabel("左键旋转 · 右键平移 · 滚轮缩放");hint.setProperty("role","muted")
        toolbar.addWidget(hint)
        reset=QPushButton("重置视角");reset.setProperty("variant","tonal");reset.setProperty("compact",True)
        reset.setCursor(Qt.CursorShape.PointingHandCursor)
        reset.clicked.connect(self.canvas.reset);toolbar.addWidget(reset)
        card=QFrame();card.setObjectName("card")
        cl=QVBoxLayout(card);cl.setContentsMargins(8,8,8,8)
        panel=QWidget();layers=QStackedLayout(panel);layers.setContentsMargins(0,0,0,0)
        layers.setStackingMode(QStackedLayout.StackingMode.StackAll)
        layers.addWidget(self.canvas);self.overlay=SurfaceAxes(self.canvas);layers.addWidget(self.overlay)
        layers.setCurrentWidget(self.overlay)
        cl.addWidget(panel,1)
        layout=QVBoxLayout(self);layout.setContentsMargins(0,2,0,0);layout.setSpacing(10)
        layout.addWidget(bar);layout.addWidget(card,1)

    def set_data(self,height,pitch=0):
        if self.source is height and self.pitch==pitch:
            return
        self.source=height;self.pitch=pitch
        if height is None:
            self.canvas.update_mesh(np.empty((0,6),np.float32));self.legend.setText("等待有效高度数据");return
        mesh,axes=surface_geometry(height,pitch)
        self.canvas.update_mesh(mesh,axes)
        if axes is None:
            self.legend.setText("无有效高度")
            return
        height_span=axes['height'][1]-axes['height'][0]
        lateral_span=max(axes['spans'])
        if pitch>0 and height_span>0 and lateral_span>0:
            exaggeration=.425*lateral_span/(height_span*1e-6)
            self.legend.setText(f"Z 向视觉放大 ×{exaggeration:.3g}")
        else:
            self.legend.setText("Z 按有效高度范围归一化")

"""Command-line acceptance for the frozen app and cached-view interaction."""
import json
from pathlib import Path
import time

import numpy as np
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QPainterPath
from PySide6.QtTest import QTest

from analysis import Options, metrics, reconstruct
from formats import read_measurement
from tracing import import_result
from views import corrected_image


def self_test(app,window,args):
    if len(args)!=3:
        raise ValueError("--self-test needs a measurement, a grid CSV and an output JSON path.")
    source,trace,out=map(Path,args)
    try:
        data=read_measurement(source)
        stats=reconstruct(data,Options(wavelength=data.wavelength,pitch=data.pitch))
        result=import_result(data,trace,"grid")
        window.loaded(data)
        path=QPainterPath();path.addRect(0,0,20,20);window.edit_roi(path)
        assert np.count_nonzero(window.roi)==400
        window.clear_roi()
        window.analysis_ready(stats)
        window.show();app.processEvents()
        window.raw.fit()
        valid=np.argwhere(data.mask);row,col=valid[len(valid)//3]
        hit=window.raw.mapFromScene(QPointF(col+.5,row+.5))
        scene=window.raw.mapToScene(hit);r=int(scene.y());c=int(scene.x())
        QTest.mouseClick(window.raw.viewport(),Qt.MouseButton.LeftButton,pos=hit)
        app.processEvents()
        assert window.analysis_tabs.currentIndex()==2 and window.profile_map.outline is not None
        assert window.profile_label.text().endswith(f"({data.origin[0]+c}, {data.origin[1]+r}) px")
        horizontal,vertical=window.profile.figure.axes
        assert np.array_equal(horizontal.lines[0].get_ydata(),data.height[r,:],equal_nan=True)
        assert np.array_equal(vertical.lines[0].get_ydata(),data.height[:,c],equal_nan=True)
        assert window.profile_map.axes[:4]==(*data.origin,1.,1.) and window.profile_map.value_unit=='nm'
        window.profile_map.fit()
        hit=window.profile_map.mapFromScene(QPointF(col+4.5,row+5.5))
        second=window.profile_map.mapToScene(hit)
        QTest.mouseClick(window.profile_map.viewport(),Qt.MouseButton.LeftButton,pos=hit)
        app.processEvents()
        assert window.profile_map.outline is not None
        assert window.profile_label.text().endswith(f"({data.origin[0]+int(second.x())}, {data.origin[1]+int(second.y())}) px")
        window.analysis_tabs.setCurrentIndex(0)
        app.processEvents()
        for other in (window.raw,window.processed,window.fitted,window.residual,window.trace_original):
            assert other.outline is None
        window.main.setCurrentIndex(1)
        window.trace_ready((result,corrected_image(result,True)))
        window.show();app.processEvents()
        view=window.trace_corrected
        view.scale(2.4,2.4)
        app.processEvents()
        cache_id=view.pixmap_item.pixmap().cacheKey()
        start_value=view.horizontalScrollBar().value()
        center=view.viewport().rect().center()
        QTest.mousePress(view.viewport(),Qt.MouseButton.LeftButton,pos=center)
        QTest.mouseMove(view.viewport(),center+QPoint(30,5),0)
        app.processEvents()
        assert view.horizontalScrollBar().value()!=start_value
        timings=[]
        for i in range(300):
            pos=center+QPoint(55*(i%6-3)//3,45*(i%5-2)//3)
            start=time.perf_counter()
            QTest.mouseMove(view.viewport(),pos,0)
            app.processEvents()
            timings.append((time.perf_counter()-start)*1000)
        QTest.mouseRelease(view.viewport(),Qt.MouseButton.LeftButton,pos=center)
        assert view.pixmap_item.pixmap().cacheKey()==cache_id
        report=dict(passed=True,measurement=metrics(data.height,data.wavelength),analysis=metrics(stats["maps"]["处理后"],data.wavelength),
                    correction=result.report,cached_image_reused=True,profile_click_verified=True,profile_crosshair_isolated=True,drag_events=len(timings),
                    dispatch_median_ms=float(np.median(timings)),dispatch_p95_ms=float(np.percentile(timings,95)),
                    dispatch_max_ms=max(timings),qt_platform=app.platformName())
    except Exception:
        import traceback
        out.write_text(traceback.format_exc(),encoding="utf-8")
        return 1
    out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    window.close()
    return 0


def surface_test(app,window,args):
    if len(args)!=2:
        raise ValueError("--surface-test needs a measurement and an output JSON path.")
    path,out=map(Path,args)
    try:
        data=read_measurement(path)
        window.resize(1280,850);window.move(-24000,-24000)
        window.loaded(data);window.analysis_tabs.setCurrentIndex(1)
        window.show()
        canvas=window.surface.canvas
        for _ in range(10):app.processEvents()
        assert canvas.isValid() and canvas.upload_count==1
        assert canvas.axes['unit']=='mm' and len(canvas.axes['color'])==2
        overlay=window.surface.overlay
        screenshot=window.surface.grab().toImage()
        x=overlay.width()-55
        top=overlay.mapTo(window.surface,QPoint(x,50));bottom=overlay.mapTo(window.surface,QPoint(x,overlay.height()-55))
        assert screenshot.pixelColor(top)!=screenshot.pixelColor(bottom)
        initial=canvas.grabFramebuffer();center=canvas.rect().center()
        QTest.mousePress(canvas,Qt.MouseButton.LeftButton,pos=center)
        elapsed=[]
        for n in range(120):
            t=time.perf_counter()
            QTest.mouseMove(canvas,center+QPoint(n-60,n%36-18),0)
            rendered=canvas.grabFramebuffer()
            elapsed.append((time.perf_counter()-t)*1000)
        QTest.mouseRelease(canvas,Qt.MouseButton.LeftButton,pos=center)
        assert not rendered.isNull() and initial!=rendered and canvas.upload_count==1
        report=dict(passed=True,colorbar_rendered=True,triangle_count=(len(canvas.mesh)-36)//3,uploads=canvas.upload_count,
                    rotation_frames=len(elapsed),p95_ms=float(np.percentile(elapsed,95)),
                    median_ms=float(np.median(elapsed)),max_ms=max(elapsed),renderer="OpenGL",qt_platform=app.platformName())
    except Exception:
        import traceback
        out.write_text(traceback.format_exc(),encoding="utf-8")
        return 1
    out.write_text(json.dumps(report,indent=2),encoding="utf-8")
    window.close()
    return 0

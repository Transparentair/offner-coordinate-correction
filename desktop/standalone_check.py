"""Command-line acceptance for the frozen app and cached-view interaction."""
import json
from pathlib import Path
import time

import numpy as np
from PySide6.QtCore import QPoint, Qt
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
                    correction=result.report,cached_image_reused=True,drag_events=len(timings),
                    dispatch_median_ms=float(np.median(timings)),dispatch_p95_ms=float(np.percentile(timings,95)),
                    dispatch_max_ms=max(timings),qt_platform=app.platformName())
    except Exception:
        import traceback
        out.write_text(traceback.format_exc(),encoding="utf-8")
        return 1
    out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    window.close()
    return 0

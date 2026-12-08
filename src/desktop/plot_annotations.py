"""Lightweight Qt annotations shared by the two display paths."""
from functools import lru_cache
from math import ceil, floor, log10

import numpy as np
from matplotlib import colormaps
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen

from theme import COLORS


INK=QColor(COLORS["ink_annotation"])
SPINE=QColor(COLORS["outline"])
PAPER=QColor(COLORS["map_paper"])


def annotation_font(painter):
    font=QFont(painter.font())
    font.setPixelSize(11)
    return font


def set_annotation_theme(ink,paper):
    INK.setNamedColor(ink)
    PAPER.setNamedColor(paper)


def tick_values(a,b,count=5):
    lo,hi=sorted((a,b))
    if not np.isfinite([lo,hi]).all() or lo==hi:
        return [lo] if np.isfinite(lo) else []
    raw=(hi-lo)/max(1,count-1)
    scale=10**floor(log10(raw))
    step=scale*min((1,2,2.5,5,10),key=lambda x:abs(log10(x/(raw/scale))))
    start=ceil(lo/step-1e-10)
    stop=floor(hi/step+1e-10)
    return [k*step for k in range(start,stop+1)]


def tick_text(value):
    return f"{0 if value == 0 else value:.4g}"


@lru_cache(maxsize=4)
def stops(name):
    return tuple((i/24,QColor.fromRgbF(*colormaps[name](i/24))) for i in range(25))


def draw_colorbar(painter, rect, limits, unit, palette="turbo"):
    lo,hi=limits
    if not np.isfinite([lo,hi]).all():
        return
    span=hi-lo
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing,True)
    painter.setFont(annotation_font(painter))
    brush=QLinearGradient(rect.bottomLeft(),rect.topLeft())
    brush.setStops(stops(palette));painter.fillRect(rect,brush)
    painter.setPen(QPen(SPINE,1));painter.drawRect(rect)
    painter.setPen(QPen(INK,1))
    painter.drawText(QRectF(rect.left()-2,rect.top()-20,47,16),Qt.AlignmentFlag.AlignLeft,unit)
    labels=np.linspace(hi,lo,5) if span>0 else [lo]
    for value in labels:
        y=rect.bottom()-(value-lo)/span*rect.height() if span>0 else rect.center().y()
        painter.setPen(QPen(SPINE,1))
        painter.drawLine(QPointF(rect.right(),y),QPointF(rect.right()+4,y))
        painter.setPen(QPen(INK,1))
        painter.drawText(QRectF(rect.right()+6,y-8,53,16),Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter,tick_text(value))
    painter.restore()

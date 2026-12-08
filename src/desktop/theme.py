"""Google Material 3 inspired visual theme for Offner Desktop."""
from __future__ import annotations

from pathlib import Path
import os
import sys
import tempfile

import matplotlib
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import QApplication, QProxyStyle, QStyle, QStyleFactory


# Google Material 3 / Workspace Light palette tokens
COLORS = {
    "primary": "#1A73E8",
    "primary_hover": "#1765CC",
    "primary_pressed": "#1557B0",
    "primary_container": "#E8F0FE",
    "primary_container_hover": "#D2E3FC",
    "primary_container_pressed": "#C2DBFF",
    "on_primary": "#FFFFFF",
    "on_primary_container": "#1557B0",
    "surface": "#FFFFFF",
    "canvas": "#F8F9FA",
    "surface_variant": "#F1F3F4",
    "surface_variant_hover": "#E8EAED",
    "outline": "#DADCE0",
    "outline_subtle": "#E0E3E7",
    "divider": "#E8EAED",
    "text_primary": "#202124",
    "text_secondary": "#5F6368",
    "text_muted": "#80868B",
    "ink_annotation": "#5F6368",
    "ink_annotation_strong": "#3C4043",
    "map_paper": "#FFFFFF",
    "map_invalid_rgba": (241, 243, 244, 255),
    "gl_clear_rgba": (1.0, 1.0, 1.0, 1.0),
    "gl_grid_rgb": (0.855, 0.863, 0.878),
    "crosshair": "#FFFFFF",
    "crosshair_halo": "#202124",
    "chart_cycle": ("#1A73E8", "#EA4335", "#34A853", "#F9AB00", "#9334E6", "#00ACC1"),
}

UI_FONT_CANDIDATES = (
    "Noto Sans SC",
    "Google Sans",
    "Roboto",
    "Segoe UI Variable",
    "Microsoft YaHei UI",
    "PingFang SC",
    "Segoe UI",
    "Microsoft YaHei",
)

MONO_FONT_CANDIDATES = (
    "Roboto Mono",
    "JetBrains Mono",
    "Cascadia Mono",
    "Consolas",
)


def pick_font_family(candidates: tuple[str, ...], fallback: str) -> str:
    available = set(QFontDatabase.families())
    for name in candidates:
        if name in available:
            return name
    return fallback


class GoogleStyle(QProxyStyle):
    """Subtle vector polish on top of Fusion for Google Material 3 controls."""

    def __init__(self):
        super().__init__(QStyleFactory.create("Fusion"))

    def drawPrimitive(self, element, option, painter, widget=None):
        if element == QStyle.PrimitiveElement.PE_FrameFocusRect:
            return
        if element == QStyle.PrimitiveElement.PE_IndicatorCheckBox:
            self._draw_checkbox(option, painter)
            return
        if element in (
            QStyle.PrimitiveElement.PE_IndicatorArrowDown,
            QStyle.PrimitiveElement.PE_IndicatorArrowUp,
            QStyle.PrimitiveElement.PE_IndicatorSpinDown,
            QStyle.PrimitiveElement.PE_IndicatorSpinUp,
        ):
            direction = "up" if element in (
                QStyle.PrimitiveElement.PE_IndicatorArrowUp,
                QStyle.PrimitiveElement.PE_IndicatorSpinUp,
            ) else "down"
            self._draw_chevron(option, painter, direction)
            return
        super().drawPrimitive(element, option, painter, widget)

    def _draw_checkbox(self, option, painter: QPainter):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(option.rect)
        size = min(rect.width(), rect.height(), 18.0)
        box = QRectF(
            rect.center().x() - size / 2.0,
            rect.center().y() - size / 2.0,
            size,
            size,
        ).adjusted(1.0, 1.0, -1.0, -1.0)
        state = option.state
        enabled = bool(state & QStyle.StateFlag.State_Enabled)
        checked = bool(state & QStyle.StateFlag.State_On)
        indeterminate = bool(state & QStyle.StateFlag.State_NoChange)
        hovered = bool(state & QStyle.StateFlag.State_MouseOver)

        if checked or indeterminate:
            fill = QColor(COLORS["primary"] if enabled else COLORS["outline"])
            if enabled and hovered:
                fill = QColor(COLORS["primary_hover"])
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(box, 4.0, 4.0)

            pen = QPen(QColor("#FFFFFF"), 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            if indeterminate:
                y = box.center().y()
                painter.drawLine(QPointF(box.left() + 3.5, y), QPointF(box.right() - 3.5, y))
            else:
                path = QPainterPath()
                path.moveTo(box.left() + box.width() * 0.22, box.top() + box.height() * 0.52)
                path.lineTo(box.left() + box.width() * 0.43, box.top() + box.height() * 0.72)
                path.lineTo(box.left() + box.width() * 0.80, box.top() + box.height() * 0.30)
                painter.drawPath(path)
        else:
            border_color = COLORS["primary"] if (enabled and hovered) else (
                COLORS["text_secondary"] if enabled else COLORS["outline"]
            )
            fill_color = COLORS["primary_container"] if (enabled and hovered) else COLORS["surface"]
            painter.setBrush(QColor(fill_color))
            painter.setPen(QPen(QColor(border_color), 1.6))
            painter.drawRoundedRect(box, 4.0, 4.0)
        painter.restore()

    def _draw_chevron(self, option, painter: QPainter, direction: str):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        state = option.state
        enabled = bool(state & QStyle.StateFlag.State_Enabled)
        hovered = bool(state & QStyle.StateFlag.State_MouseOver)
        color = COLORS["primary"] if (enabled and hovered) else (
            COLORS["text_secondary"] if enabled else COLORS["outline"]
        )
        cx = option.rect.center().x() + 0.5
        cy = option.rect.center().y() + 0.5
        span = 3.2
        rise = 1.8
        path = QPainterPath()
        if direction == "down":
            path.moveTo(cx - span, cy - rise)
            path.lineTo(cx, cy + rise)
            path.lineTo(cx + span, cy - rise)
        else:
            path.moveTo(cx - span, cy + rise)
            path.lineTo(cx, cy - rise)
            path.lineTo(cx + span, cy + rise)
        pen = QPen(QColor(color), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.restore()


def _ensure_chevron_icons() -> dict[str, str]:
    """Generate crisp HiDPI chevron PNGs in a temp cache for QSS subcontrols."""
    try:
        cache_dir = Path(tempfile.gettempdir()) / "offner_google_m3_icons_v1"
        cache_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        return {}
    specs = {
        "down": ("down", COLORS["text_secondary"], 24, 5.2, 2.8, 2.1),
        "down_hover": ("down", COLORS["primary"], 24, 5.2, 2.8, 2.2),
        "spin_up": ("up", COLORS["text_secondary"], 18, 3.6, 2.0, 1.9),
        "spin_up_hover": ("up", COLORS["primary"], 18, 3.6, 2.0, 2.0),
        "spin_down": ("down", COLORS["text_secondary"], 18, 3.6, 2.0, 1.9),
        "spin_down_hover": ("down", COLORS["primary"], 18, 3.6, 2.0, 2.0),
    }
    urls = {}
    for name, (direction, color, size, span, rise, stroke) in specs.items():
        path = cache_dir / f"{name}.png"
        try:
            needs_write = not (path.is_file() and path.stat().st_size > 0 and not QImage(str(path)).isNull())
            if needs_write:
                img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
                img.fill(Qt.GlobalColor.transparent)
                p = QPainter(img)
                p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                cx = size / 2.0
                cy = size / 2.0
                path_shape = QPainterPath()
                if direction == "down":
                    path_shape.moveTo(cx - span, cy - rise)
                    path_shape.lineTo(cx, cy + rise)
                    path_shape.lineTo(cx + span, cy - rise)
                else:
                    path_shape.moveTo(cx - span, cy + rise)
                    path_shape.lineTo(cx, cy - rise)
                    path_shape.lineTo(cx + span, cy + rise)
                pen = QPen(
                    QColor(color),
                    stroke,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin,
                )
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(path_shape)
                p.end()
                tmp_path = None
                try:
                    with tempfile.NamedTemporaryFile(
                        dir=cache_dir, prefix=f".{name}_", suffix=".png", delete=False
                    ) as handle:
                        tmp_path = Path(handle.name)
                    if not img.save(str(tmp_path), "PNG"):
                        raise OSError(f"failed to save {tmp_path}")
                    os.replace(tmp_path, path)
                finally:
                    if tmp_path is not None:
                        tmp_path.unlink(missing_ok=True)
            urls[name] = path.as_posix()
        except OSError:
            continue
    return urls


def build_stylesheet(ui_font: str, mono_font: str, icons: dict[str, str] | None = None) -> str:
    icons = icons or {}
    down_arrow = f'image: url("{icons["down"]}");' if "down" in icons else ""
    down_arrow_hover = f'image: url("{icons["down_hover"]}");' if "down_hover" in icons else ""
    spin_up = f'image: url("{icons["spin_up"]}");' if "spin_up" in icons else ""
    spin_up_hover = f'image: url("{icons["spin_up_hover"]}");' if "spin_up_hover" in icons else ""
    spin_down = f'image: url("{icons["spin_down"]}");' if "spin_down" in icons else ""
    spin_down_hover = f'image: url("{icons["spin_down_hover"]}");' if "spin_down_hover" in icons else ""
    return f"""
/* ===== Base & Typography ===== */
QWidget {{
    font-family: "{ui_font}", "Noto Sans SC", "Segoe UI Variable", "Microsoft YaHei UI", sans-serif;
    font-size: 13px;
    color: {COLORS["text_primary"]};
}}

QMainWindow, QDialog {{
    background: {COLORS["canvas"]};
}}

QLabel {{
    background: transparent;
    color: {COLORS["text_primary"]};
}}

QLabel[role="muted"] {{
    color: {COLORS["text_secondary"]};
    font-size: 12px;
}}

QLabel[role="section"] {{
    color: {COLORS["on_primary_container"]};
    font-size: 12px;
    font-weight: 600;
    padding-top: 1px;
}}

QLabel[role="filename"] {{
    color: {COLORS["text_primary"]};
    font-size: 14px;
    font-weight: 600;
}}

QLabel[role="mono"] {{
    font-family: "{ui_font}", "Segoe UI Variable", "Microsoft YaHei UI", sans-serif;
    color: {COLORS["text_primary"]};
    font-size: 12.5px;
}}

/* ===== Top-Level Workspace Navigation Tabs ===== */
QTabWidget#mainTabs::pane {{
    border: none;
    background: {COLORS["canvas"]};
}}

QTabWidget#mainTabs > QTabBar {{
    background: {COLORS["surface"]};
    qproperty-drawBase: 0;
    border-bottom: 1px solid {COLORS["outline_subtle"]};
}}

QTabWidget#mainTabs > QTabBar::tab {{
    background: transparent;
    color: {COLORS["text_secondary"]};
    font-size: 14px;
    font-weight: 500;
    padding: 11px 22px 10px 22px;
    margin: 0px 2px;
    border: none;
    border-bottom: 3px solid transparent;
}}

QTabWidget#mainTabs > QTabBar::tab:hover:!selected {{
    color: {COLORS["text_primary"]};
    background: {COLORS["surface_variant"]};
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
}}

QTabWidget#mainTabs > QTabBar::tab:selected {{
    color: {COLORS["primary"]};
    font-weight: 600;
    border-bottom: 3px solid {COLORS["primary"]};
}}

/* ===== Secondary Content Tabs (Analysis Views) ===== */
QTabWidget#contentTabs::pane {{
    border: none;
    background: {COLORS["canvas"]};
    padding-top: 8px;
}}

QTabWidget#contentTabs > QTabBar {{
    background: transparent;
    qproperty-drawBase: 0;
    border-bottom: 1px solid {COLORS["outline_subtle"]};
}}

QTabWidget#contentTabs > QTabBar::tab {{
    background: transparent;
    color: {COLORS["text_secondary"]};
    font-size: 13px;
    font-weight: 500;
    padding: 7px 14px;
    margin: 4px 3px 6px 0px;
    border: none;
    border-radius: 16px;
}}

QTabWidget#contentTabs > QTabBar::tab:hover:!selected {{
    background: {COLORS["surface_variant"]};
    color: {COLORS["text_primary"]};
}}

QTabWidget#contentTabs > QTabBar::tab:selected {{
    background: {COLORS["primary_container"]};
    color: {COLORS["on_primary_container"]};
    font-weight: 600;
}}

/* ===== Sidebar Segmented Tabs ===== */
QTabWidget#sidebarTabs::pane {{
    border: 1px solid {COLORS["outline_subtle"]};
    border-radius: 12px;
    background: {COLORS["surface"]};
    padding: 6px 4px 4px 4px;
    margin-top: 6px;
}}

QTabWidget#sidebarTabs > QTabBar {{
    background: transparent;
    qproperty-drawBase: 0;
}}

QTabWidget#sidebarTabs > QTabBar::tab {{
    background: {COLORS["surface_variant"]};
    color: {COLORS["text_secondary"]};
    font-size: 12.5px;
    font-weight: 500;
    padding: 6px 14px;
    margin-right: 6px;
    border: none;
    border-radius: 14px;
}}

QTabWidget#sidebarTabs > QTabBar::tab:hover:!selected {{
    background: {COLORS["surface_variant_hover"]};
    color: {COLORS["text_primary"]};
}}

QTabWidget#sidebarTabs > QTabBar::tab:selected {{
    background: {COLORS["primary_container"]};
    color: {COLORS["on_primary_container"]};
    font-weight: 600;
}}

/* ===== Sidebar & Scroll Areas ===== */
QScrollArea {{
    border: none;
    background: transparent;
}}

QScrollArea#sidebarScroll {{
    background: {COLORS["surface"]};
    border-right: 1px solid {COLORS["outline_subtle"]};
}}

QWidget#sidebarContainer {{
    background: {COLORS["surface"]};
}}

QWidget#workspaceContainer {{
    background: {COLORS["canvas"]};
}}

QWidget#formPage {{
    background: {COLORS["surface"]};
}}

/* ===== Cards & Surfaces ===== */
QFrame#card {{
    background: {COLORS["surface"]};
    border: 1px solid {COLORS["outline_subtle"]};
    border-radius: 12px;
}}

QLabel#cardTitle {{
    color: {COLORS["text_primary"]};
    font-size: 13.5px;
    font-weight: 600;
    padding: 0px;
}}

QFrame#infoCard {{
    background: {COLORS["canvas"]};
    border: 1px solid {COLORS["divider"]};
    border-radius: 10px;
}}

QFrame#metricsCard {{
    background: #F4F8FE;
    border: 1px solid #D2E3FC;
    border-radius: 10px;
}}

QFrame#warningCard {{
    background: #FEF7E0;
    border: 1px solid #FDE293;
    border-radius: 10px;
}}

QLabel[role="warning"] {{
    color: #B06000;
    font-size: 12px;
}}

QFrame#toolbarCard {{
    background: {COLORS["surface"]};
    border: 1px solid {COLORS["outline_subtle"]};
    border-radius: 12px;
}}

/* Legacy QGroupBox fallback if used anywhere */
QGroupBox {{
    background: {COLORS["surface"]};
    border: 1px solid {COLORS["outline_subtle"]};
    border-radius: 12px;
    margin-top: 14px;
    padding: 14px 10px 10px 10px;
    font-weight: 600;
    color: {COLORS["text_primary"]};
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 6px;
    color: {COLORS["text_primary"]};
}}

/* ===== Buttons (Material 3 Pill Hierarchy) ===== */
QPushButton {{
    background: {COLORS["surface"]};
    color: {COLORS["text_primary"]};
    border: 1px solid {COLORS["outline"]};
    border-radius: 16px;
    padding: 6px 14px;
    min-height: 20px;
    font-weight: 500;
}}

QPushButton:hover {{
    background: {COLORS["canvas"]};
    border-color: #BDC1C6;
}}

QPushButton:pressed {{
    background: {COLORS["surface_variant_hover"]};
}}

QPushButton:disabled {{
    background: {COLORS["surface_variant"]};
    color: {COLORS["text_muted"]};
    border-color: {COLORS["divider"]};
}}

QPushButton[primary="true"] {{
    background: {COLORS["primary"]};
    color: {COLORS["on_primary"]};
    border: 1px solid {COLORS["primary"]};
    font-weight: 600;
}}

QPushButton[primary="true"]:hover {{
    background: {COLORS["primary_hover"]};
    border-color: {COLORS["primary_hover"]};
}}

QPushButton[primary="true"]:pressed {{
    background: {COLORS["primary_pressed"]};
    border-color: {COLORS["primary_pressed"]};
}}

QPushButton[primary="true"]:disabled {{
    background: {COLORS["outline"]};
    border-color: {COLORS["outline"]};
    color: #FFFFFF;
}}

QPushButton[variant="tonal"] {{
    background: {COLORS["primary_container"]};
    color: {COLORS["on_primary_container"]};
    border: 1px solid transparent;
    font-weight: 600;
}}

QPushButton[variant="tonal"]:hover {{
    background: {COLORS["primary_container_hover"]};
}}

QPushButton[variant="tonal"]:pressed {{
    background: {COLORS["primary_container_pressed"]};
}}

QPushButton[variant="subtle"] {{
    background: {COLORS["surface_variant"]};
    color: {COLORS["text_primary"]};
    border: 1px solid transparent;
    font-weight: 500;
}}

QPushButton[variant="subtle"]:hover {{
    background: {COLORS["surface_variant_hover"]};
}}

QPushButton[compact="true"] {{
    border-radius: 14px;
    padding: 4px 12px;
    min-height: 18px;
    font-size: 12.5px;
}}

/* ===== Inputs: ComboBox, SpinBox, DoubleSpinBox ===== */
QComboBox, QSpinBox, QDoubleSpinBox {{
    background: {COLORS["surface"]};
    color: {COLORS["text_primary"]};
    border: 1px solid {COLORS["outline"]};
    border-radius: 8px;
    padding: 4px 10px;
    min-height: 22px;
    selection-background-color: {COLORS["primary_container"]};
    selection-color: {COLORS["on_primary_container"]};
}}

QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {{
    border-color: #BDC1C6;
    background: #FAFBFD;
}}

QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border: 1.5px solid {COLORS["primary"]};
    background: {COLORS["surface"]};
}}

QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{
    background: {COLORS["surface_variant"]};
    color: {COLORS["text_muted"]};
    border-color: {COLORS["divider"]};
}}

QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 26px;
    border: none;
    background: transparent;
}}

QComboBox::down-arrow {{
    width: 14px;
    height: 14px;
    {down_arrow}
}}

QComboBox::down-arrow:hover, QComboBox::down-arrow:on {{
    {down_arrow_hover}
}}

QComboBox QAbstractItemView {{
    background: {COLORS["surface"]};
    color: {COLORS["text_primary"]};
    border: 1px solid {COLORS["outline"]};
    border-radius: 8px;
    padding: 4px;
    outline: 0;
    selection-background-color: {COLORS["primary_container"]};
    selection-color: {COLORS["on_primary_container"]};
}}

QComboBox QAbstractItemView::item {{
    min-height: 26px;
    padding: 4px 10px;
    border-radius: 6px;
}}

QSpinBox::up-button, QDoubleSpinBox::up-button {{
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 22px;
    border: none;
    border-top-right-radius: 7px;
    background: transparent;
    margin: 2px 2px 0px 0px;
}}

QSpinBox::down-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: 22px;
    border: none;
    border-bottom-right-radius: 7px;
    background: transparent;
    margin: 0px 2px 2px 0px;
}}

QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{
    background: {COLORS["surface_variant"]};
}}

QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
    width: 10px;
    height: 10px;
    {spin_up}
}}

QSpinBox::up-arrow:hover, QDoubleSpinBox::up-arrow:hover {{
    {spin_up_hover}
}}

QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
    width: 10px;
    height: 10px;
    {spin_down}
}}

QSpinBox::down-arrow:hover, QDoubleSpinBox::down-arrow:hover {{
    {spin_down_hover}
}}

/* ===== CheckBox ===== */
QCheckBox {{
    spacing: 8px;
    color: {COLORS["text_primary"]};
    padding: 2px 0px;
}}

QCheckBox::indicator {{
    width: 18px;
    height: 18px;
}}

/* ===== Graphics View & Tables ===== */
QGraphicsView {{
    border: none;
    background: {COLORS["map_paper"]};
}}

QTableWidget {{
    background: {COLORS["surface"]};
    alternate-background-color: #FAFBFD;
    color: {COLORS["text_primary"]};
    border: 1px solid {COLORS["outline_subtle"]};
    border-radius: 12px;
    gridline-color: {COLORS["divider"]};
    selection-background-color: {COLORS["primary_container"]};
    selection-color: {COLORS["on_primary_container"]};
    outline: 0;
}}

QTableWidget::item {{
    padding: 6px 10px;
}}

QHeaderView::section {{
    background: {COLORS["canvas"]};
    color: {COLORS["text_secondary"]};
    font-weight: 600;
    font-size: 12.5px;
    padding: 8px 10px;
    border: none;
    border-bottom: 1px solid {COLORS["outline_subtle"]};
    border-right: 1px solid {COLORS["divider"]};
}}

QHeaderView::section:last {{
    border-right: none;
}}

QTableCornerButton::section {{
    background: {COLORS["canvas"]};
    border: none;
    border-bottom: 1px solid {COLORS["outline_subtle"]};
}}

/* ===== Splitter ===== */
QSplitter::handle {{
    background: transparent;
}}

QSplitter::handle:horizontal {{
    width: 6px;
}}

QSplitter::handle:vertical {{
    height: 6px;
}}

QSplitter::handle:hover {{
    background: {COLORS["primary_container"]};
    border-radius: 3px;
}}

/* ===== Minimal Modern Scrollbars ===== */
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 4px 1px 4px 1px;
}}

QScrollBar::handle:vertical {{
    background: {COLORS["outline"]};
    border-radius: 4px;
    min-height: 28px;
}}

QScrollBar::handle:vertical:hover {{
    background: #BDC1C6;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
    height: 0px;
}}

QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 1px 4px 1px 4px;
}}

QScrollBar::handle:horizontal {{
    background: {COLORS["outline"]};
    border-radius: 4px;
    min-width: 28px;
}}

QScrollBar::handle:horizontal:hover {{
    background: #BDC1C6;
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: transparent;
    width: 0px;
}}

/* ===== StatusBar & Tooltips ===== */
QStatusBar {{
    background: {COLORS["surface"]};
    color: {COLORS["text_secondary"]};
    border-top: 1px solid {COLORS["outline_subtle"]};
    font-size: 12px;
    padding: 3px 10px;
}}

QStatusBar::item {{
    border: none;
}}

QToolTip {{
    background: #202124;
    color: #FFFFFF;
    border: none;
    border-radius: 6px;
    padding: 5px 9px;
    font-size: 12px;
}}
"""


def configure_matplotlib(ui_font: str):
    """Align Matplotlib plots with Google Material 3 aesthetic."""
    matplotlib.rcParams.update({
        "figure.facecolor": COLORS["surface"],
        "axes.facecolor": COLORS["surface"],
        "axes.edgecolor": COLORS["outline"],
        "axes.linewidth": 0.9,
        "axes.labelcolor": COLORS["text_secondary"],
        "axes.titlecolor": COLORS["text_primary"],
        "axes.titlesize": 10.5,
        "axes.titleweight": "semibold",
        "axes.labelsize": 9.5,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.color": COLORS["divider"],
        "grid.linewidth": 0.8,
        "grid.alpha": 1.0,
        "xtick.color": COLORS["text_secondary"],
        "ytick.color": COLORS["text_secondary"],
        "xtick.labelsize": 8.5,
        "ytick.labelsize": 8.5,
        "legend.frameon": True,
        "legend.facecolor": COLORS["surface"],
        "legend.edgecolor": COLORS["outline_subtle"],
        "legend.fontsize": 8.5,
        "lines.linewidth": 1.6,
        "font.sans-serif": [ui_font, "Noto Sans SC", "Microsoft YaHei", "DejaVu Sans"],
        "axes.unicode_minus": False,
        "axes.prop_cycle": matplotlib.cycler(color=list(COLORS["chart_cycle"])),
    })


def _load_bundled_fonts() -> str | None:
    """Load bundled Source Han Sans SC if present; return family name or None."""
    from matplotlib import font_manager

    fonts = (
        Path(sys._MEIPASS) / "desktop" / "fonts"
        if getattr(sys, "frozen", False)
        else Path(__file__).parent / "fonts"
    )
    files = [fonts / f"SourceHanSansSC-{weight}.otf" for weight in ("Regular", "Bold")]
    if not all(file.is_file() for file in files):
        return None
    loaded = []
    for file in files:
        if QFontDatabase.addApplicationFont(str(file)) < 0:
            return None
        loaded.append(file)
    for file in loaded:
        try:
            font_manager.fontManager.addfont(str(file))
        except Exception:
            pass
    return "Source Han Sans SC"


def apply_google_theme(app: QApplication) -> tuple[str, str]:
    """Apply Google Material 3 style, palette, fonts, and Matplotlib defaults."""
    bundled = _load_bundled_fonts()
    if bundled:
        ui_font = bundled
        mono_font = bundled
    else:
        ui_font = pick_font_family(UI_FONT_CANDIDATES, "Segoe UI")
        mono_font = pick_font_family(MONO_FONT_CANDIDATES, "Consolas")

    app.setStyle(GoogleStyle())
    font = QFont(ui_font, 9)
    font.setPixelSize(13)
    font.setHintingPreference(QFont.HintingPreference.PreferDefaultHinting)
    app.setFont(font)

    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(COLORS["canvas"]))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(COLORS["text_primary"]))
    palette.setColor(QPalette.ColorRole.Base, QColor(COLORS["surface"]))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#FAFBFD"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#202124"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.Text, QColor(COLORS["text_primary"]))
    palette.setColor(QPalette.ColorRole.Button, QColor(COLORS["surface"]))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(COLORS["text_primary"]))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(COLORS["primary"]))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.Link, QColor(COLORS["primary"]))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(COLORS["text_muted"]))
    app.setPalette(palette)

    icons = _ensure_chevron_icons()
    app.setStyleSheet(build_stylesheet(ui_font, mono_font, icons))
    configure_matplotlib(ui_font)
    matplotlib.rcParams['font.family'] = [ui_font]
    return ui_font, mono_font

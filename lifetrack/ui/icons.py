"""自绘矢量图标：不依赖图片资源，任意 DPI 清晰。"""
from __future__ import annotations

import math
from functools import lru_cache

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)

from . import theme


def paint_icon(painter: QPainter, rect: QRectF, name: str, color: str, stroke: float = 1.9) -> None:
    """在 rect 内绘制 24×24 网格的线性图标。"""
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)
    scale = min(rect.width(), rect.height()) / 24.0
    painter.translate(
        rect.center().x() - 12 * scale, rect.center().y() - 12 * scale
    )
    painter.scale(scale, scale)
    pen = QPen(QColor(color), stroke, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)

    if name == "home":
        path = QPainterPath()
        path.moveTo(3.2, 10.6)
        path.lineTo(12, 3.4)
        path.lineTo(20.8, 10.6)
        painter.drawPath(path)
        painter.drawRoundedRect(QRectF(5.4, 9.8, 13.2, 10.7), 2.2, 2.2)
        painter.drawRoundedRect(QRectF(9.8, 14.4, 4.4, 6.1), 1.2, 1.2)
    elif name == "clock":
        painter.drawEllipse(QPointF(12, 12), 8.6, 8.6)
        painter.drawLine(QPointF(12, 7.0), QPointF(12, 12.4))
        painter.drawLine(QPointF(12, 12.4), QPointF(16.1, 14.4))
    elif name == "wallet":
        painter.drawRoundedRect(QRectF(3.4, 6.4, 17.2, 12.4), 2.6, 2.6)
        painter.drawLine(QPointF(3.4, 10.6), QPointF(20.6, 10.6))
        painter.setBrush(QColor(color))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(16.6, 15.2), 1.2, 1.2)
    elif name == "calendar":
        painter.drawRoundedRect(QRectF(3.4, 5.4, 17.2, 15.0), 2.6, 2.6)
        painter.drawLine(QPointF(8.2, 3.2), QPointF(8.2, 7.4))
        painter.drawLine(QPointF(15.8, 3.2), QPointF(15.8, 7.4))
        painter.drawLine(QPointF(3.4, 9.6), QPointF(20.6, 9.6))
        painter.setBrush(QColor(color))
        painter.setPen(Qt.NoPen)
        for x, y in ((7.8, 13.0), (12.0, 13.0), (16.2, 13.0), (7.8, 16.6), (12.0, 16.6)):
            painter.drawEllipse(QPointF(x, y), 0.95, 0.95)
    elif name == "book":
        painter.drawRoundedRect(QRectF(4.0, 3.4, 16.0, 17.2), 2.6, 2.6)
        painter.drawLine(QPointF(8.6, 3.4), QPointF(8.6, 20.6))
        painter.drawLine(QPointF(11.4, 8.0), QPointF(17.0, 8.0))
        painter.drawLine(QPointF(11.4, 11.6), QPointF(17.0, 11.6))
    elif name == "check":
        painter.drawEllipse(QPointF(12, 12), 8.6, 8.6)
        path = QPainterPath()
        path.moveTo(7.4, 12.2)
        path.lineTo(10.6, 15.4)
        path.lineTo(16.7, 9.0)
        painter.drawPath(path)
    elif name == "chart":
        painter.setBrush(QColor(color))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(QRectF(4.2, 12.6, 3.4, 7.6), 1.2, 1.2)
        painter.drawRoundedRect(QRectF(10.3, 8.6, 3.4, 11.6), 1.2, 1.2)
        painter.drawRoundedRect(QRectF(16.4, 4.4, 3.4, 15.8), 1.2, 1.2)
        painter.setPen(QPen(QColor(color), stroke, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(QPointF(3.2, 20.8), QPointF(21.0, 20.8))
    elif name == "settings":
        painter.drawEllipse(QPointF(12, 12), 3.3, 3.3)
        for index in range(8):
            angle = math.radians(index * 45)
            inner = QPointF(12 + math.cos(angle) * 6.2, 12 + math.sin(angle) * 6.2)
            outer = QPointF(12 + math.cos(angle) * 8.8, 12 + math.sin(angle) * 8.8)
            painter.drawLine(inner, outer)
    elif name == "plus":
        painter.drawLine(QPointF(12, 5.0), QPointF(12, 19.0))
        painter.drawLine(QPointF(5.0, 12), QPointF(19.0, 12))
    elif name == "search":
        painter.drawEllipse(QPointF(10.6, 10.6), 6.3, 6.3)
        painter.drawLine(QPointF(15.3, 15.3), QPointF(20.2, 20.2))
    elif name == "chevron-left":
        path = QPainterPath()
        path.moveTo(14.6, 5.8)
        path.lineTo(8.4, 12.0)
        path.lineTo(14.6, 18.2)
        painter.drawPath(path)
    elif name == "chevron-right":
        path = QPainterPath()
        path.moveTo(9.4, 5.8)
        path.lineTo(15.6, 12.0)
        path.lineTo(9.4, 18.2)
        painter.drawPath(path)
    elif name == "chevron-down":
        path = QPainterPath()
        path.moveTo(5.8, 9.4)
        path.lineTo(12.0, 15.6)
        path.lineTo(18.2, 9.4)
        painter.drawPath(path)
    elif name == "play":
        painter.setBrush(QColor(color))
        painter.setPen(Qt.NoPen)
        painter.drawPolygon(QPolygonF([QPointF(8.0, 5.0), QPointF(19.2, 12.0), QPointF(8.0, 19.0)]))
    elif name == "pause":
        painter.setBrush(QColor(color))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(QRectF(7.6, 5.0, 3.4, 14.0), 1.4, 1.4)
        painter.drawRoundedRect(QRectF(13.0, 5.0, 3.4, 14.0), 1.4, 1.4)
    elif name == "stop":
        painter.setBrush(QColor(color))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(QRectF(7.0, 7.0, 10.0, 10.0), 2.4, 2.4)
    elif name == "edit":
        path = QPainterPath()
        path.moveTo(4.2, 19.8)
        path.lineTo(5.6, 14.9)
        path.lineTo(15.6, 4.9)
        path.lineTo(19.1, 8.4)
        path.lineTo(9.1, 18.4)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawLine(QPointF(13.8, 6.7), QPointF(17.3, 10.2))
        painter.drawLine(QPointF(5.6, 14.9), QPointF(9.1, 18.4))
    elif name == "trash":
        painter.drawLine(QPointF(4.2, 7.0), QPointF(19.8, 7.0))
        path = QPainterPath()
        path.moveTo(9.0, 7.0)
        path.lineTo(9.0, 4.4)
        path.lineTo(15.0, 4.4)
        path.lineTo(15.0, 7.0)
        painter.drawPath(path)
        path = QPainterPath()
        path.moveTo(6.2, 7.0)
        path.lineTo(7.2, 20.0)
        path.lineTo(16.8, 20.0)
        path.lineTo(17.8, 7.0)
        painter.drawPath(path)
        painter.drawLine(QPointF(10.4, 10.4), QPointF(10.6, 16.6))
        painter.drawLine(QPointF(13.6, 10.4), QPointF(13.4, 16.6))
    elif name == "download":
        painter.drawLine(QPointF(12, 3.8), QPointF(12, 15.4))
        path = QPainterPath()
        path.moveTo(7.4, 10.9)
        path.lineTo(12, 15.4)
        path.lineTo(16.6, 10.9)
        painter.drawPath(path)
        painter.drawLine(QPointF(4.6, 20.2), QPointF(19.4, 20.2))
    elif name == "upload":
        painter.drawLine(QPointF(12, 20.2), QPointF(12, 8.6))
        path = QPainterPath()
        path.moveTo(7.4, 13.1)
        path.lineTo(12, 8.6)
        path.lineTo(16.6, 13.1)
        painter.drawPath(path)
        painter.drawLine(QPointF(4.6, 3.8), QPointF(19.4, 3.8))
    elif name == "folder":
        path = QPainterPath()
        path.moveTo(3.4, 18.6)
        path.lineTo(3.4, 6.8)
        path.lineTo(9.4, 6.8)
        path.lineTo(11.4, 9.4)
        path.lineTo(20.6, 9.4)
        path.lineTo(20.6, 18.6)
        path.closeSubpath()
        painter.drawPath(path)
    elif name == "zap":
        painter.setBrush(QColor(color))
        painter.setPen(Qt.NoPen)
        painter.drawPolygon(
            QPolygonF(
                [
                    QPointF(13.4, 2.8),
                    QPointF(5.8, 13.4),
                    QPointF(11.0, 13.4),
                    QPointF(9.6, 21.2),
                    QPointF(18.2, 10.2),
                    QPointF(12.6, 10.2),
                ]
            )
        )
    elif name == "target":
        painter.drawEllipse(QPointF(12, 12), 8.6, 8.6)
        painter.drawEllipse(QPointF(12, 12), 5.0, 5.0)
        painter.setBrush(QColor(color))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(12, 12), 1.8, 1.8)
    elif name == "arrow-up":
        painter.drawLine(QPointF(12, 19.2), QPointF(12, 5.2))
        path = QPainterPath()
        path.moveTo(6.6, 10.6)
        path.lineTo(12, 5.2)
        path.lineTo(17.4, 10.6)
        painter.drawPath(path)
    elif name == "arrow-down":
        painter.drawLine(QPointF(12, 4.8), QPointF(12, 18.8))
        path = QPainterPath()
        path.moveTo(6.6, 13.4)
        path.lineTo(12, 18.8)
        path.lineTo(17.4, 13.4)
        painter.drawPath(path)
    elif name == "x":
        painter.drawLine(QPointF(6.0, 6.0), QPointF(18.0, 18.0))
        painter.drawLine(QPointF(18.0, 6.0), QPointF(6.0, 18.0))
    elif name == "flame":
        path = QPainterPath()
        path.moveTo(12.6, 2.8)
        path.cubicTo(16.8, 7.2, 18.6, 9.8, 18.6, 13.4)
        path.cubicTo(18.6, 17.4, 15.6, 20.6, 12.0, 20.6)
        path.cubicTo(8.4, 20.6, 5.4, 17.4, 5.4, 13.4)
        path.cubicTo(5.4, 10.4, 7.2, 8.2, 9.0, 7.0)
        path.cubicTo(9.0, 10.0, 10.4, 11.4, 11.0, 11.8)
        path.cubicTo(11.2, 8.6, 11.8, 5.4, 12.6, 2.8)
        painter.drawPath(path)
    elif name == "sun":
        painter.drawEllipse(QPointF(12, 12), 4.2, 4.2)
        for index in range(8):
            angle = math.radians(index * 45)
            painter.drawLine(
                QPointF(12 + math.cos(angle) * 6.6, 12 + math.sin(angle) * 6.6),
                QPointF(12 + math.cos(angle) * 8.8, 12 + math.sin(angle) * 8.8),
            )
    elif name == "bell":
        path = QPainterPath()
        path.moveTo(5.6, 16.8)
        path.cubicTo(6.6, 15.4, 7.0, 13.8, 7.0, 11.4)
        path.cubicTo(7.0, 8.2, 9.2, 5.6, 12.0, 5.6)
        path.cubicTo(14.8, 5.6, 17.0, 8.2, 17.0, 11.4)
        path.cubicTo(17.0, 13.8, 17.4, 15.4, 18.4, 16.8)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawLine(QPointF(4.8, 16.8), QPointF(19.2, 16.8))
        painter.drawArc(QRectF(9.6, 16.4, 4.8, 4.4), 200 * 16, 140 * 16)
    elif name == "undo":
        path = QPainterPath()
        path.moveTo(5.2, 12.4)
        path.lineTo(5.2, 6.4)
        path.moveTo(5.2, 12.4)
        path.lineTo(11.2, 12.4)
        painter.drawPath(path)
        painter.drawArc(QRectF(5.0, 6.2, 14.0, 12.4), 30 * 16, 210 * 16)
    elif name == "star":
        path = QPainterPath()
        path.moveTo(12.0, 3.8)
        path.lineTo(14.12, 9.09)
        path.lineTo(19.8, 9.5)
        path.lineTo(15.42, 13.11)
        path.lineTo(16.8, 18.7)
        path.lineTo(12.0, 15.6)
        path.lineTo(7.2, 18.7)
        path.lineTo(8.58, 13.11)
        path.lineTo(4.2, 9.5)
        path.lineTo(9.88, 9.09)
        path.closeSubpath()
        painter.drawPath(path)
    elif name == "inbox":
        painter.drawRoundedRect(QRectF(3.6, 5.0, 16.8, 14.0), 2.4, 2.4)
        painter.drawLine(QPointF(3.6, 13.2), QPointF(8.6, 13.2))
        painter.drawLine(QPointF(15.4, 13.2), QPointF(20.4, 13.2))
        painter.drawLine(QPointF(8.6, 13.2), QPointF(9.8, 15.4))
        painter.drawLine(QPointF(15.4, 13.2), QPointF(14.2, 15.4))
        painter.drawLine(QPointF(9.8, 15.4), QPointF(14.2, 15.4))
    else:
        painter.drawEllipse(QPointF(12, 12), 7.0, 7.0)
    painter.restore()


@lru_cache(maxsize=256)
def _icon_pixmap_cached(name: str, color: str, size: int, stroke: float) -> QPixmap:
    """按 2 倍分辨率渲染并缓存；日历一次刷新会用到上百次。"""
    dpr = 2
    pixmap = QPixmap(int(size * dpr), int(size * dpr))
    pixmap.fill(Qt.transparent)
    pixmap.setDevicePixelRatio(dpr)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    paint_icon(painter, QRectF(0, 0, size, size), name, color, stroke)
    painter.end()
    return pixmap


def icon_pixmap(name: str, color: str, size: int = 20, stroke: float = 1.9) -> QPixmap:
    return _icon_pixmap_cached(name, color, size, stroke)


def make_icon(name: str, color: str = theme.TEXT_SECONDARY, size: int = 20) -> QIcon:
    return QIcon(icon_pixmap(name, color, size))


def dot_pixmap(color: str, size: int = 12) -> QPixmap:
    dpr = 2
    pixmap = QPixmap(size * dpr, size * dpr)
    pixmap.fill(Qt.transparent)
    pixmap.setDevicePixelRatio(dpr)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(color))
    painter.drawEllipse(QRectF(1, 1, size - 2, size - 2))
    painter.end()
    return pixmap


def make_logo(size: int = 40) -> QPixmap:
    """侧边栏品牌标记：渐变圆角方块 + 白色轨迹线（高 DPI 渲染）。"""
    return _logo_pixmap(size, dpr=2)


def _logo_pixmap(size: int, dpr: int) -> QPixmap:
    """按给定设备像素比绘制品牌标记。"""
    pixmap = QPixmap(size * dpr, size * dpr)
    pixmap.fill(Qt.transparent)
    pixmap.setDevicePixelRatio(dpr)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    rect = QRectF(0.5, 0.5, size - 1, size - 1)
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    gradient.setColorAt(0, QColor("#5C8BFF"))
    gradient.setColorAt(1, QColor("#7C5CFC"))
    painter.setPen(Qt.NoPen)
    painter.setBrush(gradient)
    painter.drawRoundedRect(rect, size * 0.3, size * 0.3)

    painter.setPen(QPen(QColor("#FFFFFF"), max(1.6, size * 0.055), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    path = QPainterPath()
    path.moveTo(size * 0.24, size * 0.62)
    path.lineTo(size * 0.40, size * 0.40)
    path.lineTo(size * 0.54, size * 0.58)
    path.lineTo(size * 0.76, size * 0.30)
    painter.drawPath(path)
    painter.setBrush(QColor("#FFFFFF"))
    painter.setPen(Qt.NoPen)
    painter.drawEllipse(QPointF(size * 0.76, size * 0.30), size * 0.055, size * 0.055)
    painter.end()
    return pixmap


def make_tray_icon() -> QIcon:
    """系统托盘图标：多尺寸、按物理像素绘制（Windows 托盘不做高 DPI 缩放）。"""
    icon = QIcon()
    for size in (16, 24, 32, 48, 64):
        icon.addPixmap(_logo_pixmap(size, dpr=1))
    return icon

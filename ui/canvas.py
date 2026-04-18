# ui/canvas.py - Premium Interactive Canvas with Pan, Zoom, Resize, Snap
from PyQt6.QtWidgets import QWidget, QMenu, QToolBar, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QToolButton, QSizePolicy
from PyQt6.QtCore import Qt, QRect, QRectF, QPoint, QPointF, pyqtSignal, QTimer, QPropertyAnimation, QEasingCurve
from PyQt6.QtGui import (QPainter, QColor, QPen, QBrush, QPixmap, QImage, QFont,
                          QLinearGradient, QRadialGradient, QPainterPath, QCursor,
                          QKeySequence, QTransform, QFontMetrics)
import cv2
import numpy as np
from typing import Optional
import math

from core.project import Project, Scene, OverlayObject
from core.renderer import VideoRenderer


# ─────────────────────────────────────────────────────────────
#  Handle zones for selection box
# ─────────────────────────────────────────────────────────────
HANDLE_NONE   = 0
HANDLE_TL     = 1   # top-left
HANDLE_TC     = 2   # top-center
HANDLE_TR     = 3   # top-right
HANDLE_ML     = 4   # mid-left
HANDLE_MR     = 5   # mid-right
HANDLE_BL     = 6   # bottom-left
HANDLE_BC     = 7   # bottom-center
HANDLE_BR     = 8   # bottom-right
HANDLE_ROTATE = 9   # rotation knob
HANDLE_MOVE   = 10  # inside box (move)

CURSORS = {
    HANDLE_TL:     Qt.CursorShape.SizeFDiagCursor,
    HANDLE_TR:     Qt.CursorShape.SizeBDiagCursor,
    HANDLE_BL:     Qt.CursorShape.SizeBDiagCursor,
    HANDLE_BR:     Qt.CursorShape.SizeFDiagCursor,
    HANDLE_TC:     Qt.CursorShape.SizeVerCursor,
    HANDLE_BC:     Qt.CursorShape.SizeVerCursor,
    HANDLE_ML:     Qt.CursorShape.SizeHorCursor,
    HANDLE_MR:     Qt.CursorShape.SizeHorCursor,
    HANDLE_ROTATE: Qt.CursorShape.CrossCursor,
    HANDLE_MOVE:   Qt.CursorShape.SizeAllCursor,
}

HANDLE_SIZE = 9


# ─────────────────────────────────────────────────────────────
#  Canvas toolbar (overlaid on the canvas view)
# ─────────────────────────────────────────────────────────────
class CanvasToolBar(QWidget):
    """Floating toolbar shown above canvas."""

    zoom_in_clicked  = pyqtSignal()
    zoom_out_clicked = pyqtSignal()
    zoom_fit_clicked = pyqtSignal()
    zoom_100_clicked = pyqtSignal()
    pan_toggled      = pyqtSignal(bool)
    grid_toggled     = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet("background: transparent;")

        self._pan_active  = False
        self._grid_active = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(4)

        bg = "background: rgba(13,17,23,0.88); border: 1px solid #30363d; border-radius: 8px;"

        def btn(text, tip, checkable=False):
            b = QToolButton()
            b.setText(text)
            b.setToolTip(tip)
            b.setFixedSize(30, 28)
            b.setStyleSheet(
                f"QToolButton {{ {bg} color: #c9d1d9; font-size: 12px; border-radius: 6px; }}"
                f"QToolButton:hover {{ background: rgba(59,130,246,0.25); color: #60a5fa; border: 1px solid #3b82f6; }}"
                f"QToolButton:checked {{ background: rgba(59,130,246,0.4); color: #60a5fa; border: 1px solid #3b82f6; }}"
            )
            if checkable:
                b.setCheckable(True)
            return b

        self.pan_btn  = btn("✋", "Pan mode (hold Space)", checkable=True)
        self.grid_btn = btn("⊞",  "Toggle grid",           checkable=True)
        self.zi_btn   = btn("⊕",  "Zoom in (+)")
        self.zo_btn   = btn("⊖",  "Zoom out (-)")
        self.fit_btn  = btn("⊡",  "Fit to window (Ctrl+0)")
        self.h100_btn = btn("1:1", "100% zoom")
        self.zoom_lbl = QLabel("100%")
        self.zoom_lbl.setStyleSheet(
            f"{bg} color: #8b949e; font-size: 10px; font-weight: 600; "
            f"padding: 3px 8px; border-radius: 6px; min-width: 40px;"
        )
        self.zoom_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        for w in [self.pan_btn, self.grid_btn, self.zi_btn, self.zo_btn,
                  self.fit_btn, self.h100_btn, self.zoom_lbl]:
            layout.addWidget(w)

        self.pan_btn.clicked.connect(lambda c: self.pan_toggled.emit(c))
        self.grid_btn.clicked.connect(lambda c: self.grid_toggled.emit(c))
        self.zi_btn.clicked.connect(self.zoom_in_clicked)
        self.zo_btn.clicked.connect(self.zoom_out_clicked)
        self.fit_btn.clicked.connect(self.zoom_fit_clicked)
        self.h100_btn.clicked.connect(self.zoom_100_clicked)

    def set_zoom(self, zoom: float):
        self.zoom_lbl.setText(f"{int(zoom*100)}%")


# ─────────────────────────────────────────────────────────────
#  Main Canvas Widget
# ─────────────────────────────────────────────────────────────
class Canvas(QWidget):
    """Premium interactive canvas: pan, zoom, object manipulation, resize, rotate."""

    object_selected = pyqtSignal(object)
    object_moved    = pyqtSignal(object, float, float)
    object_resized  = pyqtSignal(object)

    def __init__(self, project: Project):
        super().__init__()
        self.project = project
        self.current_scene: Optional[Scene]        = None
        self.current_time  = 0.0
        self.zoom_level    = 1.0
        self._pan_offset   = QPointF(0, 0)

        self.selected_object: Optional[OverlayObject] = None
        self._drag_mode    = HANDLE_NONE
        self._drag_start   = QPointF()
        self._obj_rect_start: Optional[QRectF] = None  # project-space rect at drag start

        self._pan_mode     = False   # from toolbar toggle
        self._panning      = False   # while space held / middle btn / toolbar pan
        self._pan_anchor   = QPointF()
        self._pan_start    = QPointF()

        self._show_grid    = False
        self._show_safe    = True

        self.renderer      = VideoRenderer(project)
        self.current_frame: Optional[np.ndarray] = None

        self.setMinimumSize(640, 360)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAcceptDrops(True)

        # Overlay toolbar
        self.toolbar = CanvasToolBar(self)
        self.toolbar.zoom_in_clicked.connect(self.zoom_in)
        self.toolbar.zoom_out_clicked.connect(self.zoom_out)
        self.toolbar.zoom_fit_clicked.connect(self.zoom_fit)
        self.toolbar.zoom_100_clicked.connect(self.zoom_100)
        self.toolbar.pan_toggled.connect(self._on_pan_toggle)
        self.toolbar.grid_toggled.connect(self._on_grid_toggle)

        self.render_at_time(0)

    # ── Toolbar positioning ────────────────────────────────────
    def resizeEvent(self, event):
        self.toolbar.move(self.width() // 2 - self.toolbar.sizeHint().width() // 2, 8)
        super().resizeEvent(event)

    # ── Project ────────────────────────────────────────────────
    def set_project(self, project: Project):
        self.project  = project
        self.renderer = VideoRenderer(project)
        self.render_at_time(0)

    def set_current_scene(self, scene: Scene):
        self.current_scene = scene
        self.render_at_time(self.current_time)

    # ── Rendering ──────────────────────────────────────────────
    def render_at_time(self, time: float):
        self.current_time = time
        scene = self.project.get_scene_at_time(time)
        if scene:
            self.current_scene = scene
            local = time - scene.start_time
            self.current_frame = self.renderer.render_scene_frame(scene, local)
        else:
            self.current_frame = np.zeros(
                (self.project.settings.height, self.project.settings.width, 3),
                dtype=np.uint8
            )
        self.update()

    def update_aspect_ratio(self):
        self.render_at_time(self.current_time)

    # ── Zoom helpers ───────────────────────────────────────────
    def zoom_in(self):
        self._zoom_to(min(self.zoom_level * 1.25, 8.0))

    def zoom_out(self):
        self._zoom_to(max(self.zoom_level / 1.25, 0.05))

    def zoom_fit(self):
        fw = self.project.settings.width
        fh = self.project.settings.height
        aw = self.width()  - 40
        ah = self.height() - 40
        scale = min(aw / fw, ah / fh)
        self._zoom_to(scale)
        self._pan_offset = QPointF(0, 0)

    def zoom_100(self):
        self._zoom_to(1.0)

    def _zoom_to(self, z: float):
        self.zoom_level = z
        self.toolbar.set_zoom(z)
        self.update()

    def _on_pan_toggle(self, on: bool):
        self._pan_mode = on
        self.setCursor(Qt.CursorShape.OpenHandCursor if on else Qt.CursorShape.ArrowCursor)

    def _on_grid_toggle(self, on: bool):
        self._show_grid = on
        self.update()

    # ── Display rect ───────────────────────────────────────────
    def get_display_rect(self) -> QRect:
        fw = self.project.settings.width
        fh = self.project.settings.height
        sw = int(fw * self.zoom_level)
        sh = int(fh * self.zoom_level)
        cx = (self.width()  - sw) // 2 + int(self._pan_offset.x())
        cy = (self.height() - sh) // 2 + int(self._pan_offset.y())
        return QRect(cx, cy, sw, sh)

    # ── Coordinate conversions ─────────────────────────────────
    def project_to_screen(self, obj: OverlayObject, dr: QRect) -> QRect:
        sx = dr.width()  / self.project.settings.width
        sy = dr.height() / self.project.settings.height
        return QRect(
            int(dr.left() + obj.x * sx),
            int(dr.top()  + obj.y * sy),
            max(int(obj.width  * sx), 4),
            max(int(obj.height * sy), 4)
        )

    def screen_to_project(self, sp: QPointF, dr: QRect):
        sx = self.project.settings.width  / dr.width()
        sy = self.project.settings.height / dr.height()
        return ((sp.x() - dr.left()) * sx,
                (sp.y() - dr.top())  * sy)

    def screen_rect_to_project(self, sr: QRectF, dr: QRect) -> tuple:
        sx = self.project.settings.width  / dr.width()
        sy = self.project.settings.height / dr.height()
        return (
            (sr.left() - dr.left())   * sx,
            (sr.top()  - dr.top())    * sy,
            sr.width()  * sx,
            sr.height() * sy
        )

    # ── Paint ──────────────────────────────────────────────────
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        # ── Background ──────────────────────────────────────────
        grad = QLinearGradient(0, 0, 0, self.height())
        grad.setColorAt(0, QColor(10, 12, 18))
        grad.setColorAt(1, QColor(14, 16, 24))
        p.fillRect(self.rect(), grad)

        if self.current_frame is None:
            return

        dr = self.get_display_rect()

        # ── Checkerboard behind video ───────────────────────────
        self._draw_checkerboard(p, dr)

        # ── Shadow for video frame ──────────────────────────────
        shadow_rect = dr.adjusted(-8, -8, 8, 8)
        c = QPointF(dr.center())
        shadow_grad = QRadialGradient(c, max(dr.width(), dr.height()) * 0.75)
        shadow_grad.setColorAt(0,   QColor(0, 0, 0, 60))
        shadow_grad.setColorAt(0.6, QColor(0, 0, 0, 30))
        shadow_grad.setColorAt(1,   QColor(0, 0, 0, 0))
        p.fillRect(shadow_rect, shadow_grad)

        # ── Video frame ─────────────────────────────────────────
        frame_rgb     = cv2.cvtColor(self.current_frame, cv2.COLOR_BGR2RGB)
        h, w, ch      = frame_rgb.shape
        bpl           = ch * w
        qi            = QImage(frame_rgb.data, w, h, bpl, QImage.Format.Format_RGB888)
        pixmap        = QPixmap.fromImage(qi)
        p.drawPixmap(dr, pixmap)

        # ── Aspect ratio border ─────────────────────────────────
        p.setPen(QPen(QColor(40, 50, 70), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(dr)

        # ── Safe-area guides ─────────────────────────────────────
        if self._show_safe:
            self._draw_safe_areas(p, dr)

        # ── Grid ────────────────────────────────────────────────
        if self._show_grid:
            self._draw_grid(p, dr)

        # ── Object handles ──────────────────────────────────────
        if self.current_scene:
            self._draw_objects(p, dr)

    def _draw_checkerboard(self, p: QPainter, dr: QRect):
        sz  = max(8, int(10 * self.zoom_level))
        c1  = QColor(80, 85, 94)
        c2  = QColor(100, 106, 116)
        clip = dr.intersected(self.rect())
        p.setClipRect(clip)
        for y in range(clip.top(), clip.bottom(), sz):
            for x in range(clip.left(), clip.right(), sz):
                col = c1 if ((x - dr.left()) // sz + (y - dr.top()) // sz) % 2 == 0 else c2
                p.fillRect(x, y, sz, sz, col)
        p.setClipping(False)

    def _draw_safe_areas(self, p: QPainter, dr: QRect):
        p.setPen(QPen(QColor(255, 220, 50, 40), 1, Qt.PenStyle.DashLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        m = 0.10
        sw = int(dr.width()  * m)
        sh = int(dr.height() * m)
        p.drawRect(dr.adjusted(sw, sh, -sw, -sh))
        # center cross
        cx, cy = dr.center().x(), dr.center().y()
        p.setPen(QPen(QColor(255, 220, 50, 25), 1, Qt.PenStyle.DotLine))
        p.drawLine(cx, dr.top(), cx, dr.bottom())
        p.drawLine(dr.left(), cy, dr.right(), cy)

    def _draw_grid(self, p: QPainter, dr: QRect):
        cols, rows = 8, 4
        p.setPen(QPen(QColor(255, 255, 255, 18), 1))
        for c in range(1, cols):
            x = dr.left() + c * dr.width() // cols
            p.drawLine(x, dr.top(), x, dr.bottom())
        for r in range(1, rows):
            y = dr.top() + r * dr.height() // rows
            p.drawLine(dr.left(), y, dr.right(), y)

    def _draw_objects(self, p: QPainter, dr: QRect):
        local = self.current_time - self.current_scene.start_time
        for obj in self.current_scene.overlay_objects:
            if not (obj.start_time <= local < obj.start_time + obj.duration):
                continue
            sr = self.project_to_screen(obj, dr)
            is_sel = (obj == self.selected_object)

            # Hover / selected glow
            if is_sel:
                glow = QPainterPath()
                glow.addRoundedRect(sr.adjusted(-4,-4,4,4).x(),
                                    sr.adjusted(-4,-4,4,4).y(),
                                    sr.adjusted(-4,-4,4,4).width(),
                                    sr.adjusted(-4,-4,4,4).height(), 4, 4)
                p.fillPath(glow, QColor(59, 130, 246, 25))
                pen = QPen(QColor(59, 130, 246), 1.5)
            else:
                pen = QPen(QColor(180, 190, 210, 80), 1, Qt.PenStyle.DashLine)

            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(sr)

            # Object type label
            if not is_sel and sr.width() > 40:
                p.setPen(QColor(200, 210, 230, 120))
                p.setFont(QFont('Arial', 8))
                p.drawText(sr.adjusted(3, 2, 0, 0), Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft,
                           obj.type.upper())

            if is_sel:
                self._draw_handles(p, QRectF(sr))

    def _handle_points(self, r: QRectF) -> dict:
        cx, cy = r.center().x(), r.center().y()
        return {
            HANDLE_TL:     QPointF(r.left(),   r.top()),
            HANDLE_TC:     QPointF(cx,          r.top()),
            HANDLE_TR:     QPointF(r.right(),   r.top()),
            HANDLE_ML:     QPointF(r.left(),    cy),
            HANDLE_MR:     QPointF(r.right(),   cy),
            HANDLE_BL:     QPointF(r.left(),    r.bottom()),
            HANDLE_BC:     QPointF(cx,           r.bottom()),
            HANDLE_BR:     QPointF(r.right(),   r.bottom()),
            HANDLE_ROTATE: QPointF(cx,           r.top() - 24),
        }

    def _draw_handles(self, p: QPainter, r: QRectF):
        # Rotation arm
        cx = r.center().x()
        p.setPen(QPen(QColor(59, 130, 246, 160), 1))
        p.drawLine(QPointF(cx, r.top()), QPointF(cx, r.top() - 24))

        pts = self._handle_points(r)
        for hid, pt in pts.items():
            if hid == HANDLE_ROTATE:
                # circle knob
                p.setBrush(QBrush(QColor(59, 130, 246)))
                p.setPen(QPen(QColor(255, 255, 255), 1.5))
                p.drawEllipse(pt, 6, 6)
                p.setPen(QColor(255, 255, 255))
                p.setFont(QFont('Arial', 7))
                p.drawText(QRect(int(pt.x()-5), int(pt.y()-5), 10, 10),
                           Qt.AlignmentFlag.AlignCenter, "↺")
            else:
                # square handle
                p.setBrush(QBrush(QColor(255, 255, 255)))
                p.setPen(QPen(QColor(59, 130, 246), 1.5))
                hs = HANDLE_SIZE
                p.drawRect(QRectF(pt.x() - hs/2, pt.y() - hs/2, hs, hs))

    # ── Hit testing ────────────────────────────────────────────
    def _hit_handle(self, pos: QPointF) -> int:
        if not self.selected_object:
            return HANDLE_NONE
        dr  = self.get_display_rect()
        sr  = QRectF(self.project_to_screen(self.selected_object, dr))
        pts = self._handle_points(sr)
        thresh = HANDLE_SIZE + 4
        for hid, pt in pts.items():
            if (pos - pt).manhattanLength() < thresh:
                return hid
        if sr.contains(pos):
            return HANDLE_MOVE
        return HANDLE_NONE

    def get_object_at_pos(self, pos: QPointF) -> Optional[OverlayObject]:
        if not self.current_scene:
            return None
        dr    = self.get_display_rect()
        local = self.current_time - self.current_scene.start_time
        for obj in reversed(self.current_scene.overlay_objects):
            if obj.start_time <= local < obj.start_time + obj.duration:
                sr = QRectF(self.project_to_screen(obj, dr))
                if sr.contains(pos):
                    return obj
        return None

    # ── Mouse events ───────────────────────────────────────────
    def mousePressEvent(self, event):
        pos = QPointF(event.pos())

        if event.button() == Qt.MouseButton.MiddleButton or self._pan_mode:
            self._panning   = True
            self._pan_anchor = pos - self._pan_offset
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return

        if event.button() == Qt.MouseButton.RightButton:
            self._show_context_menu(event.pos())
            return

        if event.button() == Qt.MouseButton.LeftButton:
            hid = self._hit_handle(pos)

            if hid != HANDLE_NONE and self.selected_object:
                self._drag_mode = hid
                self._drag_start = pos
                dr = self.get_display_rect()
                sr = QRectF(self.project_to_screen(self.selected_object, dr))
                self._obj_rect_start = sr
                self.setCursor(CURSORS.get(hid, Qt.CursorShape.SizeAllCursor))
                return

            obj = self.get_object_at_pos(pos)
            if obj:
                self.selected_object = obj
                self.object_selected.emit(obj)
                self._drag_mode  = HANDLE_MOVE
                self._drag_start = pos
                dr  = self.get_display_rect()
                sr  = QRectF(self.project_to_screen(obj, dr))
                self._obj_rect_start = sr
                self.setCursor(Qt.CursorShape.SizeAllCursor)
                self.update()
            else:
                self.selected_object = None
                self.object_selected.emit(None)
                self._drag_mode = HANDLE_NONE
                self.update()

    def mouseMoveEvent(self, event):
        pos = QPointF(event.pos())

        if self._panning:
            self._pan_offset = pos - self._pan_anchor
            self.update()
            return

        if self._drag_mode == HANDLE_NONE:
            # Update cursor based on hover
            hid = self._hit_handle(pos)
            if hid != HANDLE_NONE:
                self.setCursor(CURSORS.get(hid, Qt.CursorShape.ArrowCursor))
            elif self.get_object_at_pos(pos):
                self.setCursor(Qt.CursorShape.SizeAllCursor)
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)
            return

        if not self.selected_object or self._obj_rect_start is None:
            return

        delta = pos - self._drag_start
        dr    = self.get_display_rect()
        sr    = QRectF(self._obj_rect_start)
        obj   = self.selected_object

        pw = self.project.settings.width
        ph = self.project.settings.height
        sx = pw / dr.width()
        sy = ph / dr.height()

        def clamp(val, lo, hi): return max(lo, min(val, hi))
        MIN_SIZE = 20  # screen pixels

        if self._drag_mode == HANDLE_MOVE:
            new_sr = sr.translated(delta)
            # clamp within canvas
            if new_sr.left() < dr.left():
                new_sr.moveLeft(dr.left())
            if new_sr.top()  < dr.top():
                new_sr.moveTop(dr.top())
            if new_sr.right()  > dr.right():
                new_sr.moveRight(dr.right())
            if new_sr.bottom() > dr.bottom():
                new_sr.moveBottom(dr.bottom())
            x, y, w, h = self.screen_rect_to_project(new_sr, dr)
            obj.x, obj.y = x, y

        elif self._drag_mode == HANDLE_BR:
            new_r = sr.right()   + delta.x()
            new_b = sr.bottom()  + delta.y()
            new_r = clamp(new_r, sr.left() + MIN_SIZE, dr.right())
            new_b = clamp(new_b, sr.top()  + MIN_SIZE, dr.bottom())
            new_sr = QRectF(sr.left(), sr.top(), new_r - sr.left(), new_b - sr.top())
            x, y, w, h = self.screen_rect_to_project(new_sr, dr)
            obj.x, obj.y, obj.width, obj.height = x, y, w, h

        elif self._drag_mode == HANDLE_TL:
            new_l = clamp(sr.left()  + delta.x(), dr.left(), sr.right() - MIN_SIZE)
            new_t = clamp(sr.top()   + delta.y(), dr.top(),  sr.bottom()- MIN_SIZE)
            new_sr = QRectF(new_l, new_t, sr.right() - new_l, sr.bottom() - new_t)
            x, y, w, h = self.screen_rect_to_project(new_sr, dr)
            obj.x, obj.y, obj.width, obj.height = x, y, w, h

        elif self._drag_mode == HANDLE_TR:
            new_r = clamp(sr.right()  + delta.x(), sr.left() + MIN_SIZE, dr.right())
            new_t = clamp(sr.top()    + delta.y(), dr.top(),  sr.bottom()- MIN_SIZE)
            new_sr = QRectF(sr.left(), new_t, new_r - sr.left(), sr.bottom() - new_t)
            x, y, w, h = self.screen_rect_to_project(new_sr, dr)
            obj.x, obj.y, obj.width, obj.height = x, y, w, h

        elif self._drag_mode == HANDLE_BL:
            new_l = clamp(sr.left()   + delta.x(), dr.left(), sr.right() - MIN_SIZE)
            new_b = clamp(sr.bottom() + delta.y(), sr.top() + MIN_SIZE, dr.bottom())
            new_sr = QRectF(new_l, sr.top(), sr.right() - new_l, new_b - sr.top())
            x, y, w, h = self.screen_rect_to_project(new_sr, dr)
            obj.x, obj.y, obj.width, obj.height = x, y, w, h

        elif self._drag_mode == HANDLE_TC:
            new_t = clamp(sr.top() + delta.y(), dr.top(), sr.bottom() - MIN_SIZE)
            new_sr = QRectF(sr.left(), new_t, sr.width(), sr.bottom() - new_t)
            x, y, w, h = self.screen_rect_to_project(new_sr, dr)
            obj.x, obj.y, obj.width, obj.height = x, y, w, h

        elif self._drag_mode == HANDLE_BC:
            new_b = clamp(sr.bottom() + delta.y(), sr.top() + MIN_SIZE, dr.bottom())
            new_sr = QRectF(sr.left(), sr.top(), sr.width(), new_b - sr.top())
            x, y, w, h = self.screen_rect_to_project(new_sr, dr)
            obj.x, obj.y, obj.width, obj.height = x, y, w, h

        elif self._drag_mode == HANDLE_ML:
            new_l = clamp(sr.left() + delta.x(), dr.left(), sr.right() - MIN_SIZE)
            new_sr = QRectF(new_l, sr.top(), sr.right() - new_l, sr.height())
            x, y, w, h = self.screen_rect_to_project(new_sr, dr)
            obj.x, obj.y, obj.width, obj.height = x, y, w, h

        elif self._drag_mode == HANDLE_MR:
            new_r = clamp(sr.right() + delta.x(), sr.left() + MIN_SIZE, dr.right())
            new_sr = QRectF(sr.left(), sr.top(), new_r - sr.left(), sr.height())
            x, y, w, h = self.screen_rect_to_project(new_sr, dr)
            obj.x, obj.y, obj.width, obj.height = x, y, w, h

        elif self._drag_mode == HANDLE_ROTATE:
            # Compute angle
            cx = self._obj_rect_start.center().x()
            cy = self._obj_rect_start.center().y()
            angle = math.degrees(math.atan2(pos.y() - cy, pos.x() - cx)) + 90
            obj.rotation = round(angle, 1)

        self.object_moved.emit(obj, obj.x, obj.y)
        self.render_at_time(self.current_time)

    def mouseReleaseEvent(self, event):
        if self._panning:
            self._panning = False
            self.setCursor(Qt.CursorShape.OpenHandCursor if self._pan_mode
                           else Qt.CursorShape.ArrowCursor)
        if self._drag_mode != HANDLE_NONE:
            if self.selected_object:
                self.object_resized.emit(self.selected_object)
            self._drag_mode = HANDLE_NONE
            self._obj_rect_start = None
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def mouseDoubleClickEvent(self, event):
        if self.selected_object and self.selected_object.type == 'text':
            from PyQt6.QtWidgets import QInputDialog
            txt, ok = QInputDialog.getText(
                self, "Edit Text", "Text:",
                text=self.selected_object.properties.get('text', '')
            )
            if ok:
                self.selected_object.properties['text'] = txt
                self.render_at_time(self.current_time)

    def keyPressEvent(self, event):
        """Space = pan; arrow nudge; Delete = remove."""
        if event.key() == Qt.Key.Key_Space:
            self._pan_mode = True
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        elif event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            if self.selected_object and self.current_scene:
                self.current_scene.remove_overlay(self.selected_object.id)
                self.selected_object = None
                self.object_selected.emit(None)
                self.render_at_time(self.current_time)
        elif self.selected_object and event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right,
                                                       Qt.Key.Key_Up, Qt.Key.Key_Down):
            step = 1.0
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                step = 10.0
            if event.key() == Qt.Key.Key_Left:  self.selected_object.x -= step
            if event.key() == Qt.Key.Key_Right: self.selected_object.x += step
            if event.key() == Qt.Key.Key_Up:    self.selected_object.y -= step
            if event.key() == Qt.Key.Key_Down:  self.selected_object.y += step
            self.render_at_time(self.current_time)
        elif event.key() == Qt.Key.Key_Plus or event.key() == Qt.Key.Key_Equal:
            self.zoom_in()
        elif event.key() == Qt.Key.Key_Minus:
            self.zoom_out()
        else:
            super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if event.key() == Qt.Key.Key_Space and not self.toolbar.pan_btn.isChecked():
            self._pan_mode = False
            self.setCursor(Qt.CursorShape.ArrowCursor)
        super().keyReleaseEvent(event)

    def wheelEvent(self, event):
        """Ctrl+scroll → zoom; plain scroll → vertical pan."""
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            factor = 1.12 if event.angleDelta().y() > 0 else 1/1.12
            self._zoom_to(max(0.05, min(self.zoom_level * factor, 8.0)))
        else:
            self._pan_offset.setY(self._pan_offset.y() + event.angleDelta().y() * 0.3)
            self.update()

    # ── Drop from media library ────────────────────────────────
    def dragEnterEvent(self, event):
        if event.mimeData().hasText() or event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        if event.mimeData().hasText():
            path = event.mimeData().text()
        elif event.mimeData().hasUrls():
            path = event.mimeData().urls()[0].toLocalFile()
        else:
            return
        # Signal to main window (let it handle scene media assignment)
        # We drop to the current scene
        from PyQt6.QtCore import QCoreApplication
        # Emit through canvas — main window will listen
        # For now, assign to current scene
        if self.current_scene:
            ext = path.split('.')[-1].lower()
            if ext in ('mp4','mov','avi','mkv','webm'):
                self.current_scene.media_type = 'video'
            elif ext in ('jpg','jpeg','png','gif','bmp'):
                self.current_scene.media_type = 'image'
            self.current_scene.media_path = path
            self.render_at_time(self.current_time)

    # ── Context menu ───────────────────────────────────────────
    def _show_context_menu(self, pos: QPoint):
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu { background: #161b22; border: 1px solid #30363d; border-radius: 8px; padding: 4px; }"
            "QMenu::item { padding: 7px 20px; border-radius: 5px; color: #c9d1d9; }"
            "QMenu::item:selected { background: #3b82f6; color: white; }"
        )
        obj = self.get_object_at_pos(QPointF(pos))
        if obj:
            menu.addAction("✏  Edit Text",       lambda: self._edit_text(obj)).setEnabled(obj.type=='text')
            menu.addSeparator()
            menu.addAction("⊕  Duplicate",       lambda: self._duplicate_object(obj))
            menu.addAction("🗑  Delete",          lambda: self._delete_object(obj))
            menu.addSeparator()
            menu.addAction("⬆  Bring to Front",  lambda: self._bring_to_front(obj))
            menu.addAction("⬇  Send to Back",    lambda: self._send_to_back(obj))
        else:
            menu.addAction("✦  Add Text",   lambda: self._add_text_at(QPointF(pos)))
            menu.addAction("▪  Add Shape",  lambda: self._add_shape_at(QPointF(pos)))
            menu.addSeparator()
            menu.addAction("⊡  Zoom Fit",   self.zoom_fit)
            menu.addAction("1:1 Zoom 100%", self.zoom_100)
            menu.addSeparator()
            fit_lbl = "✓ " if self._show_safe else "  "
            menu.addAction(f"{fit_lbl}Safe Areas",  self._toggle_safe)
            grid_lbl = "✓ " if self._show_grid else "  "
            menu.addAction(f"{grid_lbl}Show Grid", lambda: self._on_grid_toggle(not self._show_grid))
        menu.exec(self.mapToGlobal(pos))

    def _toggle_safe(self):
        self._show_safe = not self._show_safe
        self.update()

    def _delete_object(self, obj):
        if self.current_scene:
            self.current_scene.remove_overlay(obj.id)
            if self.selected_object == obj:
                self.selected_object = None
                self.object_selected.emit(None)
            self.render_at_time(self.current_time)

    def _duplicate_object(self, obj):
        import uuid
        from copy import deepcopy
        if self.current_scene:
            n = deepcopy(obj)
            n.id = str(uuid.uuid4())
            n.x += 20; n.y += 20
            self.current_scene.add_overlay(n)
            self.render_at_time(self.current_time)

    def _bring_to_front(self, obj):
        if self.current_scene:
            mx = max(o.z_index for o in self.current_scene.overlay_objects)
            obj.z_index = mx + 1
            self.current_scene.overlay_objects.sort(key=lambda x: x.z_index)
            self.render_at_time(self.current_time)

    def _send_to_back(self, obj):
        if self.current_scene:
            mn = min(o.z_index for o in self.current_scene.overlay_objects)
            obj.z_index = mn - 1
            self.current_scene.overlay_objects.sort(key=lambda x: x.z_index)
            self.render_at_time(self.current_time)

    def _edit_text(self, obj):
        from PyQt6.QtWidgets import QInputDialog
        txt, ok = QInputDialog.getText(self, "Edit Text", "Text:",
                                       text=obj.properties.get('text',''))
        if ok:
            obj.properties['text'] = txt
            self.render_at_time(self.current_time)

    def _make_overlay(self, pos: QPointF, typ: str, props: dict) -> OverlayObject:
        import uuid
        from core.project import OverlayObject as OO
        dr = self.get_display_rect()
        x, y = self.screen_to_project(pos, dr)
        scene = self.current_scene
        return OO(
            id=str(uuid.uuid4()), type=typ,
            start_time=0, duration=scene.duration if scene else 5.0,
            x=max(0,x), y=max(0,y),
            width=400 if typ=='text' else 200,
            height=100 if typ=='text' else 200,
            z_index=len(scene.overlay_objects) if scene else 0,
            properties=props
        )

    def _add_text_at(self, pos: QPointF):
        if not self.current_scene: return
        obj = self._make_overlay(pos, 'text',
            {'text':'New Text','font_size':48,'color':'#FFFFFF'})
        self.current_scene.add_overlay(obj)
        self.selected_object = obj
        self.object_selected.emit(obj)
        self.render_at_time(self.current_time)

    def _add_shape_at(self, pos: QPointF):
        if not self.current_scene: return
        obj = self._make_overlay(pos, 'shape',
            {'shape':'rectangle','fill_color':'#3b82f6',
             'outline_color':'#1d4ed8','outline_width':2})
        self.current_scene.add_overlay(obj)
        self.selected_object = obj
        self.object_selected.emit(obj)
        self.render_at_time(self.current_time)

    # ── Legacy compat ──────────────────────────────────────────
    def delete_object(self, obj):   self._delete_object(obj)
    def duplicate_object(self, obj):self._duplicate_object(obj)
    def bring_to_front(self, obj):  self._bring_to_front(obj)
    def send_to_back(self, obj):    self._send_to_back(obj)
    def add_text_at_pos(self, pos): self._add_text_at(QPointF(pos))
    def add_shape_at_pos(self, pos):self._add_shape_at(QPointF(pos))
    def show_context_menu(self, pos):self._show_context_menu(pos)
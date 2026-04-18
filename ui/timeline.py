# ui/timeline.py - Premium Timeline: Scene strips + aligned overlay strips
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QScrollArea,
                              QLabel, QPushButton, QMenu, QSlider, QToolButton,
                              QSizePolicy, QFrame, QApplication)
from PyQt6.QtCore import (Qt, QRect, QRectF, QPoint, QPointF, pyqtSignal, QSize,
                           QTimer)
from PyQt6.QtGui import (QPainter, QColor, QPen, QBrush, QFont, QPainterPath,
                          QLinearGradient, QFontMetrics)
from typing import Optional, List, Tuple
import math

from core.project import Project, Scene, OverlayObject


# ─────────────────────────────────────────────────────────────
#  Palette & constants
# ─────────────────────────────────────────────────────────────
COL_BG        = QColor(10, 12, 18)
COL_RULER_BG  = QColor(13, 17, 23)
COL_BORDER    = QColor(28, 34, 48)
COL_PLAYHEAD  = QColor(239, 68, 68)
COL_SEL       = QColor(59, 130, 246)
COL_SEL_LIGHT = QColor(96, 165, 250)
COL_TEXT      = QColor(210, 220, 238)
COL_TEXT_DIM  = QColor(90, 105, 130)
COL_HANDLE    = QColor(40, 52, 80)
COL_HANDLE_HV = QColor(59, 130, 246)
COL_LANE_ALT  = QColor(14, 17, 25)
COL_OBJ_LANE  = QColor(9, 11, 18)

LABEL_W    = 68     # left label column width
RULER_H    = 30     # ruler height
SCENE_H    = 52     # height of scene strip
OBJ_H      = 24     # height per overlay strip
OBJ_GAP    = 2      # gap between overlay strips
TRACK_GAP  = 6      # gap between tracks (scene groups)
HANDLE_W   = 6      # width of duration drag handle zone

OBJ_COLORS = {
    'text':    (QColor(22, 48, 100),  QColor(59,  130, 246)),
    'image':   (QColor(50, 22, 80),   QColor(168, 85,  247)),
    'shape':   (QColor(18, 60, 40),   QColor(16,  185, 129)),
    'sticker': (QColor(65, 38, 8),    QColor(245, 158, 11)),
    'video':   (QColor(14, 40, 72),   QColor(56,  189, 248)),
    'audio':   (QColor(10, 48, 44),   QColor(20,  184, 166)),
}

MEDIA_COLORS = {
    'video': QColor(37, 99, 235),
    'image': QColor(124, 58, 237),
    'audio': QColor(5,  150, 105),
    'blank': QColor(55,  65,  81),
}


# ─────────────────────────────────────────────────────────────
#  Helpers
# ─────────────────────────────────────────────────────────────
def fmt_short(secs: float) -> str:
    m = int(secs // 60); s = int(secs % 60)
    return f"{m}:{s:02d}" if m else f"{s}s"

def fmt_full(secs: float) -> str:
    m = int(secs // 60); s = int(secs % 60)
    ms = int((secs - int(secs)) * 100)
    return f"{m:02d}:{s:02d}.{ms:02d}"

def rpath(p: QPainter, rect, rx=6.0) -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(QRectF(rect), rx, rx)
    return path


# ─────────────────────────────────────────────────────────────
#  Track layout  (computed once per paint / hit-test)
# ─────────────────────────────────────────────────────────────
class TrackRow:
    """Describes the vertical layout of one scene and all its overlay strips."""
    def __init__(self, scene: Scene, y_top: int):
        self.scene   = scene
        self.y_top   = y_top                        # top of the scene strip
        self.y_scene = y_top                        # == y_top
        self.obj_tops: List[int] = []               # y_top for each overlay strip
        n = len(scene.overlay_objects)
        oy = y_top + SCENE_H + OBJ_GAP
        for _ in range(n):
            self.obj_tops.append(oy)
            oy += OBJ_H + OBJ_GAP
        self.y_bottom = oy                          # exclusive bottom

    @property
    def total_height(self):
        return self.y_bottom - self.y_top


def build_layout(project: Project) -> List[TrackRow]:
    rows: List[TrackRow] = []
    y = TRACK_GAP
    for scene in project.scenes:
        row = TrackRow(scene, y)
        rows.append(row)
        y = row.y_bottom + TRACK_GAP
    return rows


# ─────────────────────────────────────────────────────────────
#  Ruler
# ─────────────────────────────────────────────────────────────
class TimelineRuler(QWidget):
    seek_requested = pyqtSignal(float)

    def __init__(self, canvas: 'TimelineCanvas'):
        super().__init__()
        self.canvas = canvas
        self.setFixedHeight(RULER_H)
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        self.setMouseTracking(True)

    # convenience shorthands
    @property
    def _pps(self): return self.canvas.pixel_per_second
    @property
    def _off(self): return self.canvas.scroll_offset

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        grad = QLinearGradient(0, 0, 0, RULER_H)
        grad.setColorAt(0, QColor(16, 20, 30))
        grad.setColorAt(1, QColor(11, 14, 22))
        p.fillRect(self.rect(), grad)

        # label column bg
        p.fillRect(0, 0, LABEL_W, RULER_H, QColor(10, 13, 20))
        p.setPen(QPen(COL_BORDER, 1))
        p.drawLine(LABEL_W, 0, LABEL_W, RULER_H)
        p.drawLine(0, RULER_H - 1, self.width(), RULER_H - 1)

        # Time ticks
        pps = self._pps
        off = self._off
        dur = self.canvas.project.get_total_duration()
        if dur == 0:
            p.setPen(COL_TEXT_DIM)
            p.setFont(QFont('Arial', 8))
            p.drawText(LABEL_W + 6, 0, 200, RULER_H, Qt.AlignmentFlag.AlignVCenter, "Add scenes to begin")
            return

        # choose interval
        if   pps > 200: interval, sub = 0.5, 0.1
        elif pps >  80: interval, sub = 1.0, 0.25
        elif pps >  40: interval, sub = 2.0, 0.5
        elif pps >  20: interval, sub = 5.0, 1.0
        elif pps >  10: interval, sub = 10.0, 2.0
        else:            interval, sub = 30.0, 5.0

        main_font = QFont('Arial', 8, QFont.Weight.Bold)
        sub_font  = QFont('Arial', 7)

        t = 0.0
        while t <= dur + interval:
            x = LABEL_W + int(t * pps - off)
            if LABEL_W <= x <= self.width():
                is_main = (round(t / interval) * interval - t) < 1e-6
                if is_main:
                    p.setPen(QPen(COL_TEXT, 1))
                    p.drawLine(x, RULER_H - 14, x, RULER_H)
                    p.setFont(main_font)
                    lbl = fmt_short(t)
                    fw = QFontMetrics(main_font).horizontalAdvance(lbl)
                    if x - fw // 2 > LABEL_W:
                        p.drawText(x - fw // 2, RULER_H - 16, lbl)
                else:
                    p.setPen(QPen(COL_TEXT_DIM, 1))
                    p.drawLine(x, RULER_H - 6, x, RULER_H)
            t += sub

        # Playhead label bubble
        ph_x = LABEL_W + int(self.canvas.playhead_time * pps - off)
        if LABEL_W <= ph_x <= self.width():
            lbl = fmt_full(self.canvas.playhead_time)
            f   = QFont('Arial', 8, QFont.Weight.Bold)
            fm  = QFontMetrics(f)
            tw  = fm.horizontalAdvance(lbl) + 10
            bx  = max(LABEL_W, ph_x - tw // 2)
            pth = QPainterPath()
            pth.addRoundedRect(bx, 1, tw, RULER_H - 4, 4, 4)
            p.fillPath(pth, COL_PLAYHEAD)
            p.setPen(QColor(255, 255, 255))
            p.setFont(f)
            p.drawText(int(bx), 1, int(tw), RULER_H - 4,
                       Qt.AlignmentFlag.AlignCenter, lbl)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._seek(e.pos().x())

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.MouseButton.LeftButton:
            self._seek(e.pos().x())

    def _seek(self, x: int):
        t = (x - LABEL_W + self._off) / max(1, self._pps)
        self.seek_requested.emit(max(0.0, t))


# ─────────────────────────────────────────────────────────────
#  TimelineCanvas  –  the central drawing widget
# ─────────────────────────────────────────────────────────────
class TimelineCanvas(QWidget):
    """
    Draws all timeline content:
      • Left label column: scene index + overlay type mini-labels
      • Scene strip (horizontal, scaled to duration)
      • Immediately below each scene: its overlay strips, aligned to scene start + obj.start_time
      • Red playhead across full height
      • Duration drag handles on scene & overlay right edges
    """

    time_changed       = pyqtSignal(float)
    scene_selected     = pyqtSignal(int)
    scene_added        = pyqtSignal()
    scene_ctx          = pyqtSignal(int,   QPoint)   # idx, global pos
    obj_ctx            = pyqtSignal(object, QPoint)  # obj, global pos
    obj_selected       = pyqtSignal(object)          # OverlayObject

    def __init__(self, project: Project):
        super().__init__()
        self.project          = project
        self.pixel_per_second = 70.0
        self.scroll_offset    = 0.0
        self.playhead_time    = 0.0
        self.selected_scene   = -1
        self.selected_obj: Optional[OverlayObject] = None

        self._hover_scene = -1
        self._hover_obj: Optional[OverlayObject] = None

        # drag state
        self._drag        = None  # 'ph'|'scene_dur'|'scene_move'|'obj_dur'|'obj_move'
        self._drag_idx    = -1
        self._drag_obj: Optional[OverlayObject] = None
        self._drag_start_x = 0
        self._drag_origin  = 0.0

        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

    # ── geometry ─────────────────────────────────────────────
    def _total_h(self) -> int:
        if not self.project.scenes:
            return 80
        rows = build_layout(self.project)
        return rows[-1].y_bottom + TRACK_GAP

    def _x(self, t: float) -> int:
        """Project time → screen x (including LABEL_W offset & scroll)."""
        return LABEL_W + int(t * self.pixel_per_second - self.scroll_offset)

    def _w(self, dur: float) -> int:
        return max(10, int(dur * self.pixel_per_second))

    def _scene_rect(self, scene: Scene, row: TrackRow) -> QRect:
        return QRect(self._x(scene.start_time), row.y_scene,
                     self._w(scene.duration),  SCENE_H)

    def _obj_rect(self, obj: OverlayObject, scene: Scene, obj_top: int) -> QRect:
        x  = self._x(scene.start_time + obj.start_time)
        w  = self._w(obj.duration)
        return QRect(x, obj_top, w, OBJ_H)

    def _t_from_x(self, x: int) -> float:
        return (x - LABEL_W + self.scroll_offset) / max(1, self.pixel_per_second)

    # ── paint ─────────────────────────────────────────────────
    def paintEvent(self, event):
        needed_h = self._total_h()
        if self.minimumHeight() != needed_h:
            self.setMinimumHeight(needed_h)

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), COL_BG)

        rows = build_layout(self.project)

        # ── vertical time grid ────────────────────────────────
        self._draw_grid(p)

        # ── label column ──────────────────────────────────────
        p.fillRect(0, 0, LABEL_W, self.height(), QColor(11, 14, 22))
        p.setPen(QPen(COL_BORDER, 1))
        p.drawLine(LABEL_W, 0, LABEL_W, self.height())

        # ── tracks ────────────────────────────────────────────
        for row in rows:
            scene = row.scene
            is_sel = (scene.index == self.selected_scene)
            is_hov = (scene.index == self._hover_scene)

            # Row background stripe (whole group)
            stripe = QColor(16, 20, 30) if scene.index % 2 == 0 else QColor(12, 15, 24)
            p.fillRect(LABEL_W, row.y_top - TRACK_GAP // 2,
                       self.width(), row.total_height + TRACK_GAP, stripe)

            # ── Left labels ───────────────────────────────────
            # Scene label
            p.setFont(QFont('Arial', 9, QFont.Weight.Bold))
            p.setPen(COL_SEL if is_sel else COL_TEXT_DIM)
            p.drawText(QRect(0, row.y_scene, LABEL_W - 4, SCENE_H),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                       f"S{scene.index + 1}")

            # Overlay type mini-labels
            p.setFont(QFont('Arial', 7))
            for i, (obj, oy) in enumerate(zip(scene.overlay_objects, row.obj_tops)):
                _, fg = OBJ_COLORS.get(obj.type, (QColor(30,30,40), QColor(150,150,170)))
                p.setPen(fg if obj is self.selected_obj else COL_TEXT_DIM)
                p.drawText(QRect(0, oy, LABEL_W - 4, OBJ_H),
                           Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                           obj.type[:3].upper())

            # ── Scene strip ───────────────────────────────────
            sr = self._scene_rect(scene, row)
            self._paint_scene(p, sr, scene, is_sel, is_hov)

            # ── Overlay strips ────────────────────────────────
            for i, (obj, oy) in enumerate(zip(scene.overlay_objects, row.obj_tops)):
                # Object lane background
                p.fillRect(LABEL_W, oy, self.width() - LABEL_W, OBJ_H, COL_OBJ_LANE)

                obj_rect = self._obj_rect(obj, scene, oy)
                self._paint_obj(p, obj_rect, obj, scene,
                                obj is self.selected_obj,
                                obj is self._hover_obj)

            # Track bottom separator
            p.setPen(QPen(COL_BORDER, 1))
            p.drawLine(0, row.y_bottom, self.width(), row.y_bottom)

        # ── Playhead ──────────────────────────────────────────
        self._paint_playhead(p)

    def _draw_grid(self, p: QPainter):
        pps = self.pixel_per_second
        off = self.scroll_offset
        dur = self.project.get_total_duration()
        if dur == 0 or pps < 8:
            return
        step = 10.0 if pps < 20 else (5.0 if pps < 40 else 2.0 if pps < 80 else 1.0)
        p.setPen(QPen(QColor(22, 28, 44), 1))
        t = 0.0
        while t <= dur + step:
            x = LABEL_W + int(t * pps - off)
            if LABEL_W <= x <= self.width():
                p.drawLine(x, 0, x, self.height())
            t += step

    def _paint_scene(self, p: QPainter, sr: QRect, scene: Scene,
                     selected: bool, hover: bool):
        if sr.width() < 2:
            return
        rr = 6.0
        grad = QLinearGradient(sr.x(), sr.y(), sr.x(), sr.bottom())
        if selected:
            grad.setColorAt(0, QColor(34, 78, 170))
            grad.setColorAt(1, QColor(24, 58, 130))
        elif hover:
            grad.setColorAt(0, QColor(26, 32, 50))
            grad.setColorAt(1, QColor(18, 22, 38))
        elif scene.locked:
            grad.setColorAt(0, QColor(52, 24, 24))
            grad.setColorAt(1, QColor(38, 16, 16))
        else:
            grad.setColorAt(0, QColor(20, 26, 40))
            grad.setColorAt(1, QColor(14, 18, 30))

        path = rpath(p, sr, rr)
        p.fillPath(path, grad)

        # Media-type accent bar (left 4px)
        mc = MEDIA_COLORS.get(scene.media_type, MEDIA_COLORS['blank'])
        band = QRect(sr.x(), sr.y(), 4, sr.height())
        band_path = QPainterPath()
        band_path.addRoundedRect(QRectF(band), rr, rr)
        p.fillPath(band_path, mc)

        # Border
        pen_c = COL_SEL if selected else (QColor(55, 68, 100) if hover else COL_BORDER)
        p.setPen(QPen(pen_c, 1.5 if selected else 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)

        if sr.width() < 14:
            return

        # Scene name
        p.setPen(COL_TEXT if selected else COL_TEXT_DIM)
        p.setFont(QFont('Arial', 9, QFont.Weight.Bold))
        import os
        name = (os.path.basename(scene.media_path)
                if scene.media_path else f"Scene {scene.index + 1}")
        fm = QFontMetrics(p.font())
        name = fm.elidedText(name, Qt.TextElideMode.ElideRight,
                              max(0, sr.width() - 48))
        p.drawText(sr.adjusted(10, 4, -32, 0),
                   Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft, name)

        # Duration badge (bottom-right)
        dur_s = fmt_short(scene.duration)
        p.setFont(QFont('Arial', 8))
        fm2 = QFontMetrics(p.font())
        tw  = fm2.horizontalAdvance(dur_s) + 8
        bx  = sr.right() - tw - HANDLE_W - 2
        by  = sr.bottom() - 17
        if bx > sr.left() + 40:
            bpath = QPainterPath()
            bpath.addRoundedRect(bx, by, tw, 13, 3, 3)
            p.fillPath(bpath, QColor(0, 0, 0, 120))
            p.setPen(COL_TEXT_DIM)
            p.drawText(int(bx), int(by), int(tw), 13,
                       Qt.AlignmentFlag.AlignCenter, dur_s)

        # Overlay count badge
        if scene.overlay_objects:
            p.setFont(QFont('Arial', 8, QFont.Weight.Bold))
            p.setPen(COL_SEL_LIGHT)
            p.drawText(sr.adjusted(10, 0, 0, -5),
                       Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignLeft,
                       f"+{len(scene.overlay_objects)}")

        # Lock
        if scene.locked:
            p.setPen(QColor(239, 68, 68))
            p.setFont(QFont('Arial', 10))
            p.drawText(sr.adjusted(0, 0, -8, 0),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, "🔒")

        # Duration drag handle (right edge)
        hx = sr.right() - HANDLE_W
        hov_h = hover or self._hover_scene == scene.index
        hcol = COL_HANDLE_HV if hov_h else COL_HANDLE
        hp = QPainterPath()
        hp.addRoundedRect(hx, sr.top() + 4, HANDLE_W, sr.height() - 8, 2, 2)
        p.fillPath(hp, hcol)

    def _paint_obj(self, p: QPainter, rect: QRect, obj: OverlayObject, scene: Scene,
                   selected: bool, hover: bool):
        if rect.width() < 3:
            return
        bg, fg = OBJ_COLORS.get(obj.type, (QColor(28, 32, 48), QColor(130, 140, 170)))

        grad = QLinearGradient(rect.x(), rect.y(), rect.x(), rect.bottom())
        if selected:
            grad.setColorAt(0, bg.lighter(180))
            grad.setColorAt(1, bg.lighter(140))
        elif hover:
            grad.setColorAt(0, bg.lighter(150))
            grad.setColorAt(1, bg.lighter(120))
        else:
            grad.setColorAt(0, bg.lighter(120))
            grad.setColorAt(1, bg)

        path = rpath(p, rect, 4.0)
        p.fillPath(path, grad)

        # Accent stripe at top
        stripe_path = QPainterPath()
        stripe_path.addRoundedRect(QRectF(rect.x(), rect.y(), rect.width(), 2), 2, 2)
        p.fillPath(stripe_path, fg if selected or hover else fg.darker(140))

        # Border
        p.setPen(QPen(fg if selected else (fg.darker(130) if hover else COL_BORDER), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)

        if rect.width() < 16:
            return

        # Label
        lbl = obj.type.upper()
        if obj.type == 'text' and 'text' in obj.properties:
            lbl = obj.properties['text'][:18]
        p.setPen(fg if selected else QColor(200, 212, 235))
        p.setFont(QFont('Arial', 8, QFont.Weight.Bold if selected else QFont.Weight.Normal))
        fm  = QFontMetrics(p.font())
        lbl = fm.elidedText(lbl, Qt.TextElideMode.ElideRight, max(0, rect.width() - 14))
        p.drawText(rect.adjusted(5, 0, -HANDLE_W - 2, 0),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, lbl)

        # Duration handle (right edge)
        hx  = rect.right() - HANDLE_W
        hcol = COL_HANDLE_HV if hover or selected else COL_HANDLE
        hp  = QPainterPath()
        hp.addRoundedRect(hx, rect.top() + 2, HANDLE_W, rect.height() - 4, 2, 2)
        p.fillPath(hp, hcol)
        # handle dots
        p.setPen(QPen(QColor(255, 255, 255, 100), 1))
        # draw keyframe diamonds
        if obj.animations:
            kf_times = set()
            for anim in obj.animations:
                kf_times.add(anim.get('start_time', 0))
                kf_times.add(anim.get('end_time', 0))
            
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            diamond_col = QColor(250, 204, 21) # yellow-400
            p.setPen(QPen(QColor(161, 98, 7), 1))
            p.setBrush(diamond_col)
            
            for t in kf_times:
                global_time = scene.start_time + obj.start_time + t
                dx = self._x(global_time)
                # only draw if inside rect horizontally
                if rect.left() <= dx <= rect.right():
                    cy = rect.center().y()
                    path = QPainterPath()
                    path.moveTo(dx, cy - 4)
                    path.lineTo(dx + 4, cy)
                    path.lineTo(dx, cy + 4)
                    path.lineTo(dx - 4, cy)
                    path.closeSubpath()
                    p.drawPath(path)

        mid_y = rect.center().y()
        for dot_y in [mid_y - 3, mid_y, mid_y + 3]:
            p.drawPoint(hx + HANDLE_W // 2, int(dot_y))

    def _paint_playhead(self, p: QPainter):
        ph_x = self._x(self.playhead_time)
        if not (LABEL_W <= ph_x <= self.width()):
            return
        # Glow
        p.setPen(QPen(QColor(239, 68, 68, 35), 7))
        p.drawLine(ph_x, 0, ph_x, self.height())
        # Line
        p.setPen(QPen(COL_PLAYHEAD, 1.5))
        p.drawLine(ph_x, 0, ph_x, self.height())
        # Diamond head
        diam = QPainterPath()
        diam.moveTo(ph_x,      0)
        diam.lineTo(ph_x + 7,  10)
        diam.lineTo(ph_x,      20)
        diam.lineTo(ph_x - 7,  10)
        diam.closeSubpath()
        p.fillPath(diam, COL_PLAYHEAD)
        p.setPen(QPen(QColor(255, 255, 255, 100), 1))
        p.drawPath(diam)

    # ── Hit testing ───────────────────────────────────────────
    def _hit(self, pos: QPoint):
        """Returns ('scene',idx,zone)|('obj',scene,obj,zone)|None.
           zone: 'dur_handle'|'body'
        """
        rows = build_layout(self.project)
        for row in rows:
            scene = row.scene
            # Check overlay strips first (drawn above scene)
            for obj, oy in zip(scene.overlay_objects, row.obj_tops):
                r = self._obj_rect(obj, scene, oy)
                if r.contains(pos):
                    zone = 'dur_handle' if pos.x() >= r.right() - HANDLE_W else 'body'
                    return ('obj', scene, obj, zone)
            # Scene strip
            sr = self._scene_rect(scene, row)
            if sr.contains(pos):
                zone = 'dur_handle' if pos.x() >= sr.right() - HANDLE_W else 'body'
                return ('scene', scene.index, zone)
        return None

    # ── Mouse ─────────────────────────────────────────────────
    def mousePressEvent(self, e):
        pos = e.pos()

        # Playhead grab on top portion
        ph_x = self._x(self.playhead_time)
        if abs(pos.x() - ph_x) <= 8 and pos.y() < 24:
            self._drag = 'ph'; self._drag_start_x = pos.x(); return

        if e.button() == Qt.MouseButton.LeftButton:
            hit = self._hit(pos)
            if hit is None:
                # bare click → seek
                if pos.x() > LABEL_W:
                    t = self._t_from_x(pos.x())
                    self.time_changed.emit(max(0.0, t))
                return

            if hit[0] == 'scene':
                _, idx, zone = hit
                self.selected_scene = idx
                self.selected_obj   = None
                self.scene_selected.emit(idx)
                self._drag_start_x  = pos.x()
                if zone == 'dur_handle':
                    self._drag = 'scene_dur'
                    self._drag_idx = idx
                    self._drag_origin = self.project.scenes[idx].duration
                else:
                    self._drag = 'scene_move'
                    self._drag_idx = idx
                    self._drag_origin = 0.0  # not used for move yet
                self.update()

            elif hit[0] == 'obj':
                _, scene, obj, zone = hit
                self.selected_obj   = obj
                self.selected_scene = scene.index
                self._drag_start_x  = pos.x()
                self.obj_selected.emit(obj)
                if zone == 'dur_handle':
                    self._drag        = 'obj_dur'
                    self._drag_obj    = obj
                    self._drag_origin = obj.duration
                else:
                    self._drag        = 'obj_move'
                    self._drag_obj    = obj
                    self._drag_origin = obj.start_time
                self.update()

        elif e.button() == Qt.MouseButton.RightButton:
            hit = self._hit(pos)
            if hit:
                if hit[0] == 'scene':
                    self.scene_ctx.emit(hit[1], self.mapToGlobal(pos))
                elif hit[0] == 'obj':
                    self.obj_ctx.emit(hit[2], self.mapToGlobal(pos))

    def mouseMoveEvent(self, e):
        pos = e.pos()
        dx  = pos.x() - self._drag_start_x
        dt  = dx / max(1, self.pixel_per_second)

        # Hover
        hit = self._hit(pos)
        old_hs, old_ho = self._hover_scene, self._hover_obj
        self._hover_scene = hit[1] if hit and hit[0] == 'scene' else -1
        self._hover_obj   = hit[2] if hit and hit[0] == 'obj'   else None
        if old_hs != self._hover_scene or old_ho is not self._hover_obj:
            self.update()

        # Cursor
        if hit and hit[-1] == 'dur_handle':
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif hit:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

        if not (e.buttons() & Qt.MouseButton.LeftButton):
            return
        if self._drag is None:
            return

        if self._drag == 'ph':
            t = self._t_from_x(pos.x())
            self.time_changed.emit(max(0.0, t))

        elif self._drag == 'scene_dur':
            idx = self._drag_idx
            if 0 <= idx < len(self.project.scenes):
                scene = self.project.scenes[idx]
                new_d = max(0.3, self._drag_origin + dt)
                scene.duration = round(new_d, 3)
                self.project._recalculate_start_times()
                self.update(); self._update_ruler()

        elif self._drag == 'scene_move':
            # Reorder if dragged far enough
            idx = self._drag_idx
            if 0 <= idx < len(self.project.scenes):
                new_idx = self._idx_from_x(pos.x())
                if new_idx != idx and 0 <= new_idx < len(self.project.scenes):
                    self.project.scenes.insert(new_idx, self.project.scenes.pop(idx))
                    self.project._reindex_scenes()
                    self.project._recalculate_start_times()
                    self._drag_idx    = new_idx
                    self.selected_scene = new_idx
                    self._drag_start_x = pos.x()
                    self.scene_added.emit()
                    self.update()

        elif self._drag == 'obj_dur':
            obj = self._drag_obj
            if obj:
                obj.duration = max(0.1, round(self._drag_origin + dt, 3))
                self.update()

        elif self._drag == 'obj_move':
            obj = self._drag_obj
            if obj:
                # find its scene
                for scene in self.project.scenes:
                    if obj in scene.overlay_objects:
                        max_st = max(0.0, scene.duration - obj.duration)
                        obj.start_time = round(
                            max(0.0, min(self._drag_origin + dt, max_st)), 3)
                        break
                self.update()

    def mouseReleaseEvent(self, e):
        self._drag     = None
        self._drag_obj = None
        self.update()

    def mouseDoubleClickEvent(self, e):
        hit = self._hit(e.pos())
        if hit and hit[0] == 'scene':
            # seek to scene start
            idx = hit[1]
            if 0 <= idx < len(self.project.scenes):
                self.time_changed.emit(self.project.scenes[idx].start_time)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            fac = 1.15 if e.angleDelta().y() > 0 else 1 / 1.15
            self.pixel_per_second = max(5.0, min(self.pixel_per_second * fac, 500.0))
            self._update_ruler()
        else:
            self.scroll_offset = max(0.0, self.scroll_offset - e.angleDelta().y() * 0.4)
            self._update_ruler()
        self.update()

    def _idx_from_x(self, x: int) -> int:
        t = self._t_from_x(x)
        for i, sc in enumerate(self.project.scenes):
            if t < sc.start_time + sc.duration / 2:
                return i
        return max(0, len(self.project.scenes) - 1)

    def _update_ruler(self):
        p = self.parent()
        while p:
            if hasattr(p, 'ruler'):
                p.ruler.update(); break
            p = p.parent()


# ─────────────────────────────────────────────────────────────
#  Timeline widget (outer shell)
# ─────────────────────────────────────────────────────────────
class Timeline(QWidget):
    time_changed    = pyqtSignal(float)
    scene_selected  = pyqtSignal(int)
    scene_added     = pyqtSignal()
    obj_selected    = pyqtSignal(object)

    def __init__(self, project: Project):
        super().__init__()
        self.project = project
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Toolbar ──────────────────────────────────────────
        bar = QWidget()
        bar.setFixedHeight(36)
        bar.setStyleSheet("background:#0d1117; border-bottom:1px solid #1e2330;")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(8, 4, 8, 4)
        bl.setSpacing(6)

        add_btn = QPushButton("⊕  Add Scene")
        add_btn.setObjectName("addSceneBtn")
        add_btn.setFixedHeight(26)
        add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_btn.clicked.connect(self._add_scene)
        bl.addWidget(add_btn)

        bl.addWidget(self._sep())

        def tb(text, tip):
            b = QToolButton()
            b.setText(text); b.setToolTip(tip)
            b.setFixedHeight(26)
            b.setStyleSheet(
                "QToolButton{background:#21262d;border:1px solid #30363d;"
                "border-radius:5px;padding:0 8px;color:#c9d1d9;font-size:11px;}"
                "QToolButton:hover{background:#30363d;color:white;}")
            return b

        zi = tb("⊕", "Zoom in  (Ctrl+Scroll)"); zi.clicked.connect(self._zoom_in)
        zo = tb("⊖", "Zoom out (Ctrl+Scroll)"); zo.clicked.connect(self._zoom_out)
        zf = tb("⊡", "Fit to window");          zf.clicked.connect(self._zoom_fit)
        for b in [zi, zo, zf]: bl.addWidget(b)

        bl.addWidget(self._sep())

        self._zoom_lbl = QLabel("70 px/s")
        self._zoom_lbl.setStyleSheet("color:#484f58;font-size:10px;min-width:48px;")
        bl.addWidget(self._zoom_lbl)

        self._zoom_sl = QSlider(Qt.Orientation.Horizontal)
        self._zoom_sl.setRange(5, 400)
        self._zoom_sl.setValue(70)
        self._zoom_sl.setFixedWidth(100)
        self._zoom_sl.setToolTip("Zoom")
        self._zoom_sl.valueChanged.connect(self._on_zoom_sl)
        bl.addWidget(self._zoom_sl)

        bl.addStretch()
        root.addWidget(bar)

        # ── Ruler ─────────────────────────────────────────────
        # canvas must exist first for ruler reference
        self.canvas = TimelineCanvas(self.project)
        self.ruler  = TimelineRuler(self.canvas)
        self.ruler.seek_requested.connect(self.canvas.time_changed)
        root.addWidget(self.ruler)

        # ── Scroll area ───────────────────────────────────────
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._scroll.setStyleSheet(
            "QScrollArea{border:none;background:#0a0c12;}"
            "QScrollBar:horizontal{background:#0d1117;height:8px;border-radius:4px;}"
            "QScrollBar::handle:horizontal{background:#30363d;border-radius:4px;min-width:30px;}"
            "QScrollBar::handle:horizontal:hover{background:#484f58;}"
            "QScrollBar:vertical{background:#0d1117;width:8px;border-radius:4px;}"
            "QScrollBar::handle:vertical{background:#30363d;border-radius:4px;min-height:20px;}"
            "QScrollBar::handle:vertical:hover{background:#484f58;}"
        )

        # Wire canvas signals
        self.canvas.time_changed.connect(self.time_changed)
        self.canvas.scene_selected.connect(self.scene_selected)
        self.canvas.scene_added.connect(self.scene_added)
        self.canvas.obj_selected.connect(self.obj_selected)
        self.canvas.scene_ctx.connect(self._scene_menu)
        self.canvas.obj_ctx.connect(self._obj_menu)

        self._scroll.setWidget(self.canvas)
        self._scroll.horizontalScrollBar().valueChanged.connect(self._on_hscroll)
        root.addWidget(self._scroll, 1)

    def _sep(self):
        f = QFrame(); f.setFrameShape(QFrame.Shape.VLine)
        f.setStyleSheet("color:#1e2330;"); f.setFixedWidth(1); return f

    # ── Zoom ─────────────────────────────────────────────────
    def _zoom_in(self):
        self.canvas.pixel_per_second = min(400, self.canvas.pixel_per_second * 1.25)
        self._sync_zoom()
    def _zoom_out(self):
        self.canvas.pixel_per_second = max(5, self.canvas.pixel_per_second / 1.25)
        self._sync_zoom()
    def _zoom_fit(self):
        dur = self.project.get_total_duration()
        if dur > 0:
            avail = max(100, self.canvas.width() - LABEL_W - 20)
            self.canvas.pixel_per_second = max(5.0, avail / dur)
        self._sync_zoom()
    def _on_zoom_sl(self, v: int):
        self.canvas.pixel_per_second = float(v); self._sync_zoom()
    def _sync_zoom(self):
        pps = self.canvas.pixel_per_second
        self._zoom_lbl.setText(f"{int(pps)} px/s")
        self._zoom_sl.blockSignals(True)
        self._zoom_sl.setValue(int(pps))
        self._zoom_sl.blockSignals(False)
        self.ruler.update(); self.canvas.update()

    def _on_hscroll(self, v: int):
        self.canvas.scroll_offset = float(v)
        self.ruler.update(); self.canvas.update()

    # ── Public API ────────────────────────────────────────────
    def set_project(self, project: Project):
        self.project = project
        self.canvas.project = project
        self.canvas.selected_scene = -1
        self.canvas.selected_obj   = None
        self.rebuild()

    def set_playhead_position(self, t: float):
        self.canvas.playhead_time = t
        self.canvas.update(); self.ruler.update()
        self._auto_scroll(t)

    def _auto_scroll(self, t: float):
        px   = int(t * self.canvas.pixel_per_second)
        vw   = self._scroll.viewport().width() - LABEL_W
        lo   = self._scroll.horizontalScrollBar().value()
        hi   = lo + vw
        if px < lo + 20 or px > hi - 20:
            self._scroll.horizontalScrollBar().setValue(max(0, px - vw // 2))

    def rebuild(self):
        self.canvas.update(); self.ruler.update()

    # legacy compat
    def rebuild_tracks(self): self.rebuild()
    def update(self): super().update(); self.rebuild()

    @property
    def pixel_per_second(self): return self.canvas.pixel_per_second

    # ── Add scene ─────────────────────────────────────────────
    def _add_scene(self):
        self.project.add_blank_scene(duration=5.0)
        self.rebuild(); self.scene_added.emit()

    # ── Context menus ─────────────────────────────────────────
    _MENU_SS = (
        "QMenu{background:#161b22;border:1px solid #30363d;"
        "border-radius:8px;padding:4px;}"
        "QMenu::item{padding:7px 20px;color:#c9d1d9;border-radius:5px;}"
        "QMenu::item:selected{background:#3b82f6;color:white;}"
        "QMenu::separator{height:1px;background:#30363d;margin:3px 8px;}"
    )

    def _scene_menu(self, idx: int, gpos: QPoint):
        if idx >= len(self.project.scenes): return
        scene = self.project.scenes[idx]
        m = QMenu(self); m.setStyleSheet(self._MENU_SS)
        m.addAction("🔒 Lock" if not scene.locked else "🔓 Unlock",
                    lambda: self._toggle_lock(idx))
        m.addSeparator()
        m.addAction("⎘  Duplicate",         lambda: self._dup_scene(idx))
        m.addAction("⊕  Insert Before",      lambda: self._ins_scene(idx))
        m.addAction("⊕  Insert After",       lambda: self._ins_scene(idx + 1))
        m.addSeparator()
        m.addAction("⟷  Split Objects Equally", lambda: self._split_objs(idx))
        m.addSeparator()
        da = m.addAction("🗑  Delete Scene",  lambda: self._del_scene(idx))
        da.setEnabled(len(self.project.scenes) > 1)
        m.exec(gpos)

    def _obj_menu(self, obj: OverlayObject, gpos: QPoint):
        m = QMenu(self); m.setStyleSheet(self._MENU_SS)
        info = m.addAction(f"{obj.type.upper()}  ·  {fmt_full(obj.start_time)} → {fmt_full(obj.start_time+obj.duration)}")
        info.setEnabled(False)
        m.addSeparator()
        m.addAction("⎘  Duplicate",        lambda: self._dup_obj(obj))
        m.addAction("⬆  Bring Forward",    lambda: self._reorder_obj(obj, -1))
        m.addAction("⬇  Send Backward",    lambda: self._reorder_obj(obj, +1))
        m.addSeparator()
        m.addAction("⏮  Reset to t=0",    lambda: self._reset_obj(obj))
        m.addSeparator()
        m.addAction("🗑  Remove",           lambda: self._del_obj(obj))
        m.exec(gpos)

    # ── Scene operations ──────────────────────────────────────
    def _toggle_lock(self, i):
        self.project.scenes[i].locked = not self.project.scenes[i].locked
        self.rebuild()
    def _dup_scene(self, i):
        from copy import deepcopy; import uuid
        d = deepcopy(self.project.scenes[i])
        d.id = str(uuid.uuid4())
        for o in d.overlay_objects: o.id = str(uuid.uuid4())
        self.project.insert_scene(i + 1, d)
        self.rebuild(); self.scene_added.emit()
    def _ins_scene(self, i):
        import uuid; from core.project import Scene as Sc
        s = Sc(id=str(uuid.uuid4()), index=i, duration=5.0,
               start_time=0, media_type='blank')
        self.project.insert_scene(i, s)
        self.rebuild(); self.scene_added.emit()
    def _del_scene(self, i):
        from PyQt6.QtWidgets import QMessageBox as QMB
        if QMB.question(self, "Delete", f"Delete Scene {i+1}?",
                        QMB.StandardButton.Yes | QMB.StandardButton.No) == QMB.StandardButton.Yes:
            self.project.remove_scene(i); self.rebuild()
    def _split_objs(self, i):
        self.project.split_scene_objects_equally(i); self.rebuild()

    # ── Overlay operations ────────────────────────────────────
    def _dup_obj(self, obj):
        import uuid; from copy import deepcopy
        for sc in self.project.scenes:
            if obj in sc.overlay_objects:
                n = deepcopy(obj); n.id = str(uuid.uuid4())
                n.start_time = min(n.start_time + 0.3, sc.duration - n.duration)
                sc.add_overlay(n); break
        self.rebuild()
    def _reorder_obj(self, obj, d):
        for sc in self.project.scenes:
            lst = sc.overlay_objects
            if obj in lst:
                i = lst.index(obj)
                lst.insert(max(0, min(len(lst)-1, i+d)), lst.pop(i)); break
        self.rebuild()
    def _reset_obj(self, obj):
        obj.start_time = 0.0; self.rebuild()
    def _del_obj(self, obj):
        for sc in self.project.scenes:
            if obj in sc.overlay_objects:
                sc.overlay_objects.remove(obj); break
        self.rebuild()

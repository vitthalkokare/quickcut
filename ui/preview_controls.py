# ui/preview_controls.py - Premium Playback Controls Bar
from PyQt6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QPushButton,
                              QLabel, QSlider, QToolButton, QSizePolicy, QFrame)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer, QPointF, QRectF
from PyQt6.QtGui import (QPainter, QColor, QPen, QBrush, QLinearGradient,
                          QFont, QPainterPath, QRadialGradient)
import math


def fmt_time(secs: float) -> str:
    m  = int(secs  // 60)
    s  = int(secs   % 60)
    ms = int((secs - int(secs)) * 100)
    return f"{m:02d}:{s:02d}.{ms:02d}"


# ─────────────────────────────────────────────────────────────
#  Custom progress / scrub bar
# ─────────────────────────────────────────────────────────────
class ScrubBar(QWidget):
    """Premium scrub bar with gradient fill and smooth playhead."""

    value_changed  = pyqtSignal(float)   # 0.0 – 1.0
    scrub_started  = pyqtSignal()
    scrub_finished = pyqtSignal()

    def __init__(self):
        super().__init__()
        self._value    = 0.0
        self._pressed  = False
        self.setFixedHeight(20)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self._hover_x: float | None = None

    def set_value(self, v: float):
        self._value = max(0.0, min(1.0, v))
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        track_h = 5
        ty = (h - track_h) // 2

        # Track background
        track_path = QPainterPath()
        track_path.addRoundedRect(0, ty, w, track_h, track_h//2, track_h//2)
        p.fillPath(track_path, QColor(30, 36, 50))

        # Filled progress
        filled_w = max(0, int(self._value * w))
        if filled_w > 0:
            grad = QLinearGradient(0, 0, filled_w, 0)
            grad.setColorAt(0, QColor(37, 99, 235))
            grad.setColorAt(1, QColor(99, 179, 255))
            fill_path = QPainterPath()
            fill_path.addRoundedRect(0, ty, filled_w, track_h, track_h//2, track_h//2)
            p.fillPath(fill_path, grad)

        # Hover ghost
        if self._hover_x and not self._pressed:
            p.setPen(Qt.PenStyle.NoPen)
            p.fillRect(int(self._hover_x)-1, ty-1, 2, track_h+2, QColor(255,255,255,40))

        # Playhead handle
        ph_x = self._value * w
        glow = QRadialGradient(ph_x, h/2, 10)
        glow.setColorAt(0, QColor(96, 165, 250, 120))
        glow.setColorAt(1, QColor(96, 165, 250, 0))
        p.fillRect(int(ph_x)-10, 0, 20, h, glow)

        hpath = QPainterPath()
        hpath.addEllipse(ph_x - 7, (h - 14)//2, 14, 14)
        p.fillPath(hpath, QColor(255, 255, 255))
        inner = QPainterPath()
        inner.addEllipse(ph_x - 4, (h - 8)//2, 8, 8)
        p.fillPath(inner, QColor(59, 130, 246))

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.scrub_started.emit()
            self._emit(e.pos().x())

    def mouseMoveEvent(self, e):
        self._hover_x = e.pos().x()
        if self._pressed:
            self._emit(e.pos().x())
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._pressed = False
            self._emit(e.pos().x())
            self.scrub_finished.emit()

    def leaveEvent(self, e):
        self._hover_x = None
        self.update()

    def _emit(self, x: int):
        v = max(0.0, min(1.0, x / self.width()))
        self._value = v
        self.value_changed.emit(v)
        self.update()


# ─────────────────────────────────────────────────────────────
#  Premium icon button
# ─────────────────────────────────────────────────────────────
class IconBtn(QToolButton):
    """Round icon button with hover glow."""

    def __init__(self, text: str, tip: str, size: int = 32, primary: bool = False):
        super().__init__()
        self.setText(text)
        self.setToolTip(tip)
        self.setFixedSize(size, size)
        self._primary = primary
        self._hover   = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def enterEvent(self, e): self._hover = True;  self.update()
    def leaveEvent(self, e): self._hover = False; self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h   = self.width(), self.height()
        cx, cy = w/2, h/2
        r      = min(w, h) / 2 - 2

        if self._primary:
            base = QColor(59, 130, 246) if not self._hover else QColor(96, 165, 250)
        else:
            base = QColor(35, 42, 60) if not self._hover else QColor(45, 55, 80)

        # Glow on hover
        if self._hover:
            glow = QRadialGradient(cx, cy, r + 6)
            glow.setColorAt(0, QColor(59, 130, 246, 60) if self._primary else QColor(255,255,255,20))
            glow.setColorAt(1, QColor(0,0,0,0))
            p.fillRect(self.rect(), glow)

        # Circle
        path = QPainterPath()
        path.addEllipse(QPointF(cx, cy), r, r)
        p.fillPath(path, base)
        if self._primary:
            p.setPen(QPen(QColor(147, 197, 253, 80), 1.5))
        else:
            p.setPen(QPen(QColor(60, 72, 100), 1))
        p.drawPath(path)

        # Text / icon
        p.setPen(QColor(255, 255, 255) if self._primary else QColor(180, 195, 220))
        p.setFont(QFont('Arial', 13 if self._primary else 11))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())


# ─────────────────────────────────────────────────────────────
#  Preview Controls widget
# ─────────────────────────────────────────────────────────────
class PreviewControls(QWidget):
    """Premium transport controls bar."""

    play_clicked  = pyqtSignal()
    stop_clicked  = pyqtSignal()
    time_changed  = pyqtSignal(float)

    def __init__(self):
        super().__init__()
        self.is_playing     = False
        self.total_duration = 0.0
        self.current_time   = 0.0
        self._scrubbing     = False
        self.setFixedHeight(64)
        self.setStyleSheet("background: #080b0f;")
        self._setup_ui()

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Scrub bar ────────────────────────────────────────
        self.scrub = ScrubBar()
        self.scrub.value_changed.connect(self._on_scrub)
        self.scrub.scrub_started.connect(self._on_scrub_start)
        self.scrub.scrub_finished.connect(self._on_scrub_end)
        root.addWidget(self.scrub)

        # ── Controls row ─────────────────────────────────────
        bar = QWidget()
        bar.setStyleSheet(
            "background: qlineargradient(x1:0,y1:0,x2:0,y2:1,"
            "stop:0 #0d1117, stop:1 #080b0f);"
            "border-top: 1px solid #1e2330;"
        )
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(12, 4, 12, 4)
        bar_layout.setSpacing(8)

        # Skip to start
        self.skip_start_btn = IconBtn("⏮", "Go to start (Home)")
        self.skip_start_btn.clicked.connect(lambda: self.time_changed.emit(0))
        bar_layout.addWidget(self.skip_start_btn)

        # Step back
        self.step_back_btn = IconBtn("⏪", "Step back 1s")
        self.step_back_btn.clicked.connect(lambda: self.time_changed.emit(max(0, self.current_time - 1)))
        bar_layout.addWidget(self.step_back_btn)

        # Play / Pause
        self.play_btn = IconBtn("▶", "Play / Pause (Space)", size=40, primary=True)
        self.play_btn.clicked.connect(self.play_clicked)
        bar_layout.addWidget(self.play_btn)

        # Step forward
        self.step_fwd_btn = IconBtn("⏩", "Step forward 1s")
        self.step_fwd_btn.clicked.connect(lambda: self.time_changed.emit(min(self.total_duration, self.current_time + 1)))
        bar_layout.addWidget(self.step_fwd_btn)

        # Stop
        self.stop_btn = IconBtn("⏹", "Stop")
        self.stop_btn.clicked.connect(self.stop_clicked)
        bar_layout.addWidget(self.stop_btn)

        bar_layout.addSpacing(12)

        # Time display
        self.time_lbl = QLabel("00:00.00 / 00:00.00")
        self.time_lbl.setObjectName("timeLabel")
        self.time_lbl.setStyleSheet(
            "color: #e2e8f0; font-size: 12px; font-weight: 700; "
            "font-family: 'JetBrains Mono', 'Courier New', monospace; "
            "background: #161b22; border: 1px solid #30363d; border-radius: 6px; "
            "padding: 2px 10px; min-width: 140px;"
        )
        bar_layout.addWidget(self.time_lbl)

        bar_layout.addStretch()

        # Volume area
        vol_lbl = QLabel("🔊")
        vol_lbl.setStyleSheet("font-size: 13px; color: #6e7681;")
        bar_layout.addWidget(vol_lbl)

        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(80)
        self.volume_slider.setFixedWidth(80)
        self.volume_slider.setToolTip("Volume")
        bar_layout.addWidget(self.volume_slider)

        # FPS badge
        fps_lbl = QLabel("30 FPS")
        fps_lbl.setStyleSheet(
            "color: #3b82f6; font-size: 9px; font-weight: 700; "
            "background: #0d2040; border: 1px solid #1e3a70; border-radius: 4px; "
            "padding: 2px 7px;"
        )
        bar_layout.addWidget(fps_lbl)

        root.addWidget(bar, 1)

    # ── Signals from scrubber ──────────────────────────────────
    def _on_scrub_start(self):
        self._scrubbing = True

    def _on_scrub_end(self):
        self._scrubbing = False

    def _on_scrub(self, v: float):
        t = v * self.total_duration
        self.current_time = t
        self._update_label()
        self.time_changed.emit(t)

    # ── Public API ─────────────────────────────────────────────
    def set_playing(self, playing: bool):
        self.is_playing = playing
        self.play_btn.setText("⏸" if playing else "▶")
        self.play_btn.update()

    def set_duration(self, duration: float):
        self.total_duration = duration
        self._update_label()

    def set_time(self, time: float):
        self.current_time = time
        if not self._scrubbing and self.total_duration > 0:
            self.scrub.set_value(time / self.total_duration)
        self._update_label()

    def _update_label(self):
        cur = fmt_time(self.current_time)
        tot = fmt_time(self.total_duration)
        self.time_lbl.setText(f"{cur} / {tot}")

    # ── Legacy compat ──────────────────────────────────────────
    def on_slider_pressed(self):  self._scrubbing = True
    def on_slider_released(self): self._scrubbing = False
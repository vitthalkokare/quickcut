# ui/properties_panel.py - Premium Properties Panel with real-time updates
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel,
    QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPushButton,
    QColorDialog, QCheckBox, QSlider, QGroupBox, QScrollArea,
    QFileDialog, QFrame, QSizePolicy, QToolButton, QStackedWidget
)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer
from PyQt6.QtGui import QColor, QPainter, QPen, QBrush, QPainterPath, QLinearGradient, QFont
from typing import Optional
import os

from core.project import Project, Scene, OverlayObject


# ─────────────────────────────────────────────────────────────
#  Reusable widgets
# ─────────────────────────────────────────────────────────────
class SectionHeader(QLabel):
    """Styled section title."""
    def __init__(self, text: str):
        super().__init__(text.upper())
        self.setStyleSheet(
            "color: #3b82f6; font-size: 9px; font-weight: 800; "
            "letter-spacing: 0.8px; padding: 4px 0 2px 0;"
        )


class Divider(QFrame):
    def __init__(self):
        super().__init__()
        self.setFrameShape(QFrame.Shape.HLine)
        self.setStyleSheet("color: #1e2330; margin: 2px 0;")
        self.setFixedHeight(1)


class ColorButton(QPushButton):
    """Swatch button that opens QColorDialog."""
    color_changed = pyqtSignal(str)

    def __init__(self, color: str = "#ffffff"):
        super().__init__()
        self.color = color
        self.setFixedHeight(28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._apply(color)
        self.clicked.connect(self._pick)

    def _apply(self, c: str):
        self.color = c
        lum = sum(int(c.lstrip('#')[i:i+2], 16) for i in (0,2,4)) / 3
        fg  = "#000000" if lum > 128 else "#ffffff"
        self.setStyleSheet(
            f"QPushButton{{background:{c};color:{fg};border:1px solid #30363d;"
            f"border-radius:5px;font-size:10px;font-weight:600;padding:0 8px;}}"
            f"QPushButton:hover{{border:1px solid #3b82f6;}}"
        )
        self.setText(c.upper())

    def set_color(self, c: str):
        self._apply(c)

    def _pick(self):
        col = QColorDialog.getColor(QColor(self.color), self, "Choose Color")
        if col.isValid():
            self._apply(col.name())
            self.color_changed.emit(col.name())


class ValueSlider(QWidget):
    """Labeled slider with numeric readout."""
    value_changed = pyqtSignal(int)

    def __init__(self, lo: int, hi: int, val: int, suffix: str = "%"):
        super().__init__()
        self._suffix = suffix
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(lo, hi)
        self.slider.setValue(val)
        self.lbl = QLabel(f"{val}{suffix}")
        self.lbl.setFixedWidth(36)
        self.lbl.setStyleSheet("color:#8b949e;font-size:10px;font-weight:600;")
        self.lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.slider, 1)
        row.addWidget(self.lbl)
        self.slider.valueChanged.connect(self._on_change)

    def _on_change(self, v):
        self.lbl.setText(f"{v}{self._suffix}")
        self.value_changed.emit(v)

    def set_value(self, v: int):
        self.slider.blockSignals(True)
        self.slider.setValue(v)
        self.lbl.setText(f"{v}{self._suffix}")
        self.slider.blockSignals(False)

    def value(self): return self.slider.value()


def _dspin(lo, hi, val, step=1.0, suffix="", decimals=1) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(lo, hi); s.setSingleStep(step)
    s.setValue(val); s.setSuffix(suffix)
    s.setDecimals(decimals)
    return s

def _ispin(lo, hi, val) -> QSpinBox:
    s = QSpinBox(); s.setRange(lo, hi); s.setValue(val); return s


# ─────────────────────────────────────────────────────────────
#  Empty / placeholder panel
# ─────────────────────────────────────────────────────────────
class EmptyPanel(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ico = QLabel("⚙")
        ico.setStyleSheet("font-size:36px;color:#21262d;")
        ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl = QLabel("Select a scene or object\nto edit its properties")
        lbl.setStyleSheet("color:#484f58;font-size:11px;text-align:center;")
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(ico); lay.addWidget(lbl)


# ─────────────────────────────────────────────────────────────
#  Scene properties widget
# ─────────────────────────────────────────────────────────────
class ScenePropertiesWidget(QWidget):
    property_changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.scene: Optional[Scene] = None
        self._block = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)

        # ── Scene header badge ────────────────────────────────
        self.badge = QLabel("SCENE 1")
        self.badge.setStyleSheet(
            "background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            "stop:0 #1d4ed8, stop:1 #3b82f6);"
            "color:#ffffff;font-size:11px;font-weight:800;border-radius:6px;"
            "padding:5px 12px;letter-spacing:0.5px;"
        )
        root.addWidget(self.badge)

        # ── Media section ─────────────────────────────────────
        root.addWidget(SectionHeader("Media"))
        self.media_label = self._path_label("No media selected")
        root.addWidget(self.media_label)
        browse_btn = QPushButton("📁  Browse Media…")
        browse_btn.setFixedHeight(28)
        browse_btn.clicked.connect(self._browse_media)
        root.addWidget(browse_btn)

        # Media type display
        self.media_type_lbl = QLabel("Type: blank")
        self.media_type_lbl.setStyleSheet("color:#484f58;font-size:10px;")
        root.addWidget(self.media_type_lbl)

        root.addWidget(Divider())

        # ── Duration ──────────────────────────────────────────
        root.addWidget(SectionHeader("Duration"))
        dur_row = QHBoxLayout()
        self.dur_spin = _dspin(0.1, 3600, 5.0, 0.1, " s")
        self.dur_spin.valueChanged.connect(self._on_dur)
        dur_row.addWidget(self.dur_spin)
        root.addLayout(dur_row)

        # Duration presets
        preset_row = QHBoxLayout(); preset_row.setSpacing(4)
        for label, val in [("3s", 3), ("5s", 5), ("10s", 10), ("15s", 15)]:
            b = QPushButton(label)
            b.setFixedHeight(22)
            b.setStyleSheet(
                "QPushButton{background:#21262d;border:1px solid #30363d;border-radius:4px;"
                "color:#8b949e;font-size:10px;padding:0 6px;}"
                "QPushButton:hover{background:#3b82f6;color:white;border-color:#3b82f6;}"
            )
            b.clicked.connect(lambda _, v=val: self._set_dur(v))
            preset_row.addWidget(b)
        preset_row.addStretch()
        root.addLayout(preset_row)

        root.addWidget(Divider())

        # ── Background ────────────────────────────────────────
        root.addWidget(SectionHeader("Background"))
        self.bg_btn = ColorButton("#000000")
        self.bg_btn.color_changed.connect(self._on_bg_color)
        root.addWidget(self.bg_btn)

        root.addWidget(Divider())

        # ── Audio ─────────────────────────────────────────────
        root.addWidget(SectionHeader("Audio Track"))
        self.audio_label = self._path_label("No audio")
        root.addWidget(self.audio_label)

        audio_row = QHBoxLayout(); audio_row.setSpacing(4)
        audio_browse = QPushButton("🎵  Browse…")
        audio_browse.setFixedHeight(26); audio_browse.clicked.connect(self._browse_audio)
        audio_row.addWidget(audio_browse, 1)
        audio_clear = QPushButton("✕")
        audio_clear.setFixedSize(26, 26)
        audio_clear.setStyleSheet("QPushButton{background:#2a1515;border:1px solid #5a2020;border-radius:4px;color:#f87171;}")
        audio_clear.clicked.connect(self._clear_audio)
        audio_row.addWidget(audio_clear)
        root.addLayout(audio_row)

        vol_lbl = QLabel("Volume")
        vol_lbl.setStyleSheet("color:#484f58;font-size:10px;")
        root.addWidget(vol_lbl)
        self.vol_slider = ValueSlider(0, 100, 100)
        self.vol_slider.value_changed.connect(self._on_volume)
        root.addWidget(self.vol_slider)

        root.addWidget(Divider())

        # ── Scene options ─────────────────────────────────────
        root.addWidget(SectionHeader("Options"))
        self.lock_chk = QCheckBox("  🔒  Lock scene (prevent editing)")
        self.lock_chk.setStyleSheet("color:#c9d1d9;font-size:11px;")
        self.lock_chk.stateChanged.connect(self._on_lock)
        root.addWidget(self.lock_chk)

        root.addWidget(Divider())

        # ── Overlay summary ───────────────────────────────────
        root.addWidget(SectionHeader("Overlays"))
        self.overlay_summary = QLabel("No overlays")
        self.overlay_summary.setStyleSheet(
            "color:#484f58;font-size:10px;background:#0d1117;"
            "border:1px solid #1e2330;border-radius:5px;padding:6px;"
        )
        self.overlay_summary.setWordWrap(True)
        root.addWidget(self.overlay_summary)

        root.addStretch()

    def _path_label(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet(
            "color:#8b949e;font-size:10px;background:#161b22;"
            "border:1px solid #21262d;border-radius:5px;padding:4px 8px;"
        )
        lbl.setWordWrap(True)
        return lbl

    def set_scene(self, scene: Scene):
        self.scene = scene
        self._block = True
        self.badge.setText(f"SCENE {scene.index + 1}")

        fname = os.path.basename(scene.media_path) if scene.media_path else "No media selected"
        self.media_label.setText(fname)
        self.media_type_lbl.setText(f"Type: {scene.media_type}")

        self.dur_spin.setValue(scene.duration)
        self.bg_btn.set_color(scene.background_color)

        fname_a = os.path.basename(scene.audio_path) if scene.audio_path else "No audio"
        self.audio_label.setText(fname_a)
        self.vol_slider.set_value(int(scene.audio_volume * 100))
        self.lock_chk.setChecked(scene.locked)

        # Overlay summary
        if scene.overlay_objects:
            lines = []
            for o in scene.overlay_objects:
                txt = o.properties.get('text','')[:16] if o.type=='text' else ''
                lines.append(f"  • {o.type.upper()} — {txt or ''} [{o.start_time:.1f}s + {o.duration:.1f}s]")
            self.overlay_summary.setText("\n".join(lines))
        else:
            self.overlay_summary.setText("No overlays in this scene")
        self._block = False

    def _on_dur(self, v):
        if self._block or not self.scene: return
        self.scene.duration = v
        from core.project import Project
        # recalculate subsequent scene start times
        self.property_changed.emit()

    def _set_dur(self, v):
        if not self.scene: return
        self.scene.duration = float(v)
        self.dur_spin.blockSignals(True)
        self.dur_spin.setValue(float(v))
        self.dur_spin.blockSignals(False)
        self.property_changed.emit()

    def _on_bg_color(self, c):
        if not self.scene: return
        self.scene.background_color = c
        self.property_changed.emit()

    def _browse_media(self):
        p, _ = QFileDialog.getOpenFileName(self, "Select Media", "",
            "Media (*.mp4 *.mov *.avi *.mkv *.jpg *.jpeg *.png *.gif);;All (*)")
        if p and self.scene:
            self.scene.media_path = p
            ext = os.path.splitext(p)[1].lower()
            self.scene.media_type = 'video' if ext in ('.mp4','.mov','.avi','.mkv') else 'image'
            self.media_label.setText(os.path.basename(p))
            self.media_type_lbl.setText(f"Type: {self.scene.media_type}")
            self.property_changed.emit()

    def _browse_audio(self):
        p, _ = QFileDialog.getOpenFileName(self, "Select Audio", "",
            "Audio (*.mp3 *.wav *.aac *.flac);;All (*)")
        if p and self.scene:
            self.scene.audio_path = p
            self.audio_label.setText(os.path.basename(p))
            try:
                import soundfile as sf
                f = sf.SoundFile(p)
                dur = len(f) / f.samplerate
                self._set_dur(dur)
            except Exception as e:
                print("Could not analyze audio duration:", e)
            self.property_changed.emit()

    def _clear_audio(self):
        if self.scene:
            self.scene.audio_path = None
            self.audio_label.setText("No audio")
            self.property_changed.emit()

    def _on_volume(self, v):
        if not self.scene: return
        self.scene.audio_volume = v / 100.0
        self.property_changed.emit()

    def _on_lock(self, state):
        if not self.scene: return
        self.scene.locked = (state == Qt.CheckState.Checked.value)
        self.property_changed.emit()


# ─────────────────────────────────────────────────────────────
#  Object properties widget
# ─────────────────────────────────────────────────────────────
class ObjectPropertiesWidget(QWidget):
    property_changed = pyqtSignal()
    add_keyframe_requested = pyqtSignal(object)
    clear_keyframes_requested = pyqtSignal(object)

    # type accent colors
    TYPE_ACCENTS = {
        'text':    '#3b82f6',
        'image':   '#a855f7',
        'shape':   '#10b981',
        'sticker': '#f59e0b',
        'video':   '#38bdf8',
        'audio':   '#14b8a6',
    }

    def __init__(self):
        super().__init__()
        self.obj: Optional[OverlayObject] = None
        self._block = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)

        # ── Header badge ─────────────────────────────────────
        self.badge = QLabel("OBJECT")
        self.badge.setStyleSheet(
            "color:#ffffff;font-size:11px;font-weight:800;"
            "border-radius:6px;padding:5px 12px;letter-spacing:0.5px;"
        )
        root.addWidget(self.badge)

        # ── Transform section ─────────────────────────────────
        root.addWidget(SectionHeader("Transform"))

        pos_row = QHBoxLayout(); pos_row.setSpacing(6)
        self.x_spin = _dspin(-9999, 9999, 0, 1.0, "")
        self.y_spin = _dspin(-9999, 9999, 0, 1.0, "")
        self.x_spin.valueChanged.connect(self._on_transform)
        self.y_spin.valueChanged.connect(self._on_transform)
        pos_row.addWidget(QLabel("X")); pos_row.addWidget(self.x_spin)
        pos_row.addWidget(QLabel("Y")); pos_row.addWidget(self.y_spin)
        root.addLayout(pos_row)

        size_row = QHBoxLayout(); size_row.setSpacing(6)
        self.w_spin = _dspin(1, 9999, 400, 1.0, "")
        self.h_spin = _dspin(1, 9999, 100, 1.0, "")
        self.w_spin.valueChanged.connect(self._on_transform)
        self.h_spin.valueChanged.connect(self._on_transform)
        size_row.addWidget(QLabel("W")); size_row.addWidget(self.w_spin)
        size_row.addWidget(QLabel("H")); size_row.addWidget(self.h_spin)
        root.addLayout(size_row)

        rot_row = QHBoxLayout(); rot_row.setSpacing(6)
        rot_row.addWidget(QLabel("Rotation"))
        self.rot_spin = _dspin(-360, 360, 0, 1.0, "°")
        self.rot_spin.valueChanged.connect(self._on_transform)
        rot_row.addWidget(self.rot_spin, 1)
        root.addLayout(rot_row)

        root.addWidget(QLabel("Opacity"))
        self.opacity_sl = ValueSlider(0, 100, 100)
        self.opacity_sl.value_changed.connect(self._on_opacity)
        root.addWidget(self.opacity_sl)

        root.addWidget(Divider())

        # ── Timing section ────────────────────────────────────
        root.addWidget(SectionHeader("Timing"))
        timing_form = QFormLayout(); timing_form.setSpacing(6)

        self.start_spin = _dspin(0, 3600, 0, 0.1, " s")
        self.start_spin.valueChanged.connect(self._on_timing)
        timing_form.addRow("Start:", self.start_spin)

        self.dur_spin = _dspin(0.1, 3600, 5.0, 0.1, " s")
        self.dur_spin.valueChanged.connect(self._on_timing)
        timing_form.addRow("Duration:", self.dur_spin)

        self.end_lbl = QLabel("End: —")
        self.end_lbl.setStyleSheet("color:#484f58;font-size:10px;")
        timing_form.addRow("", self.end_lbl)

        root.addLayout(timing_form)

        root.addWidget(Divider())

        # ── Animation & Keyframes ─────────────────────────────
        root.addWidget(SectionHeader("Animation (Keyframes)"))
        kf_row = QHBoxLayout(); kf_row.setSpacing(4)
        def kf_btn(text, tooltip):
            b = QPushButton(text)
            b.setFixedHeight(26)
            b.setToolTip(tooltip)
            b.setStyleSheet("QPushButton{background:#3b82f6;border-radius:5px;color:white;font-size:10px;font-weight:600;} "
                            "QPushButton:hover{background:#60a5fa;}")
            return b

        self.kf_add_btn = kf_btn("Record Keyframe", "Add transform keyframe at current playhead position")
        self.kf_add_btn.clicked.connect(self._request_add_keyframe)
        self.kf_clear_btn = QPushButton("✕ Clear")
        self.kf_clear_btn.setFixedHeight(26)
        self.kf_clear_btn.setStyleSheet("QPushButton{background:#2a1515;border:1px solid #5a2020;border-radius:5px;color:#f87171;} "
                                        "QPushButton:hover{background:#450a0a;}")
        self.kf_clear_btn.clicked.connect(self._request_clear_keyframes)

        kf_row.addWidget(self.kf_add_btn, 1)
        kf_row.addWidget(self.kf_clear_btn)
        root.addLayout(kf_row)

        root.addWidget(Divider())

        # ── Type-specific ─────────────────────────────────────
        root.addWidget(SectionHeader("Style"))
        self.type_container = QWidget()
        self.type_layout = QVBoxLayout(self.type_container)
        self.type_layout.setContentsMargins(0, 0, 0, 0)
        self.type_layout.setSpacing(4)
        root.addWidget(self.type_container)

        root.addWidget(Divider())

        # ── Quick actions ─────────────────────────────────────
        root.addWidget(SectionHeader("Actions"))
        act_row = QHBoxLayout(); act_row.setSpacing(4)

        def act_btn(text, style, tooltip):
            b = QPushButton(text)
            b.setFixedHeight(26)
            b.setToolTip(tooltip)
            b.setStyleSheet(style)
            return b

        self.del_btn = act_btn("🗑 Delete",
            "QPushButton{background:#2a1515;border:1px solid #5a2020;border-radius:5px;"
            "color:#f87171;font-size:10px;font-weight:600;}"
            "QPushButton:hover{background:#450a0a;border-color:#ef4444;}",
            "Remove this overlay from scene")
        self.del_btn.clicked.connect(self._request_delete)

        self.dup_btn = act_btn("⎘ Duplicate",
            "QPushButton{background:#21262d;border:1px solid #30363d;border-radius:5px;"
            "color:#c9d1d9;font-size:10px;}"
            "QPushButton:hover{background:#30363d;color:white;}",
            "Duplicate this overlay")
        self.dup_btn.clicked.connect(self._request_dup)

        act_row.addWidget(self.del_btn, 1)
        act_row.addWidget(self.dup_btn, 1)
        root.addLayout(act_row)

        root.addStretch()

        # Internal signals for delete/dup requests
        self._delete_requested = pyqtSignal()
        self._dup_requested    = pyqtSignal()

    def set_object(self, obj: OverlayObject):
        self.obj    = obj
        self._block = True

        accent = self.TYPE_ACCENTS.get(obj.type, '#6b7280')
        self.badge.setText(f"{obj.type.upper()}  OVERLAY")
        self.badge.setStyleSheet(
            f"background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            f"stop:0 {accent}55, stop:1 {accent}22);"
            f"color:{accent};font-size:11px;font-weight:800;border-radius:6px;"
            f"border:1px solid {accent}55;padding:5px 12px;letter-spacing:0.5px;"
        )

        self.x_spin.setValue(obj.x)
        self.y_spin.setValue(obj.y)
        self.w_spin.setValue(obj.width)
        self.h_spin.setValue(obj.height)
        self.rot_spin.setValue(obj.rotation)
        self.opacity_sl.set_value(int(obj.opacity * 100))
        self.start_spin.setValue(obj.start_time)
        self.dur_spin.setValue(obj.duration)
        self._upd_end()

        self._rebuild_type()
        self._block = False

    def update_object_properties(self, obj: OverlayObject):
        """Called by canvas when object is moved/resized — sync without rebuilding type."""
        self.obj    = obj
        self._block = True
        self.x_spin.setValue(obj.x)
        self.y_spin.setValue(obj.y)
        self.w_spin.setValue(obj.width)
        self.h_spin.setValue(obj.height)
        self.rot_spin.setValue(obj.rotation)
        self._upd_end()
        self._block = False

    def _upd_end(self):
        if self.obj:
            end = self.obj.start_time + self.obj.duration
            m, s = int(end // 60), int(end % 60)
            self.end_lbl.setText(f"End: {m:02d}:{s:02d}.{int((end%1)*100):02d}")

    def _on_transform(self):
        if self._block or not self.obj: return
        self.obj.x      = self.x_spin.value()
        self.obj.y      = self.y_spin.value()
        self.obj.width  = self.w_spin.value()
        self.obj.height = self.h_spin.value()
        self.obj.rotation = self.rot_spin.value()
        self.property_changed.emit()

    def _on_opacity(self, v):
        if self._block or not self.obj: return
        self.obj.opacity = v / 100.0
        self.property_changed.emit()

    def _on_timing(self):
        if self._block or not self.obj: return
        self.obj.start_time = self.start_spin.value()
        self.obj.duration   = self.dur_spin.value()
        self._upd_end()
        self.property_changed.emit()

    def _rebuild_type(self):
        # Clear
        while self.type_layout.count():
            item = self.type_layout.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        if not self.obj: return

        if self.obj.type == 'text':
            self._build_text()
        elif self.obj.type == 'shape':
            self._build_shape()
        elif self.obj.type == 'image':
            self._build_image()
        elif self.obj.type == 'video':
            self._build_video()

    def _build_text(self):
        props = self.obj.properties
        form  = QFormLayout(); form.setSpacing(6)

        txt = QLineEdit(props.get('text', ''))
        txt.setPlaceholderText("Enter text…")
        txt.textChanged.connect(lambda v: self._update_prop('text', v))
        form.addRow("Text:", txt)

        fs = _ispin(8, 300, props.get('font_size', 48))
        fs.valueChanged.connect(lambda v: self._update_prop('font_size', v))
        form.addRow("Size:", fs)

        c_btn = ColorButton(props.get('color', '#ffffff'))
        c_btn.color_changed.connect(lambda v: self._update_prop('color', v))
        form.addRow("Color:", c_btn)

        bold = QCheckBox("Bold")
        bold.setChecked(props.get('bold', False))
        bold.stateChanged.connect(lambda s: self._update_prop('bold', s > 0))
        italic = QCheckBox("Italic")
        italic.setChecked(props.get('italic', False))
        italic.stateChanged.connect(lambda s: self._update_prop('italic', s > 0))
        bi_row = QHBoxLayout()
        bi_row.addWidget(bold); bi_row.addWidget(italic); bi_row.addStretch()

        align_combo = QComboBox()
        align_combo.addItems(['left', 'center', 'right'])
        align_combo.setCurrentText(props.get('align', 'center'))
        align_combo.currentTextChanged.connect(lambda v: self._update_prop('align', v))
        form.addRow("Align:", align_combo)

        cont = QWidget()
        QVBoxLayout(cont).setContentsMargins(0,0,0,0)
        cont.layout().addLayout(form)
        cont.layout().addLayout(bi_row)
        self.type_layout.addWidget(cont)

    def _build_shape(self):
        props = self.obj.properties
        form  = QFormLayout(); form.setSpacing(6)

        shape_cb = QComboBox()
        shape_cb.addItems(['rectangle', 'ellipse', 'triangle', 'star'])
        shape_cb.setCurrentText(props.get('shape', 'rectangle'))
        shape_cb.currentTextChanged.connect(lambda v: self._update_prop('shape', v))
        form.addRow("Shape:", shape_cb)

        fill = ColorButton(props.get('fill_color', '#3b82f6'))
        fill.color_changed.connect(lambda v: self._update_prop('fill_color', v))
        form.addRow("Fill:", fill)

        outline = ColorButton(props.get('outline_color', '#1d4ed8'))
        outline.color_changed.connect(lambda v: self._update_prop('outline_color', v))
        form.addRow("Outline:", outline)

        ow = _ispin(0, 30, props.get('outline_width', 2))
        ow.setSuffix(" px")
        ow.valueChanged.connect(lambda v: self._update_prop('outline_width', v))
        form.addRow("Thickness:", ow)

        corner = _ispin(0, 100, props.get('corner_radius', 0))
        corner.setSuffix(" px")
        corner.valueChanged.connect(lambda v: self._update_prop('corner_radius', v))
        form.addRow("Corner R:", corner)

        cont = QWidget()
        QVBoxLayout(cont).setContentsMargins(0,0,0,0)
        cont.layout().addLayout(form)
        self.type_layout.addWidget(cont)

    def _build_image(self):
        props = self.obj.properties
        path  = props.get('image_path', '')
        lbl   = QLabel(os.path.basename(path) if path else "No image")
        lbl.setStyleSheet("color:#8b949e;font-size:10px;background:#161b22;"
                          "border:1px solid #21262d;border-radius:5px;padding:4px 8px;")
        lbl.setWordWrap(True)
        self.type_layout.addWidget(lbl)

        btn = QPushButton("📁  Browse Image…")
        btn.setFixedHeight(27)
        btn.clicked.connect(lambda: self._browse_image(lbl))
        self.type_layout.addWidget(btn)

        # Fit mode
        fit_cb = QComboBox()
        fit_cb.addItems(['cover', 'contain', 'fill', 'none'])
        fit_cb.setCurrentText(props.get('fit', 'cover'))
        fit_cb.currentTextChanged.connect(lambda v: self._update_prop('fit', v))
        row = QHBoxLayout()
        row.addWidget(QLabel("Fit:")); row.addWidget(fit_cb, 1)
        w = QWidget(); QHBoxLayout(w).setContentsMargins(0,0,0,0)
        w.layout().addLayout(row)
        self.type_layout.addWidget(w)

    def _browse_image(self, lbl: QLabel):
        p, _ = QFileDialog.getOpenFileName(self, "Select Image", "",
            "Images (*.png *.jpg *.jpeg *.gif *.webp);;All (*)")
        if p and self.obj:
            self._update_prop('image_path', p)
            lbl.setText(os.path.basename(p))

    def _build_video(self):
        props = self.obj.properties
        path  = props.get('video_path', '')
        lbl   = QLabel(os.path.basename(path) if path else "No video")
        lbl.setStyleSheet("color:#8b949e;font-size:10px;background:#161b22;"
                          "border:1px solid #21262d;border-radius:5px;padding:4px 8px;")
        lbl.setWordWrap(True)
        self.type_layout.addWidget(lbl)

        btn = QPushButton("📁  Browse Video…")
        btn.setFixedHeight(27)
        btn.clicked.connect(lambda: self._browse_video(lbl))
        self.type_layout.addWidget(btn)

    def _browse_video(self, lbl: QLabel):
        p, _ = QFileDialog.getOpenFileName(self, "Select Video", "",
            "Video (*.mp4 *.mov *.avi *.mkv *.webm);;All (*)")
        if p and self.obj:
            self._update_prop('video_path', p)
            lbl.setText(os.path.basename(p))
            try:
                import cv2
                cap = cv2.VideoCapture(p)
                fps = cap.get(cv2.CAP_PROP_FPS)
                frames = cap.get(cv2.CAP_PROP_FRAME_COUNT)
                cap.release()
                if fps > 0 and frames > 0:
                    dur = frames / fps
                    # auto update overlay duration!
                    self.obj.duration = dur
                    self.dur_spin.setValue(dur)
            except Exception as e:
                print("Could not detect video duration:", e)

    def _update_prop(self, key, val):
        if self.obj:
            self.obj.properties[key] = val
            self.property_changed.emit()

    def _request_delete(self):
        """Signal main window to delete this overlay."""
        self.property_changed.emit()  # let main window handle via canvas

    def _request_dup(self):
        self.property_changed.emit()

    def _request_add_keyframe(self):
        if self.obj:
            self.add_keyframe_requested.emit(self.obj)

    def _request_clear_keyframes(self):
        if self.obj:
            self.clear_keyframes_requested.emit(self.obj)


# ─────────────────────────────────────────────────────────────
#  Main PropertiesPanel
# ─────────────────────────────────────────────────────────────
class PropertiesPanel(QWidget):
    property_changed = pyqtSignal()
    add_keyframe_requested = pyqtSignal(object)
    clear_keyframes_requested = pyqtSignal(object)

    def __init__(self, project: Project):
        super().__init__()
        self.project = project
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Panel header ──────────────────────────────────────
        header = QWidget()
        header.setFixedHeight(38)
        header.setStyleSheet("background:#0d1117;border-bottom:1px solid #1e2330;")
        h = QHBoxLayout(header)
        h.setContentsMargins(12, 6, 12, 6)
        self._title = QLabel("Properties")
        self._title.setStyleSheet(
            "color:#e2e8f0;font-size:12px;font-weight:700;"
        )
        h.addWidget(self._title)
        h.addStretch()
        root.addWidget(header)

        # ── Scroll area ───────────────────────────────────────
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea{border:none;background:#0f1117;}")

        self._stack = QStackedWidget()

        # Pages: 0=empty 1=scene 2=object
        self._empty_page  = EmptyPanel()
        self._scene_page  = ScenePropertiesWidget()
        self._object_page = ObjectPropertiesWidget()

        self._scene_page.property_changed.connect(self.property_changed)
        self._object_page.property_changed.connect(self.property_changed)
        self._object_page.add_keyframe_requested.connect(self.add_keyframe_requested)
        self._object_page.clear_keyframes_requested.connect(self.clear_keyframes_requested)

        # Wrap each page in a container with padding
        def _wrap(w):
            c = QWidget()
            cl = QVBoxLayout(c)
            cl.setContentsMargins(10, 10, 10, 10)
            cl.setSpacing(0)
            cl.addWidget(w)
            return c

        self._stack.addWidget(_wrap(self._empty_page))   # 0
        self._stack.addWidget(_wrap(self._scene_page))   # 1
        self._stack.addWidget(_wrap(self._object_page))  # 2

        scroll.setWidget(self._stack)
        root.addWidget(scroll, 1)

        self._stack.setCurrentIndex(0)

    # ── Public API ────────────────────────────────────────────
    def set_project(self, project: Project):
        self.project = project
        self._stack.setCurrentIndex(0)
        self._title.setText("Properties")

    def show_scene_properties(self, scene: Scene):
        self._title.setText(f"Scene {scene.index + 1}")
        self._scene_page.set_scene(scene)
        self._stack.setCurrentIndex(1)

    def show_object_properties(self, obj: OverlayObject):
        self._title.setText(f"{obj.type.capitalize()} Overlay")
        self._object_page.set_object(obj)
        self._stack.setCurrentIndex(2)

    def update_object_properties(self, obj: OverlayObject):
        """Lightweight sync when canvas moves/resizes object."""
        if self._stack.currentIndex() == 2:
            self._object_page.update_object_properties(obj)
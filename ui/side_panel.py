# ui/side_panel.py - Premium Side Panel with Media Library & Elements
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTabWidget,
                              QListWidget, QListWidgetItem, QPushButton, QLabel,
                              QScrollArea, QGridLayout, QFileDialog, QLineEdit,
                              QFrame, QSizePolicy, QToolButton, QMenu, QMessageBox)
from PyQt6.QtCore import (Qt, pyqtSignal, QMimeData, QUrl, QSize, QPoint,
                           QPropertyAnimation, QEasingCurve, QTimer)
from PyQt6.QtGui import (QDrag, QPixmap, QIcon, QColor, QPainter, QPainterPath,
                          QLinearGradient, QFont, QFontMetrics, QPen)
import os

from core.project import Project


# ─────────────────────────────────────────────────────────────
#  Media Card — thumbnail + insert / drag
# ─────────────────────────────────────────────────────────────
class MediaCard(QWidget):
    """Rich media card with thumbnail, name, insert button, and drag support."""

    insert_requested = pyqtSignal(str)   # filepath
    drag_started     = pyqtSignal(str)   # filepath

    # type colors
    TYPE_COLORS = {
        'video':  ('#1e3a5f', '#3b82f6'),
        'audio':  ('#1a3a2a', '#10b981'),
        'image':  ('#3b1f5f', '#a855f7'),
        'other':  ('#2a2a2a', '#6b7280'),
    }

    def __init__(self, filepath: str, parent=None):
        super().__init__(parent)
        self.filepath = filepath
        self.basename = os.path.basename(filepath)
        self.media_type = self._detect_type(filepath)
        self._hover = False
        self._drag_start: QPoint | None = None

        self.setFixedHeight(72)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip(filepath)
        self.setMouseTracking(True)

        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._setup_ui()

    def _detect_type(self, path: str) -> str:
        ext = os.path.splitext(path)[1].lower()
        if ext in ('.mp4', '.mov', '.avi', '.mkv', '.webm'): return 'video'
        if ext in ('.mp3', '.wav', '.aac', '.flac', '.ogg'): return 'audio'
        if ext in ('.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp'): return 'image'
        return 'other'

    def _setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(8)

        # Thumbnail / icon area
        self.thumb = QLabel()
        self.thumb.setFixedSize(56, 56)
        self.thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumb.setStyleSheet("border-radius: 6px;")
        self._load_thumbnail()
        layout.addWidget(self.thumb)

        # Info
        info_col = QVBoxLayout()
        info_col.setContentsMargins(0, 0, 0, 0)
        info_col.setSpacing(2)

        self.name_lbl = QLabel(self.basename)
        self.name_lbl.setStyleSheet("color: #e2e8f0; font-size: 11px; font-weight: 600;")
        self.name_lbl.setMaximumWidth(130)
        fm = QFontMetrics(self.name_lbl.font())
        self.name_lbl.setText(fm.elidedText(self.basename, Qt.TextElideMode.ElideRight, 130))
        info_col.addWidget(self.name_lbl)

        type_lbl = QLabel(self.media_type.upper())
        bg, fg = self.TYPE_COLORS.get(self.media_type, ('#2a2a2a', '#6b7280'))
        type_lbl.setStyleSheet(
            f"color: {fg}; font-size: 9px; font-weight: 700; "
            f"background: {bg}; border-radius: 3px; padding: 1px 5px; "
            f"letter-spacing: 0.5px;"
        )
        type_lbl.setFixedHeight(16)
        type_lbl.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        info_col.addWidget(type_lbl)

        info_col.addStretch()
        layout.addLayout(info_col, 1)

        # Insert button (appears on hover via paintEvent overlay)
        self.insert_btn = QPushButton("+ Insert")
        self.insert_btn.setObjectName("insertBtn")
        self.insert_btn.setFixedSize(58, 22)
        self.insert_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.insert_btn.setToolTip("Insert at playhead position")
        self.insert_btn.clicked.connect(lambda: self.insert_requested.emit(self.filepath))
        self.insert_btn.setVisible(False)
        layout.addWidget(self.insert_btn, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

    def _load_thumbnail(self):
        bg, _ = self.TYPE_COLORS.get(self.media_type, ('#2a2a2a', '#6b7280'))
        icons = {'video': '▶', 'audio': '♪', 'image': '🖼', 'other': '📄'}

        if self.media_type == 'image':
            try:
                pix = QPixmap(self.filepath).scaled(
                    56, 56,
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation
                )
                # crop center
                if pix.width() > 56:
                    pix = pix.copy((pix.width()-56)//2, 0, 56, 56)
                elif pix.height() > 56:
                    pix = pix.copy(0, (pix.height()-56)//2, 56, 56)
                self.thumb.setPixmap(pix)
                self.thumb.setStyleSheet(f"border-radius: 6px; border: 1px solid #30363d;")
                return
            except Exception:
                pass

        # Fallback icon
        self.thumb.setText(icons.get(self.media_type, '📄'))
        self.thumb.setStyleSheet(
            f"background: {bg}; border-radius: 6px; "
            f"font-size: 22px; border: 1px solid #30363d;"
        )

    def enterEvent(self, event):
        self._hover = True
        self.insert_btn.setVisible(True)
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.insert_btn.setVisible(False)
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.rect().adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(r.x(), r.y(), r.width(), r.height(), 8, 8)
        if self._hover:
            p.fillPath(path, QColor(30, 40, 60, 220))
            pen = QPen(QColor(59, 130, 246), 1)
        else:
            p.fillPath(path, QColor(22, 27, 34, 200))
            pen = QPen(QColor(30, 35, 48), 1)
        p.setPen(pen)
        p.drawPath(path)
        p.end()
        super().paintEvent(event)

    # ── Drag support ──────────────────────────────────────────
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start = event.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (self._drag_start and
                (event.pos() - self._drag_start).manhattanLength() > 10):
            self._start_drag()
            self._drag_start = None
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_start = None
        super().mouseReleaseEvent(event)

    def _start_drag(self):
        drag = QDrag(self)
        mime = QMimeData()
        mime.setText(self.filepath)
        mime.setUrls([QUrl.fromLocalFile(self.filepath)])
        drag.setMimeData(mime)

        # Drag pixmap
        pix = QPixmap(120, 36)
        pix.fill(QColor(59, 130, 246, 200))
        p = QPainter(pix)
        p.setPen(QColor(255, 255, 255))
        p.setFont(QFont('Arial', 9, QFont.Weight.Bold))
        fm = QFontMetrics(p.font())
        txt = fm.elidedText(self.basename, Qt.TextElideMode.ElideRight, 110)
        p.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, txt)
        p.end()
        drag.setPixmap(pix)
        drag.setHotSpot(QPoint(60, 18))
        drag.exec(Qt.DropAction.CopyAction)


# ─────────────────────────────────────────────────────────────
#  Media Library Tab
# ─────────────────────────────────────────────────────────────
class MediaLibraryTab(QWidget):
    """Premium media library with grid cards, search, insert & drag."""

    insert_at_playhead = pyqtSignal(str)   # insert media at current playhead
    media_dropped      = pyqtSignal(str, int)

    def __init__(self, project: Project):
        super().__init__()
        self.project = project
        self._setup_ui()
        self.refresh()

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(6)

        # ── Top bar ──────────────────────────────────────────
        top = QHBoxLayout()
        top.setSpacing(6)

        import_btn = QPushButton("⬆  Import")
        import_btn.setObjectName("importBtn")
        import_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        import_btn.clicked.connect(self._import_media)
        top.addWidget(import_btn)

        top.addStretch()

        view_btn = QToolButton()
        view_btn.setText("⊞")
        view_btn.setToolTip("Toggle grid/list view")
        view_btn.setStyleSheet("font-size: 16px; padding: 2px 6px;")
        top.addWidget(view_btn)
        root.addLayout(top)

        # ── Search bar ───────────────────────────────────────
        self.search = QLineEdit()
        self.search.setPlaceholderText("🔍  Search media…")
        self.search.textChanged.connect(self._filter)
        root.addWidget(self.search)

        # ── Hint label ───────────────────────────────────────
        hint = QLabel("Drag to canvas • Click + Insert to add at playhead")
        hint.setStyleSheet("color: #484f58; font-size: 9px; font-style: italic;")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(hint)

        # ── Separator ────────────────────────────────────────
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("color: #1e2330; margin: 0;")
        root.addWidget(line)

        # ── Scroll area with cards ────────────────────────────
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.cards_container = QWidget()
        self.cards_layout = QVBoxLayout(self.cards_container)
        self.cards_layout.setContentsMargins(0, 0, 0, 0)
        self.cards_layout.setSpacing(4)
        self.cards_layout.addStretch()

        self.scroll.setWidget(self.cards_container)
        root.addWidget(self.scroll, 1)

        # ── Empty state ───────────────────────────────────────
        self.empty_lbl = QLabel("No media imported.\nClick ⬆ Import to add files.")
        self.empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_lbl.setStyleSheet(
            "color: #484f58; font-size: 12px; padding: 20px;"
        )
        root.addWidget(self.empty_lbl)

    def refresh(self):
        """Rebuild all media cards."""
        # Remove existing cards (leave stretch at end)
        while self.cards_layout.count() > 1:
            item = self.cards_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        has_items = bool(self.project.media_library)
        self.empty_lbl.setVisible(not has_items)
        self.scroll.setVisible(has_items)

        for path in self.project.media_library:
            card = MediaCard(path)
            card.insert_requested.connect(self.insert_at_playhead)
            self.cards_layout.insertWidget(self.cards_layout.count() - 1, card)

    def _filter(self, text: str):
        for i in range(self.cards_layout.count() - 1):  # skip stretch
            w = self.cards_layout.itemAt(i).widget()
            if isinstance(w, MediaCard):
                w.setVisible(text.lower() in w.basename.lower())

    def _import_media(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Import Media", "",
            "Media Files (*.mp4 *.mov *.avi *.mkv *.mp3 *.wav *.aac "
            "*.jpg *.jpeg *.png *.gif *.bmp *.webp);;All Files (*)"
        )
        if paths:
            for p in paths:
                if p not in self.project.media_library:
                    self.project.media_library.append(p)
            self.refresh()


# ─────────────────────────────────────────────────────────────
#  Elements Tab
# ─────────────────────────────────────────────────────────────
class ElementButton(QWidget):
    """Fancy element button card."""
    clicked = pyqtSignal(str)

    GRADIENT_MAP = {
        'text':    ('#1f3460', '#3b82f6', '✦ Text'),
        'shape':   ('#3b1f5f', '#a855f7', '▪ Shape'),
        'sticker': ('#1a3a2a', '#10b981', '⭐ Sticker'),
        'image':   ('#3a2820', '#f97316', '🖼 Image'),
        'video':   ('#1e2d5a', '#60a5fa', '▶ Video Clip'),
        'audio':   ('#1a2a3a', '#0ea5e9', '♪ Audio'),
    }

    def __init__(self, key: str, parent=None):
        super().__init__(parent)
        self._key = key
        self._hover = False
        info = self.GRADIENT_MAP.get(key, ('#2a2a2a', '#8b949e', key.title()))
        self._bg_start, self._accent, self._label = info
        self.setFixedSize(90, 80)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"Add {key} element")

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.rect().adjusted(2, 2, -2, -2)
        path = QPainterPath()
        path.addRoundedRect(r.x(), r.y(), r.width(), r.height(), 10, 10)

        if self._hover:
            grad = QLinearGradient(0, 0, 0, r.height())
            grad.setColorAt(0, QColor(self._bg_start).lighter(130))
            grad.setColorAt(1, QColor(self._bg_start))
            p.fillPath(path, grad)
            p.setPen(QPen(QColor(self._accent), 1.5))
        else:
            p.fillPath(path, QColor(self._bg_start))
            p.setPen(QPen(QColor(30, 35, 48), 1))
        p.drawPath(path)

        # Icon area
        icon_rect_y = r.y() + 8
        p.setPen(QColor(self._accent))
        p.setFont(QFont('Arial', 16))
        icon_char = self._label.split()[0]
        p.drawText(r.x(), icon_rect_y, r.width(), 30,
                   Qt.AlignmentFlag.AlignCenter, icon_char)

        # Label
        p.setPen(QColor('#e2e8f0') if self._hover else QColor('#8b949e'))
        p.setFont(QFont('Arial', 9, QFont.Weight.Bold))
        words = self._label.split()
        name = ' '.join(words[1:]) if len(words) > 1 else self._label
        p.drawText(r.x(), icon_rect_y + 30, r.width(), 22,
                   Qt.AlignmentFlag.AlignCenter, name)
        p.end()

    def enterEvent(self, e):
        self._hover = True; self.update()
    def leaveEvent(self, e):
        self._hover = False; self.update()
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._key)


class ElementsTab(QWidget):
    element_selected = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        grid = QGridLayout(container)
        grid.setSpacing(8)
        grid.setContentsMargins(8, 8, 8, 8)

        elements = ['text', 'shape', 'sticker', 'image', 'video', 'audio']
        for idx, key in enumerate(elements):
            btn = ElementButton(key)
            btn.clicked.connect(self.element_selected)
            grid.addWidget(btn, idx // 2, idx % 2)

        grid.setRowStretch(len(elements) // 2 + 1, 1)
        scroll.setWidget(container)
        QVBoxLayout(self).addWidget(scroll)


# ─────────────────────────────────────────────────────────────
#  Simple list tabs (Transitions, Effects, Animations, AI)
# ─────────────────────────────────────────────────────────────
class SimpleListTab(QWidget):
    item_selected = pyqtSignal(str)

    def __init__(self, items: list[tuple[str, str]]):
        """items: list of (label, category_color)"""
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(4)

        search = QLineEdit()
        search.setPlaceholderText("🔍 Search…")
        root.addWidget(search)

        self.lst = QListWidget()
        self.lst.setSpacing(2)
        root.addWidget(self.lst)

        for label, color in items:
            item = QListWidgetItem(label)
            item.setForeground(QColor(color))
            self.lst.addItem(item)

        search.textChanged.connect(
            lambda t: [self.lst.item(i).setHidden(t.lower() not in self.lst.item(i).text().lower())
                       for i in range(self.lst.count())]
        )
        self.lst.itemClicked.connect(lambda it: self.item_selected.emit(it.text()))


class TransitionsTab(SimpleListTab):
    def __init__(self):
        super().__init__([
            ('⟶ Fade',        '#60a5fa'),
            ('◈ Dissolve',    '#a78bfa'),
            ('↦ Wipe Left',   '#34d399'),
            ('↧ Wipe Down',   '#34d399'),
            ('⊕ Zoom In',     '#f97316'),
            ('⊖ Zoom Out',    '#f97316'),
            ('↺ Spin',        '#fb7185'),
            ('⚡ Flash',       '#fbbf24'),
            ('〜 Slide Push',  '#38bdf8'),
            ('◐ Iris',        '#c084fc'),
        ])


class EffectsTab(SimpleListTab):
    def __init__(self):
        super().__init__([
            ('🌫 Blur',          '#94a3b8'),
            ('☀ Brightness',    '#fbbf24'),
            ('◑ Contrast',      '#94a3b8'),
            ('🎨 Saturation',   '#a855f7'),
            ('🎭 Hue Shift',    '#f97316'),
            ('🔆 Sharpen',      '#38bdf8'),
            ('📷 Vintage',      '#d97706'),
            ('⬛ Black & White','#6b7280'),
            ('🌈 LUT Apply',    '#c084fc'),
            ('✨ Glow',         '#fbbf24'),
            ('❄ Freeze Frame', '#38bdf8'),
            ('📡 Vignette',     '#94a3b8'),
        ])


class AnimationsTab(SimpleListTab):
    def __init__(self):
        super().__init__([
            ('↑ Fade In',       '#34d399'),
            ('↓ Fade Out',      '#fb7185'),
            ('← Slide In Left', '#60a5fa'),
            ('→ Slide In Right','#60a5fa'),
            ('⊕ Zoom In',       '#f97316'),
            ('⊖ Zoom Out',      '#f97316'),
            ('↺ Rotate CW',     '#a78bfa'),
            ('↻ Rotate CCW',    '#a78bfa'),
            ('⤢ Bounce',        '#fbbf24'),
            ('〜 Shake',         '#fb7185'),
            ('◐ Flip H',        '#38bdf8'),
            ('◑ Flip V',        '#38bdf8'),
        ])


class AITab(QWidget):
    def __init__(self):
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)

        badge = QLabel("✦ AI POWERED")
        badge.setStyleSheet(
            "color: #a855f7; font-size: 10px; font-weight: 800; "
            "background: #1a0a2e; border-radius: 4px; padding: 4px 10px; "
            "letter-spacing: 1px;"
        )
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(badge)

        features = [
            ("Auto Captions",        "🗒", "#3b82f6", False),
            ("Background Removal",   "✂", "#10b981", False),
            ("Object Tracking",      "🎯", "#f97316", False),
            ("Scene Detection",      "🔍", "#a855f7", False),
            ("Audio Enhancement",    "🎙", "#06b6d4", False),
            ("Smart Crop",           "⊞",  "#f59e0b", False),
            ("Auto Color Grade",     "🎨", "#ec4899", False),
        ]

        for name, icon, color, enabled in features:
            row = QHBoxLayout()
            ic = QLabel(icon)
            ic.setFixedWidth(24)
            ic.setStyleSheet(f"font-size: 16px; color: {color};")
            row.addWidget(ic)
            lbl = QLabel(name)
            lbl.setStyleSheet("color: #8b949e; font-size: 11px;")
            row.addWidget(lbl, 1)
            btn = QPushButton("Beta")
            btn.setStyleSheet(
                f"background: {color}22; color: {color}; border: 1px solid {color}44; "
                f"border-radius: 4px; padding: 2px 8px; font-size: 9px; font-weight: 700;"
            )
            btn.setFixedSize(46, 20)
            btn.setEnabled(False)
            row.addWidget(btn)
            root.addLayout(row)

        root.addStretch()


# ─────────────────────────────────────────────────────────────
#  Main Side Panel
# ─────────────────────────────────────────────────────────────
class SidePanel(QWidget):
    """Premium side panel with tabbed interface."""

    media_dropped     = pyqtSignal(str, int)
    element_added     = pyqtSignal(str)
    insert_at_playhead = pyqtSignal(str)   # NEW: insert media at current time

    transition_selected = pyqtSignal(str)
    effect_selected = pyqtSignal(str)
    animation_selected = pyqtSignal(str)

    def __init__(self, project: Project):
        super().__init__()
        self.project = project
        self.setMinimumWidth(240)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Header
        header = QWidget()
        header.setStyleSheet("background: #0d1117; border-bottom: 1px solid #1e2330;")
        hdr_layout = QHBoxLayout(header)
        hdr_layout.setContentsMargins(12, 8, 12, 8)
        title = QLabel("Library")
        title.setStyleSheet("color: #e2e8f0; font-size: 12px; font-weight: 700;")
        hdr_layout.addWidget(title)
        hdr_layout.addStretch()
        root.addWidget(header)

        # Tabs
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setTabPosition(QTabWidget.TabPosition.North)

        self.media_tab = MediaLibraryTab(project)
        self.media_tab.insert_at_playhead.connect(self.insert_at_playhead)
        self.media_tab.media_dropped.connect(self.media_dropped)
        self.tabs.addTab(self.media_tab, "Media")

        self.elements_tab = ElementsTab()
        self.elements_tab.element_selected.connect(self.element_added)
        self.tabs.addTab(self.elements_tab, "Elements")

        self.transitions_tab = TransitionsTab()
        self.transitions_tab.item_selected.connect(self.transition_selected)
        self.tabs.addTab(self.transitions_tab, "Transitions")

        self.effects_tab = EffectsTab()
        self.effects_tab.item_selected.connect(self.effect_selected)
        self.tabs.addTab(self.effects_tab, "Effects")

        self.animations_tab = AnimationsTab()
        self.animations_tab.item_selected.connect(self.animation_selected)
        self.tabs.addTab(self.animations_tab, "Animations")

        self.ai_tab = AITab()
        self.tabs.addTab(self.ai_tab, "AI")

        root.addWidget(self.tabs, 1)

    def set_project(self, project: Project):
        self.project = project
        self.media_tab.project = project
        self.media_tab.refresh()

    def refresh_media_library(self):
        self.media_tab.refresh()
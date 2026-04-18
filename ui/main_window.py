# ui/main_window.py - Main Application Window (Enhanced)
from PyQt6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                              QSplitter, QMenuBar, QMenu, QToolBar, QStatusBar,
                              QFileDialog, QMessageBox, QProgressDialog, QLabel,
                              QToolButton, QFrame, QSizePolicy)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QKeySequence, QIcon, QColor, QFont
import os

from core.project import Project
from core.renderer import VideoRenderer
from core.audio_engine import AudioEngine
from ui.canvas import Canvas
from ui.timeline import Timeline
from ui.side_panel import SidePanel
from ui.properties_panel import PropertiesPanel
from ui.preview_controls import PreviewControls


class MainWindow(QMainWindow):
    """Main application window — premium layout."""

    project_changed = pyqtSignal()

    def __init__(self):
        super().__init__()

        self.project = Project()
        self.audio_engine = AudioEngine(sample_rate=self.project.settings.sample_rate)
        self.current_time = 0.0
        self.is_playing   = False
        self.current_project_path = None

        self.setWindowTitle("CapPro — Untitled Project")
        self.setGeometry(80, 60, 1680, 960)

        self._load_stylesheet()
        self.setup_ui()
        self.setup_menu_bar()
        self.setup_toolbar()
        self.setup_status_bar()
        self.setup_shortcuts()
        self.connect_signals()

        # Playback timer (30 fps)
        self.playback_timer = QTimer()
        self.playback_timer.timeout.connect(self.update_playback)

        # Auto-save every 5 min
        self.autosave_timer = QTimer()
        self.autosave_timer.timeout.connect(self.auto_save)
        self.autosave_timer.start(300_000)

    # ── Stylesheet ─────────────────────────────────────────────
    def _load_stylesheet(self):
        qss_path = os.path.join(os.path.dirname(__file__), 'styles.qss')
        try:
            with open(qss_path) as f:
                self.setStyleSheet(f.read())
        except Exception:
            pass

    # ── UI Setup ───────────────────────────────────────────────
    def setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Workspace splitter (side | canvas | properties) ────
        workspace = QSplitter(Qt.Orientation.Horizontal)
        workspace.setHandleWidth(3)
        workspace.setStyleSheet(
            "QSplitter::handle { background: #1e2330; }"
            "QSplitter::handle:hover { background: #3b82f6; }"
        )

        # Left — side panel
        self.side_panel = SidePanel(self.project)
        self.side_panel.setMinimumWidth(220)
        self.side_panel.setMaximumWidth(380)
        workspace.addWidget(self.side_panel)

        # Centre — canvas + transport
        centre = QWidget()
        centre.setStyleSheet("background: #080b0f;")
        cl = QVBoxLayout(centre)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)

        self.canvas = Canvas(self.project)
        cl.addWidget(self.canvas, stretch=1)

        self.preview_controls = PreviewControls()
        cl.addWidget(self.preview_controls)

        workspace.addWidget(centre)

        # Right — properties panel
        self.properties_panel = PropertiesPanel(self.project)
        self.properties_panel.setMinimumWidth(230)
        self.properties_panel.setMaximumWidth(380)
        workspace.addWidget(self.properties_panel)

        workspace.setSizes([280, 1000, 280])
        root.addWidget(workspace, stretch=3)

        # ── Bottom divider ──────────────────────────────────────
        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setFixedHeight(2)
        divider.setStyleSheet("background: #1e2330;")
        root.addWidget(divider)

        # ── Timeline ────────────────────────────────────────────
        self.timeline = Timeline(self.project)
        self.timeline.setMinimumHeight(180)
        self.timeline.setMaximumHeight(400)
        root.addWidget(self.timeline, stretch=1)

    # ── Menu Bar ───────────────────────────────────────────────
    def setup_menu_bar(self):
        mb = self.menuBar()

        # File
        fm = mb.addMenu("&File")
        self._act(fm, "&New Project",       QKeySequence.StandardKey.New,  self.new_project)
        self._act(fm, "&Open Project…",     QKeySequence.StandardKey.Open, self.open_project)
        self._act(fm, "&Save Project",      QKeySequence.StandardKey.Save, self.save_project)
        self._act(fm, "Save Project &As…",  QKeySequence.StandardKey.SaveAs, self.save_project_as)
        fm.addSeparator()
        self._act(fm, "&Import Media…",     QKeySequence("Ctrl+I"),  self.import_media)
        fm.addSeparator()
        self._act(fm, "&Export Video…",     QKeySequence("Ctrl+E"),  self.export_video)
        fm.addSeparator()
        self._act(fm, "E&xit",              QKeySequence.StandardKey.Quit, self.close)

        # Edit
        em = mb.addMenu("&Edit")
        undo = self._act(em, "&Undo", QKeySequence.StandardKey.Undo, lambda: None)
        undo.setEnabled(False)
        redo = self._act(em, "&Redo", QKeySequence.StandardKey.Redo, lambda: None)
        redo.setEnabled(False)
        em.addSeparator()
        self._act(em, "Cu&t",    QKeySequence.StandardKey.Cut,    lambda: None)
        self._act(em, "&Copy",   QKeySequence.StandardKey.Copy,   lambda: None)
        self._act(em, "&Paste",  QKeySequence.StandardKey.Paste,  lambda: None)
        self._act(em, "&Delete", QKeySequence.StandardKey.Delete, lambda: None)

        # Project
        pm = mb.addMenu("&Project")
        self._act(pm, "Project &Settings…", None, self.show_project_settings)
        pm.addSeparator()
        ar_menu = pm.addMenu("Aspect &Ratio")
        for ratio in Project.ASPECT_RATIOS.keys():
            a = QAction(ratio, self)
            a.setCheckable(True)
            a.setChecked(ratio == self.project.settings.aspect_ratio)
            a.triggered.connect(lambda checked, r=ratio: self.set_aspect_ratio(r))
            ar_menu.addAction(a)

        # View
        vm = mb.addMenu("&View")
        ts = QAction("Toggle &Side Panel", self)
        ts.setCheckable(True); ts.setChecked(True)
        ts.triggered.connect(lambda: self.side_panel.setVisible(ts.isChecked()))
        vm.addAction(ts)
        tp = QAction("Toggle &Properties", self)
        tp.setCheckable(True); tp.setChecked(True)
        tp.triggered.connect(lambda: self.properties_panel.setVisible(tp.isChecked()))
        vm.addAction(tp)
        vm.addSeparator()
        self._act(vm, "Zoom &In",    QKeySequence.StandardKey.ZoomIn,  self.canvas.zoom_in)
        self._act(vm, "Zoom &Out",   QKeySequence.StandardKey.ZoomOut, self.canvas.zoom_out)
        self._act(vm, "Zoom to &Fit",QKeySequence("Ctrl+0"),           self.canvas.zoom_fit)
        self._act(vm, "Zoom &100%",  QKeySequence("Ctrl+1"),           self.canvas.zoom_100)

        # Help
        hm = mb.addMenu("&Help")
        self._act(hm, "&About", None, self.show_about)

    def _act(self, menu, label, shortcut, slot):
        a = QAction(label, self)
        if shortcut:
            a.setShortcut(shortcut)
        a.triggered.connect(slot)
        menu.addAction(a)
        return a

    # ── Toolbar ────────────────────────────────────────────────
    def setup_toolbar(self):
        tb = QToolBar("Main")
        tb.setMovable(False)
        tb.setIconSize(tb.iconSize())
        tb.setStyleSheet(
            "QToolBar { background: #0d1117; border-bottom: 1px solid #1e2330; "
            "padding: 3px 8px; spacing: 4px; }"
            "QToolButton { background: #21262d; border: 1px solid #30363d; "
            "border-radius: 6px; padding: 4px 12px; color: #c9d1d9; "
            "font-size: 11px; font-weight: 500; min-height: 26px; }"
            "QToolButton:hover { background: #30363d; color: white; }"
            "QToolButton:pressed { background: #161b22; }"
        )
        self.addToolBar(tb)

        def tbtn(label, tip, slot):
            b = QToolButton()
            b.setText(label)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            tb.addWidget(b)
            return b

        tbtn("⊕ New",     "New project  (Ctrl+N)", self.new_project)
        tbtn("📂 Open",   "Open project (Ctrl+O)", self.open_project)
        tbtn("💾 Save",   "Save project (Ctrl+S)", self.save_project)
        tb.addSeparator()
        tbtn("⬆ Import",  "Import media (Ctrl+I)", self.import_media)
        tb.addSeparator()

        # Aspect ratio badge
        self.ar_label = QLabel(f"  {self.project.settings.aspect_ratio}  ")
        self.ar_label.setStyleSheet(
            "color: #3b82f6; font-size: 10px; font-weight: 700; "
            "background: #0d2040; border: 1px solid #1e3a70; border-radius: 5px; "
            "padding: 2px 8px; margin: 0 4px;"
        )
        tb.addWidget(self.ar_label)
        tb.addSeparator()

        export_btn = QToolButton()
        export_btn.setText("⬇ Export")
        export_btn.setToolTip("Export video (Ctrl+E)")
        export_btn.setStyleSheet(
            "QToolButton { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            "stop:0 #1d4ed8, stop:1 #3b82f6); border: 1px solid #3b82f6; "
            "border-radius: 6px; padding: 4px 14px; color: white; "
            "font-weight: 700; font-size: 11px; min-height: 26px; }"
            "QToolButton:hover { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            "stop:0 #3b82f6, stop:1 #60a5fa); }"
        )
        export_btn.clicked.connect(self.export_video)
        tb.addWidget(export_btn)

    # ── Status Bar ─────────────────────────────────────────────
    def setup_status_bar(self):
        self.status_bar = QStatusBar()
        self.status_bar.setStyleSheet(
            "QStatusBar { background: #0d1117; color: #484f58; "
            "border-top: 1px solid #1e2330; font-size: 10px; }"
        )
        self.setStatusBar(self.status_bar)

        self.status_scene_lbl = QLabel("Scene: —")
        self.status_scene_lbl.setStyleSheet("color: #484f58; font-size: 10px; padding: 0 8px;")
        self.status_bar.addPermanentWidget(self.status_scene_lbl)

        self.status_time_lbl = QLabel("00:00.00")
        self.status_time_lbl.setStyleSheet(
            "color: #3b82f6; font-size: 10px; font-weight: 700; "
            "font-family: monospace; padding: 0 8px;"
        )
        self.status_bar.addPermanentWidget(self.status_time_lbl)

        self.status_bar.showMessage("Ready")

    # ── Shortcuts ──────────────────────────────────────────────
    def setup_shortcuts(self):
        spc = QAction(self)
        spc.setShortcut(QKeySequence(Qt.Key.Key_Space))
        spc.triggered.connect(self.toggle_playback)
        self.addAction(spc)

        home = QAction(self)
        home.setShortcut(QKeySequence(Qt.Key.Key_Home))
        home.triggered.connect(lambda: self.seek(0))
        self.addAction(home)

        end = QAction(self)
        end.setShortcut(QKeySequence(Qt.Key.Key_End))
        end.triggered.connect(lambda: self.seek(self.project.get_total_duration()))
        self.addAction(end)

        left = QAction(self)
        left.setShortcut(QKeySequence(Qt.Key.Key_Left))
        left.triggered.connect(lambda: self.seek(max(0, self.current_time - 1/30)))
        self.addAction(left)

        right = QAction(self)
        right.setShortcut(QKeySequence(Qt.Key.Key_Right))
        right.triggered.connect(lambda: self.seek(min(self.project.get_total_duration(), self.current_time + 1/30)))
        self.addAction(right)

    # ── Signals ────────────────────────────────────────────────
    def connect_signals(self):
        self.canvas.object_selected.connect(self.on_object_selected)
        self.canvas.object_moved.connect(self.on_object_moved)

        self.timeline.time_changed.connect(self.on_timeline_time_changed)
        self.timeline.scene_selected.connect(self.on_scene_selected)
        self.timeline.scene_added.connect(self.on_scene_added)
        self.timeline.obj_selected.connect(self.on_object_selected)

        # Side panel
        self.side_panel.media_dropped.connect(self.on_media_dropped)
        self.side_panel.element_added.connect(self.on_element_added)
        self.side_panel.insert_at_playhead.connect(self.on_insert_at_playhead)
        self.side_panel.transition_selected.connect(self.on_transition_selected)
        self.side_panel.effect_selected.connect(self.on_effect_selected)
        self.side_panel.animation_selected.connect(self.on_animation_selected)

        # Preview controls
        self.preview_controls.play_clicked.connect(self.toggle_playback)
        self.preview_controls.stop_clicked.connect(self.stop_playback)
        self.preview_controls.time_changed.connect(self.seek)

        # Properties — changes on panel update canvas+timeline in real-time
        self.properties_panel.property_changed.connect(self.on_property_changed)
        self.properties_panel.add_keyframe_requested.connect(self.on_add_keyframe)
        self.properties_panel.clear_keyframes_requested.connect(self.on_clear_keyframes)

        # Audio
        self.audio_engine.set_time_callback(self.on_audio_time_update)

    # ── Insert media at playhead ────────────────────────────────
    # -> Handled below with the new overlay insert style


    # ── Project operations ─────────────────────────────────────
    def new_project(self):
        r = QMessageBox.question(self, "New Project",
                                  "Save current project before creating new one?",
                                  QMessageBox.StandardButton.Yes |
                                  QMessageBox.StandardButton.No  |
                                  QMessageBox.StandardButton.Cancel)
        if r == QMessageBox.StandardButton.Yes:
            self.save_project()
        elif r == QMessageBox.StandardButton.Cancel:
            return
        self.project = Project()
        self.current_project_path = None
        self.refresh_all()
        self.setWindowTitle("CapPro — Untitled Project")
        self.status_bar.showMessage("New project created")

    def open_project(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open Project", "",
                                               "CapPro Files (*.ccp);;All Files (*)")
        if path:
            try:
                self.project = Project.load(path)
                self.current_project_path = path
                self.refresh_all()
                self.setWindowTitle(f"CapPro — {os.path.basename(path)}")
                self.status_bar.showMessage(f"Opened: {path}")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to open: {e}")

    def save_project(self):
        if self.current_project_path:
            try:
                self.project.save(self.current_project_path)
                self.status_bar.showMessage(f"Saved: {self.current_project_path}")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to save: {e}")
        else:
            self.save_project_as()

    def save_project_as(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save Project As", "",
                                               "CapPro Files (*.ccp);;All Files (*)")
        if path:
            if not path.endswith('.ccp'):
                path += '.ccp'
            try:
                self.project.save(path)
                self.current_project_path = path
                self.setWindowTitle(f"CapPro — {os.path.basename(path)}")
                self.status_bar.showMessage(f"Saved: {path}")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to save: {e}")

    def auto_save(self):
        if self.current_project_path:
            try:
                self.project.save(self.current_project_path + '.autosave')
            except Exception:
                pass

    def import_media(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Import Media", "",
            "Media Files (*.mp4 *.mov *.avi *.mkv *.mp3 *.wav *.aac "
            "*.jpg *.jpeg *.png *.gif *.bmp *.webp);;All Files (*)"
        )
        if paths:
            for p in paths:
                if p not in self.project.media_library:
                    self.project.media_library.append(p)
            self.side_panel.refresh_media_library()
            self.status_bar.showMessage(f"Imported {len(paths)} file(s)")

    def export_video(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export Video", "",
                                               "MP4 Video (*.mp4);;All Files (*)")
        if not path:
            return
        if not path.endswith('.mp4'):
            path += '.mp4'

        from ui.export_dialog import ExportDialog
        dialog = ExportDialog(self)
        if dialog.exec() != dialog.DialogCode.Accepted:
            return
        quality = dialog.get_quality()

        progress = QProgressDialog("Rendering video…", "Cancel", 0, 100, self)
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)

        # Use QThread to safely run renderer without blocking/crashing GUI
        from PyQt6.QtCore import QThread, pyqtSignal
        class ExportWorker(QThread):
            progress_updated = pyqtSignal(int)
            finished_success = pyqtSignal(str)
            finished_error = pyqtSignal(str)

            def __init__(self, project, filepath, qty):
                super().__init__()
                self.project = project
                self.filepath = filepath
                self.quality = qty
                self.renderer = VideoRenderer(project)
                self.renderer.set_progress_callback(self._on_progress)
                self.cancelled = False

            def _on_progress(self, pct):
                if self.cancelled:
                    raise Exception("Export cancelled by user")
                self.progress_updated.emit(int(pct))

            def run(self):
                try:
                    self.renderer.render_video(self.filepath, self.quality)
                    self.renderer.cleanup()
                    if not self.cancelled:
                        self.finished_success.emit(self.filepath)
                except Exception as e:
                    self.renderer.cleanup()
                    self.finished_error.emit(str(e))

        self.export_worker = ExportWorker(self.project, path, quality)
        
        def on_progress(val):
            progress.setValue(val)
            if progress.wasCanceled():
                self.export_worker.cancelled = True
                
        def on_success(p):
            progress.close()
            QMessageBox.information(self, "Export Complete", f"Video saved to:\n{p}")
            
        def on_error(err):
            progress.close()
            if "cancelled" not in err.lower():
                QMessageBox.critical(self, "Export Failed", err)

        self.export_worker.progress_updated.connect(on_progress)
        self.export_worker.finished_success.connect(on_success)
        self.export_worker.finished_error.connect(on_error)
        self.export_worker.start()

    # ── Playback ───────────────────────────────────────────────
    def toggle_playback(self):
        if self.is_playing: self.pause_playback()
        else: self.play()

    def play(self):
        if not self.project.scenes:
            return
        self.is_playing = True
        self.audio_engine.prepare_playback(self.project)
        self.audio_engine.play(self.current_time)
        self.playback_timer.start(33)
        self.preview_controls.set_playing(True)
        self.status_bar.showMessage("Playing…")

    def pause_playback(self):
        self.is_playing = False
        self.playback_timer.stop()
        self.audio_engine.pause()
        self.preview_controls.set_playing(False)
        self.status_bar.showMessage("Paused")

    def stop_playback(self):
        self.is_playing = False
        self.playback_timer.stop()
        self.audio_engine.stop()
        self.current_time = 0.0
        self.seek(0)
        self.preview_controls.set_playing(False)
        self.status_bar.showMessage("Stopped")

    def update_playback(self):
        if not self.is_playing:
            return
        self.current_time = self.audio_engine.get_current_time()
        if self.current_time >= self.project.get_total_duration():
            self.stop_playback()
            return
        self.canvas.render_at_time(self.current_time)
        self.timeline.set_playhead_position(self.current_time)
        self.preview_controls.set_time(self.current_time)
        self.status_time_lbl.setText(
            f"{int(self.current_time//60):02d}:{int(self.current_time%60):02d}"
        )

    def seek(self, time: float):
        self.current_time = max(0, min(time, self.project.get_total_duration()))
        if self.is_playing:
            self.audio_engine.seek(self.current_time)
        self.canvas.render_at_time(self.current_time)
        self.timeline.set_playhead_position(self.current_time)
        self.preview_controls.set_time(self.current_time)

    def on_audio_time_update(self, time: float):
        pass

    # ── Signal handlers ────────────────────────────────────────
    def on_timeline_time_changed(self, time: float):
        self.seek(time)

    def on_scene_selected(self, idx: int):
        if 0 <= idx < len(self.project.scenes):
            self.project.current_scene_index = idx
            scene = self.project.scenes[idx]
            self.properties_panel.show_scene_properties(scene)
            self.canvas.set_current_scene(scene)
            self.status_scene_lbl.setText(f"Scene: {idx+1}/{len(self.project.scenes)}")

    def on_scene_added(self):
        self.canvas.update()
        self.preview_controls.set_duration(self.project.get_total_duration())

    def on_object_selected(self, obj):
        if obj:
            self.properties_panel.show_object_properties(obj)
        elif self.project.current_scene_index < len(self.project.scenes):
            scene = self.project.scenes[self.project.current_scene_index]
            self.properties_panel.show_scene_properties(scene)

    def on_object_moved(self, obj, x, y):
        obj.x, obj.y = x, y
        self.properties_panel.update_object_properties(obj)

    def on_media_dropped(self, media_path: str, scene_index: int):
        if scene_index < len(self.project.scenes):
            scene = self.project.scenes[scene_index]
            scene.media_path = media_path
            ext = os.path.splitext(media_path)[1].lower()
            if ext in ('.mp4', '.mov', '.avi', '.mkv'):
                scene.media_type = 'video'
            elif ext in ('.jpg', '.jpeg', '.png', '.gif'):
                scene.media_type = 'image'
            self.timeline.rebuild()
            self.canvas.update()

    def on_element_added(self, element_type: str):
        from core.project import OverlayObject
        import uuid

        if self.project.current_scene_index >= len(self.project.scenes):
            QMessageBox.warning(self, "Warning", "Select a scene first")
            return

        scene = self.project.scenes[self.project.current_scene_index]

        overlay = OverlayObject(
            id=str(uuid.uuid4()),
            type=element_type,
            start_time=max(0, self.current_time - scene.start_time),
            duration=min(5.0, scene.duration),
            x=self.project.settings.width  // 4,
            y=self.project.settings.height // 4,
            width=self.project.settings.width  // 2,
            height=self.project.settings.height // 4,
            z_index=len(scene.overlay_objects)
        )
        if element_type == 'text':
            overlay.properties = {
                'text': 'Double click to edit',
                'font_size': 48, 'color': '#FFFFFF',
                'bold': False, 'italic': False
            }
        elif element_type == 'shape':
            overlay.properties = {
                'shape': 'rectangle',
                'fill_color': '#3b82f6',
                'outline_color': '#1d4ed8',
                'outline_width': 2
            }

        scene.add_overlay(overlay)
        self.canvas.update()
        self.timeline.rebuild()
        self.properties_panel.show_object_properties(overlay)

    def on_insert_at_playhead(self, filepath: str):
        from core.project import OverlayObject
        import uuid
        
        scene = self.project.get_scene_at_time(self.current_time)
        if not scene:
            if not self.project.scenes:
                QMessageBox.warning(self, "Warning", "Please add a scene first")
                return
            scene = self.project.scenes[-1]
            
        ext = os.path.splitext(filepath)[1].lower()
        if ext in ('.mp4', '.mov', '.avi', '.mkv', '.webm'):
            elem_type = 'video'
        elif ext in ('.mp3', '.wav', '.aac', '.flac', '.ogg'):
            elem_type = 'audio'
        else:
            elem_type = 'image'
            
        overlay = OverlayObject(
            id=str(uuid.uuid4()),
            type=elem_type,
            start_time=max(0, self.current_time - scene.start_time),
            duration=3.0,
            x=self.project.settings.width // 4,
            y=self.project.settings.height // 4,
            width=self.project.settings.width // 2,
            height=self.project.settings.height // 2,
            z_index=len(scene.overlay_objects)
        )
        
        if elem_type == 'image':
            overlay.properties = {'image_path': filepath, 'fit': 'cover'}
        elif elem_type == 'video':
            overlay.properties = {'video_path': filepath}
        elif elem_type == 'audio':
            overlay.properties = {'audio_path': filepath}

        scene.add_overlay(overlay)
        self.canvas.update()
        self.timeline.rebuild()
        self.properties_panel.show_object_properties(overlay)


    def on_property_changed(self):
        # Recompute scene start times (duration may have changed)
        self.project._recalculate_start_times()
        # Update canvas and timeline in real-time
        self.canvas.render_at_time(self.current_time)
        self.timeline.rebuild()
        # Refresh total duration readout
        total = self.project.get_total_duration()
        self.preview_controls.set_duration(total)

    def on_add_keyframe(self, obj):
        # Auto-keyframe logic: store current transform state at object's local time
        local_time = max(0, self.current_time - obj.start_time)
        
        # position keyframe
        self._inject_keyframe(obj, 'position', (obj.x, obj.y), local_time)
        # scale/size keyframe
        self._inject_keyframe(obj, 'scale', 1.0, local_time)  # approximate width via scale or just ignore scale and use custom size animation
        # rotation keyframe
        self._inject_keyframe(obj, 'rotation', obj.rotation, local_time)
        # opacity keyframe
        self._inject_keyframe(obj, 'opacity', obj.opacity, local_time)
        
        QMessageBox.information(self, "Keyframe", f"Recorded keyframe at {local_time:.2f}s")
        self.canvas.update()

    def _inject_keyframe(self, obj, prop, val, local_time):
        # Very simplified way to build segments for renderer `_apply_animations`
        # Because the renderer evaluates start_time->end_time segments
        # Find if we already have animations for this property
        anims = [a for a in obj.animations if a['property'] == prop]
        obj.animations = [a for a in obj.animations if a['property'] != prop]
        
        if not anims:
            # First keyframe does nothing on its own until a second one is added, 
            # but we can store it as a 0-duration segment or just a dummy marker.
            obj.animations.append({
                'property': prop, 'from': val, 'to': val, 
                'start_time': local_time, 'end_time': local_time + 0.001
            })
            return
            
        # We have an existing keyframe/segment. Just update the last segment to target this new value
        last = anims[-1]
        if local_time > last['start_time']:
            obj.animations.append({
                'property': prop, 'from': last['to'], 'to': val,
                'start_time': last['end_time'] if last['end_time'] != last['start_time'] + 0.001 else last['start_time'],
                'end_time': local_time, 'easing': 'ease-in-out'
            })
            # keep old ones as well (but maybe just keep the latest for simplicity)
            obj.animations.extend(anims)
            
        else:
            # Before the first — just reset for simplicity
            obj.animations.append({
                'property': prop, 'from': val, 'to': val, 
                'start_time': local_time, 'end_time': local_time + 0.001
            })

    def on_clear_keyframes(self, obj):
        obj.animations = []
        QMessageBox.information(self, "Keyframes Cleared", "All animations/keyframes cleared.")
        self.canvas.update()

    def on_transition_selected(self, trans_name: str):
        if self.project.current_scene_index >= len(self.project.scenes):
            return
        scene = self.project.scenes[self.project.current_scene_index]
        scene.transitions['in'] = {'type': trans_name.split()[-1].lower(), 'duration': 1.0}
        self.status_bar.showMessage(f"Applied Transition: {trans_name}")

    def on_effect_selected(self, effect_name: str):
        if self.project.current_scene_index >= len(self.project.scenes):
            return
        scene = self.project.scenes[self.project.current_scene_index]
        
        effect = None
        n = effect_name.lower()
        if "blur" in n:     effect = {'type': 'blur', 'radius': 5}
        elif "bright" in n: effect = {'type': 'brightness', 'factor': 1.2}
        elif "contrast" in n: effect = {'type': 'contrast', 'factor': 1.2}
        elif "saturat" in n: effect = {'type': 'saturation', 'factor': 1.5}
        
        if effect:
            scene.effects.append(effect)
            self.canvas.render_at_time(self.current_time)
            self.status_bar.showMessage(f"Applied Effect: {effect_name}")

    def on_animation_selected(self, anim_name: str):
        if not hasattr(self.canvas, 'selected_object') or not self.canvas.selected_object:
            QMessageBox.information(self, "Select Object", "Please select an object on the canvas first to apply an animation.")
            return

        obj = self.canvas.selected_object
        duration = min(1.0, obj.duration)
        
        anim = None
        if "Fade In" in anim_name:
            anim = {'property': 'opacity', 'from': 0.0, 'to': 1.0, 'start_time': 0, 'end_time': duration}
        elif "Fade Out" in anim_name:
            anim = {'property': 'opacity', 'from': 1.0, 'to': 0.0, 'start_time': obj.duration - duration, 'end_time': obj.duration}
        elif "Slide In Left" in anim_name:
            anim = {'property': 'position', 'from': (obj.x - 400, obj.y), 'to': (obj.x, obj.y), 'start_time': 0, 'end_time': duration}
        elif "Slide In Right" in anim_name:
            anim = {'property': 'position', 'from': (obj.x + 400, obj.y), 'to': (obj.x, obj.y), 'start_time': 0, 'end_time': duration}
        elif "Zoom In" in anim_name:
            anim = {'property': 'scale', 'from': 0.0, 'to': 1.0, 'start_time': 0, 'end_time': duration}
        elif "Zoom Out" in anim_name:
            anim = {'property': 'scale', 'from': 2.0, 'to': 1.0, 'start_time': 0, 'end_time': duration}
        elif "Rotate CW" in anim_name:
            anim = {'property': 'rotation', 'from': -360.0, 'to': obj.rotation, 'start_time': 0, 'end_time': duration}
        elif "Rotate CCW" in anim_name:
            anim = {'property': 'rotation', 'from': 360.0, 'to': obj.rotation, 'start_time': 0, 'end_time': duration}

        if anim:
            obj.animations = [a for a in obj.animations if a['property'] != anim['property']]
            obj.animations.append(anim)
            self.canvas.render_at_time(self.current_time)
            self.status_bar.showMessage(f"Applied Animation: {anim_name} to {obj.type.capitalize()}")




    # ── Misc ──────────────────────────────────────────────────
    def set_aspect_ratio(self, ratio: str):
        self.project.set_aspect_ratio(ratio)
        self.canvas.update_aspect_ratio()
        self.ar_label.setText(f"  {ratio}  ")
        self.timeline.rebuild()
        self.status_bar.showMessage(f"Aspect ratio: {ratio}")

    def show_project_settings(self):
        from ui.project_settings_dialog import ProjectSettingsDialog
        d = ProjectSettingsDialog(self.project, self)
        if d.exec() == d.DialogCode.Accepted:
            self.refresh_all()

    def show_about(self):
        QMessageBox.about(self, "About CapPro",
                          "CapPro — Professional Video Editor\n\n"
                          "Built with PyQt6 & FFmpeg\nVersion 2.0.0")

    def refresh_all(self):
        self.canvas.set_project(self.project)
        self.timeline.set_project(self.project)
        self.side_panel.set_project(self.project)
        self.properties_panel.set_project(self.project)
        self.preview_controls.set_duration(self.project.get_total_duration())
        self.audio_engine = AudioEngine(sample_rate=self.project.settings.sample_rate)
        self.ar_label.setText(f"  {self.project.settings.aspect_ratio}  ")

    def closeEvent(self, event):
        r = QMessageBox.question(self, "Exit",
                                  "Save project before exiting?",
                                  QMessageBox.StandardButton.Yes |
                                  QMessageBox.StandardButton.No  |
                                  QMessageBox.StandardButton.Cancel)
        if r == QMessageBox.StandardButton.Yes:
            self.save_project()
            event.accept()
        elif r == QMessageBox.StandardButton.No:
            event.accept()
        else:
            event.ignore()
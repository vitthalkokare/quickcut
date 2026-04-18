# ui/project_settings_dialog.py - Project Settings Dialog
from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QFormLayout, QComboBox, 
                              QSpinBox, QPushButton, QDialogButtonBox,
                              QGroupBox, QLabel, QFileDialog, QLineEdit)
from PyQt6.QtCore import Qt

from core.project import Project

class ProjectSettingsDialog(QDialog):
    """Project settings dialog"""
    
    def __init__(self, project: Project, parent=None):
        super().__init__(parent)
        self.project = project
        
        self.setWindowTitle("Project Settings")
        self.setModal(True)
        self.setMinimumWidth(500)
        
        self.setup_ui()
        self.load_settings()
        
    def setup_ui(self):
        layout = QVBoxLayout(self)
        
        # General settings
        general_group = QGroupBox("General")
        general_form = QFormLayout(general_group)
        
        self.name_edit = QLineEdit()
        general_form.addRow("Project Name:", self.name_edit)
        
        layout.addWidget(general_group)
        
        # Video settings
        video_group = QGroupBox("Video Settings")
        video_form = QFormLayout(video_group)
        
        self.aspect_ratio_combo = QComboBox()
        self.aspect_ratio_combo.addItems(list(Project.ASPECT_RATIOS.keys()))
        self.aspect_ratio_combo.currentTextChanged.connect(self.on_aspect_ratio_changed)
        video_form.addRow("Aspect Ratio:", self.aspect_ratio_combo)
        
        self.width_spin = QSpinBox()
        self.width_spin.setRange(320, 7680)
        self.width_spin.setSingleStep(2)
        video_form.addRow("Width:", self.width_spin)
        
        self.height_spin = QSpinBox()
        self.height_spin.setRange(240, 4320)
        self.height_spin.setSingleStep(2)
        video_form.addRow("Height:", self.height_spin)
        
        self.fps_spin = QSpinBox()
        self.fps_spin.setRange(1, 120)
        self.fps_spin.setValue(30)
        video_form.addRow("Frame Rate:", self.fps_spin)
        
        layout.addWidget(video_group)
        
        # Audio settings
        audio_group = QGroupBox("Audio Settings")
        audio_form = QFormLayout(audio_group)
        
        self.sample_rate_combo = QComboBox()
        self.sample_rate_combo.addItems(["44100", "48000", "96000"])
        self.sample_rate_combo.setCurrentIndex(1)
        audio_form.addRow("Sample Rate:", self.sample_rate_combo)
        
        layout.addWidget(audio_group)
        
        # Background music
        bg_music_group = QGroupBox("Background Music")
        bg_music_layout = QVBoxLayout(bg_music_group)
        
        self.bg_music_label = QLabel("No background music")
        bg_music_layout.addWidget(self.bg_music_label)
        
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self.browse_background_music)
        bg_music_layout.addWidget(browse_btn)
        
        layout.addWidget(bg_music_group)
        
        # Buttons
        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)
        
    def load_settings(self):
        """Load current project settings"""
        self.name_edit.setText(self.project.name)
        
        self.aspect_ratio_combo.setCurrentText(self.project.settings.aspect_ratio)
        self.width_spin.setValue(self.project.settings.width)
        self.height_spin.setValue(self.project.settings.height)
        self.fps_spin.setValue(self.project.settings.fps)
        self.sample_rate_combo.setCurrentText(str(self.project.settings.sample_rate))
        
        if self.project.settings.background_music:
            import os
            self.bg_music_label.setText(os.path.basename(self.project.settings.background_music))
        
    def on_aspect_ratio_changed(self, ratio):
        """Aspect ratio changed"""
        if ratio in Project.ASPECT_RATIOS:
            width, height = Project.ASPECT_RATIOS[ratio]
            self.width_spin.setValue(width)
            self.height_spin.setValue(height)
            
    def browse_background_music(self):
        """Browse for background music"""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Background Music",
            "",
            "Audio Files (*.mp3 *.wav *.aac);;All Files (*)"
        )
        
        if file_path:
            self.project.settings.background_music = file_path
            import os
            self.bg_music_label.setText(os.path.basename(file_path))
            
    def accept(self):
        """Save settings and close"""
        self.project.name = self.name_edit.text()
        self.project.settings.aspect_ratio = self.aspect_ratio_combo.currentText()
        self.project.settings.width = self.width_spin.value()
        self.project.settings.height = self.height_spin.value()
        self.project.settings.fps = self.fps_spin.value()
        self.project.settings.sample_rate = int(self.sample_rate_combo.currentText())
        
        super().accept()
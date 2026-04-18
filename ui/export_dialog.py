# ui/export_dialog.py - Export Settings Dialog
from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QFormLayout, QComboBox, 
                              QPushButton, QLabel, QGroupBox, QHBoxLayout,
                              QSpinBox, QDialogButtonBox)
from PyQt6.QtCore import Qt

class ExportDialog(QDialog):
    """Export settings dialog"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Export Video")
        self.setModal(True)
        self.setMinimumWidth(400)
        
        self.setup_ui()
        
    def setup_ui(self):
        layout = QVBoxLayout(self)
        
        # Quality settings
        quality_group = QGroupBox("Quality Settings")
        quality_form = QFormLayout(quality_group)
        
        self.quality_combo = QComboBox()
        self.quality_combo.addItems(["Low", "Medium", "High", "Ultra"])
        self.quality_combo.setCurrentIndex(2)  # Default to High
        self.quality_combo.currentTextChanged.connect(self.update_description)
        quality_form.addRow("Quality Preset:", self.quality_combo)
        
        self.description_label = QLabel()
        self.description_label.setWordWrap(True)
        quality_form.addRow("Description:", self.description_label)
        
        layout.addWidget(quality_group)
        
        # Resolution settings
        resolution_group = QGroupBox("Resolution")
        resolution_form = QFormLayout(resolution_group)
        
        self.resolution_combo = QComboBox()
        self.resolution_combo.addItems([
            "1920x1080 (Full HD)",
            "1280x720 (HD)",
            "3840x2160 (4K)",
            "Custom"
        ])
        resolution_form.addRow("Resolution:", self.resolution_combo)
        
        layout.addWidget(resolution_group)
        
        # Frame rate
        fps_group = QGroupBox("Frame Rate")
        fps_form = QFormLayout(fps_group)
        
        self.fps_combo = QComboBox()
        self.fps_combo.addItems(["24", "30", "60"])
        self.fps_combo.setCurrentIndex(1)  # Default to 30
        fps_form.addRow("FPS:", self.fps_combo)
        
        layout.addWidget(fps_group)
        
        # Buttons
        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)
        
        # Initial update
        self.update_description()
        
    def update_description(self):
        """Update quality description"""
        descriptions = {
            "Low": "Fast encoding, smaller file size. Good for previews and web sharing.",
            "Medium": "Balanced quality and file size. Suitable for most uses.",
            "High": "High quality output. Recommended for most projects.",
            "Ultra": "Maximum quality. Large file size, slow encoding."
        }
        
        quality = self.quality_combo.currentText()
        self.description_label.setText(descriptions.get(quality, ""))
        
    def get_quality(self) -> str:
        """Get selected quality preset"""
        return self.quality_combo.currentText().lower()
        
    def get_resolution(self) -> tuple:
        """Get selected resolution"""
        res_text = self.resolution_combo.currentText()
        if "1920x1080" in res_text:
            return (1920, 1080)
        elif "1280x720" in res_text:
            return (1280, 720)
        elif "3840x2160" in res_text:
            return (3840, 2160)
        return None
        
    def get_fps(self) -> int:
        """Get selected FPS"""
        return int(self.fps_combo.currentText())
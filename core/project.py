# core/project.py - Project Management & JSON Configuration
import json
import uuid
from datetime import datetime
from typing import List, Dict, Optional
from dataclasses import dataclass, asdict, field

@dataclass
class OverlayObject:
    """Overlay object (text, image, sticker, etc.)"""
    id: str
    type: str  # 'text', 'image', 'sticker', 'shape'
    start_time: float
    duration: float
    x: float
    y: float
    width: float
    height: float
    rotation: float = 0.0
    opacity: float = 1.0
    z_index: int = 0
    properties: Dict = field(default_factory=dict)
    animations: List[Dict] = field(default_factory=list)
    
    def to_dict(self):
        return asdict(self)
    
    @staticmethod
    def from_dict(data):
        return OverlayObject(**data)

@dataclass
class Scene:
    """Scene/Clip in timeline"""
    id: str
    index: int
    duration: float
    start_time: float
    media_path: Optional[str] = None
    media_type: str = 'blank'  # 'video', 'image', 'blank'
    background_color: str = '#000000'
    background_image: Optional[str] = None
    audio_path: Optional[str] = None
    audio_volume: float = 1.0
    overlay_objects: List[OverlayObject] = field(default_factory=list)
    effects: List[Dict] = field(default_factory=list)
    transitions: Dict = field(default_factory=dict)  # in/out transitions
    locked: bool = False
    
    def to_dict(self):
        data = asdict(self)
        data['overlay_objects'] = [obj.to_dict() for obj in self.overlay_objects]
        return data
    
    @staticmethod
    def from_dict(data):
        overlay_objects = [OverlayObject.from_dict(obj) for obj in data.pop('overlay_objects', [])]
        scene = Scene(**data)
        scene.overlay_objects = overlay_objects
        return scene
    
    def add_overlay(self, overlay: OverlayObject):
        """Add overlay object to scene"""
        self.overlay_objects.append(overlay)
        self.overlay_objects.sort(key=lambda x: x.z_index)
    
    def remove_overlay(self, overlay_id: str):
        """Remove overlay object from scene"""
        self.overlay_objects = [obj for obj in self.overlay_objects if obj.id != overlay_id]

@dataclass
class ProjectSettings:
    """Project settings"""
    width: int = 1920
    height: int = 1080
    fps: int = 30
    aspect_ratio: str = '16:9'
    sample_rate: int = 48000
    background_music: Optional[str] = None
    background_music_volume: float = 0.5

class Project:
    """Main project class"""
    
    ASPECT_RATIOS = {
        '16:9': (1920, 1080),
        '9:16': (1080, 1920),
        '1:1': (1080, 1080),
        '4:3': (1440, 1080),
        '21:9': (2560, 1080)
    }
    
    def __init__(self):
        self.id = str(uuid.uuid4())
        self.name = "Untitled Project"
        self.created_at = datetime.now().isoformat()
        self.modified_at = datetime.now().isoformat()
        self.settings = ProjectSettings()
        self.scenes: List[Scene] = []
        self.current_scene_index = 0
        self.media_library: List[str] = []
        
    def add_scene(self, scene: Scene):
        """Add scene to project"""
        scene.index = len(self.scenes)
        scene.start_time = self.get_total_duration()
        self.scenes.append(scene)
        self.modified_at = datetime.now().isoformat()
    
    def insert_scene(self, index: int, scene: Scene):
        """Insert scene at specific index"""
        self.scenes.insert(index, scene)
        self._reindex_scenes()
        self._recalculate_start_times()
        self.modified_at = datetime.now().isoformat()
    
    def remove_scene(self, index: int):
        """Remove scene by index"""
        if 0 <= index < len(self.scenes):
            self.scenes.pop(index)
            self._reindex_scenes()
            self._recalculate_start_times()
            self.modified_at = datetime.now().isoformat()
    
    def add_blank_scene(self, duration: float = 10.0):
        """Add blank scene with default duration"""
        scene = Scene(
            id=str(uuid.uuid4()),
            index=len(self.scenes),
            duration=duration,
            start_time=self.get_total_duration(),
            media_type='blank'
        )
        self.add_scene(scene)
        return scene
    
    def split_scene_objects_equally(self, scene_index: int):
        """Split scene duration equally among overlay objects"""
        if scene_index >= len(self.scenes):
            return
        
        scene = self.scenes[scene_index]
        if not scene.overlay_objects:
            return
        
        duration_per_object = scene.duration / len(scene.overlay_objects)
        
        for i, obj in enumerate(scene.overlay_objects):
            obj.start_time = i * duration_per_object
            obj.duration = duration_per_object
    
    def set_scene_duration_to_audio(self, scene_index: int):
        """Set scene duration to match its audio track"""
        if scene_index >= len(self.scenes):
            return
        
        scene = self.scenes[scene_index]
        if scene.audio_path:
            import soundfile as sf
            info = sf.info(scene.audio_path)
            scene.duration = info.duration
            self._recalculate_start_times()
    
    def get_total_duration(self) -> float:
        """Get total project duration"""
        return sum(scene.duration for scene in self.scenes)
    
    def get_scene_at_time(self, time: float) -> Optional[Scene]:
        """Get scene at specific time"""
        for scene in self.scenes:
            if scene.start_time <= time < scene.start_time + scene.duration:
                return scene
        return None
    
    def set_aspect_ratio(self, ratio: str):
        """Set project aspect ratio"""
        if ratio in self.ASPECT_RATIOS:
            self.settings.aspect_ratio = ratio
            self.settings.width, self.settings.height = self.ASPECT_RATIOS[ratio]
            self.modified_at = datetime.now().isoformat()
    
    def _reindex_scenes(self):
        """Reindex all scenes"""
        for i, scene in enumerate(self.scenes):
            scene.index = i
    
    def _recalculate_start_times(self):
        """Recalculate start times for all scenes"""
        current_time = 0
        for scene in self.scenes:
            scene.start_time = current_time
            current_time += scene.duration
    
    def to_dict(self) -> Dict:
        """Export project to dictionary"""
        return {
            'id': self.id,
            'name': self.name,
            'created_at': self.created_at,
            'modified_at': self.modified_at,
            'settings': asdict(self.settings),
            'scenes': [scene.to_dict() for scene in self.scenes],
            'media_library': self.media_library,
            'current_scene_index': self.current_scene_index
        }
    
    def save(self, filepath: str):
        """Save project to JSON file"""
        with open(filepath, 'w') as f:
            json.dump(self.to_dict(), f, indent=2)
    
    @staticmethod
    def load(filepath: str) -> 'Project':
        """Load project from JSON file"""
        with open(filepath, 'r') as f:
            data = json.load(f)
        
        project = Project()
        project.id = data['id']
        project.name = data['name']
        project.created_at = data['created_at']
        project.modified_at = data['modified_at']
        project.settings = ProjectSettings(**data['settings'])
        project.scenes = [Scene.from_dict(scene_data) for scene_data in data['scenes']]
        project.media_library = data.get('media_library', [])
        project.current_scene_index = data.get('current_scene_index', 0)
        
        return project
# core/keyframes.py - Keyframe Animation System
from typing import List, Dict, Any
from dataclasses import dataclass
import math

@dataclass
class Keyframe:
    """Single keyframe"""
    time: float
    value: Any
    easing: str = 'linear'  # linear, ease-in, ease-out, ease-in-out

class KeyframeTrack:
    """Track of keyframes for a property"""
    
    def __init__(self, property_name: str):
        self.property_name = property_name
        self.keyframes: List[Keyframe] = []
        
    def add_keyframe(self, time: float, value: Any, easing: str = 'linear'):
        """Add keyframe"""
        # Remove existing keyframe at same time
        self.keyframes = [kf for kf in self.keyframes if kf.time != time]
        
        # Add new keyframe
        self.keyframes.append(Keyframe(time, value, easing))
        
        # Sort by time
        self.keyframes.sort(key=lambda kf: kf.time)
        
    def remove_keyframe(self, time: float):
        """Remove keyframe at time"""
        self.keyframes = [kf for kf in self.keyframes if kf.time != time]
        
    def get_value_at_time(self, time: float) -> Any:
        """Get interpolated value at time"""
        if not self.keyframes:
            return None
        
        # Before first keyframe
        if time <= self.keyframes[0].time:
            return self.keyframes[0].value
        
        # After last keyframe
        if time >= self.keyframes[-1].time:
            return self.keyframes[-1].value
        
        # Find surrounding keyframes
        for i in range(len(self.keyframes) - 1):
            kf1 = self.keyframes[i]
            kf2 = self.keyframes[i + 1]
            
            if kf1.time <= time <= kf2.time:
                # Calculate progress
                progress = (time - kf1.time) / (kf2.time - kf1.time)
                
                # Apply easing
                eased_progress = self._apply_easing(progress, kf2.easing)
                
                # Interpolate
                return self._interpolate(kf1.value, kf2.value, eased_progress)
        
        return None
        
    def _apply_easing(self, t: float, easing: str) -> float:
        """Apply easing function"""
        if easing == 'ease-in':
            return t * t
        elif easing == 'ease-out':
            return 1 - (1 - t) * (1 - t)
        elif easing == 'ease-in-out':
            return 3 * t * t - 2 * t * t * t
        else:  # linear
            return t
            
    def _interpolate(self, v1: Any, v2: Any, t: float) -> Any:
        """Interpolate between values"""
        if isinstance(v1, (int, float)) and isinstance(v2, (int, float)):
            return v1 + (v2 - v1) * t
        elif isinstance(v1, tuple) and isinstance(v2, tuple):
            # Interpolate tuples (e.g., positions)
            return tuple(a + (b - a) * t for a, b in zip(v1, v2))
        else:
            # No interpolation, return nearest
            return v1 if t < 0.5 else v2

class AnimationController:
    """Manage multiple keyframe tracks"""
    
    def __init__(self):
        self.tracks: Dict[str, KeyframeTrack] = {}
        
    def add_track(self, property_name: str) -> KeyframeTrack:
        """Add animation track"""
        if property_name not in self.tracks:
            self.tracks[property_name] = KeyframeTrack(property_name)
        return self.tracks[property_name]
        
    def get_track(self, property_name: str) -> KeyframeTrack:
        """Get animation track"""
        return self.tracks.get(property_name)
        
    def get_values_at_time(self, time: float) -> Dict[str, Any]:
        """Get all animated values at time"""
        return {
            name: track.get_value_at_time(time)
            for name, track in self.tracks.items()
        }
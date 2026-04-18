# core/audio_engine.py - Robust Audio Engine with Frame-Sync
import numpy as np
import sounddevice as sd
import soundfile as sf
from typing import List, Optional, Callable
import threading
import queue

class AudioEngine:
    """Professional audio playback engine synchronized with video frames"""
    
    def __init__(self, sample_rate: int = 48000):
        self.sample_rate = sample_rate
        self.is_playing = False
        self.current_time = 0.0
        self.audio_queue = queue.Queue(maxsize=10)
        self.stream: Optional[sd.OutputStream] = None
        self.lock = threading.Lock()
        self.time_callback: Optional[Callable] = None
        
    def set_time_callback(self, callback: Callable):
        """Set callback for time updates"""
        self.time_callback = callback
    
    def load_audio_segment(self, audio_path: str, start: float, duration: float, volume: float = 1.0) -> np.ndarray:
        """Load audio segment from file"""
        try:
            data, sr = sf.read(audio_path)
            
            # Resample if necessary
            if sr != self.sample_rate:
                from scipy import signal
                num_samples = int(len(data) * self.sample_rate / sr)
                data = signal.resample(data, num_samples)
            
            # Convert to stereo if mono
            if len(data.shape) == 1:
                data = np.stack([data, data], axis=1)
            
            # Extract segment
            start_sample = int(start * self.sample_rate)
            end_sample = int((start + duration) * self.sample_rate)
            segment = data[start_sample:end_sample]
            
            # Apply volume
            segment = segment * volume
            
            return segment.astype(np.float32)
        except Exception as e:
            print(f"Error loading audio: {e}")
            # Return silence
            num_samples = int(duration * self.sample_rate)
            return np.zeros((num_samples, 2), dtype=np.float32)
    
    def mix_audio_tracks(self, tracks: List[np.ndarray]) -> np.ndarray:
        """Mix multiple audio tracks"""
        if not tracks:
            return np.array([[0.0, 0.0]])
        
        # Find max length
        max_length = max(len(track) for track in tracks)
        
        # Pad all tracks to same length
        padded_tracks = []
        for track in tracks:
            if len(track) < max_length:
                padding = np.zeros((max_length - len(track), 2), dtype=np.float32)
                track = np.vstack([track, padding])
            padded_tracks.append(track)
        
        # Sum tracks
        mixed = np.sum(padded_tracks, axis=0)
        
        # Normalize to prevent clipping
        max_val = np.abs(mixed).max()
        if max_val > 1.0:
            mixed = mixed / max_val
        
        return mixed.astype(np.float32)
    
    def prepare_playback(self, project):
        """Prepare audio for playback from project"""
        from core.project import Project
        
        total_duration = project.get_total_duration()
        num_samples = int(total_duration * self.sample_rate)
        
        # Create master audio buffer
        master_audio = np.zeros((num_samples, 2), dtype=np.float32)
        
        # Add background music
        if project.settings.background_music:
            bg_audio = self.load_audio_segment(
                project.settings.background_music,
                0,
                total_duration,
                project.settings.background_music_volume
            )
            master_audio[:len(bg_audio)] += bg_audio
        
        # Add scene audio
        for scene in project.scenes:
            if scene.audio_path:
                scene_audio = self.load_audio_segment(
                    scene.audio_path,
                    0,
                    scene.duration,
                    scene.audio_volume
                )
                
                start_sample = int(scene.start_time * self.sample_rate)
                end_sample = start_sample + len(scene_audio)
                master_audio[start_sample:end_sample] += scene_audio
        
        # Normalize
        max_val = np.abs(master_audio).max()
        if max_val > 1.0:
            master_audio = master_audio / max_val
        
        self.master_audio = master_audio
        self.total_samples = len(master_audio)
    
    def play(self, start_time: float = 0.0):
        """Start audio playback"""
        if self.is_playing:
            return
        
        self.current_time = start_time
        self.current_sample = int(start_time * self.sample_rate)
        self.is_playing = True
        
        def audio_callback(outdata, frames, time, status):
            if status:
                print(f"Audio status: {status}")
            
            with self.lock:
                if not self.is_playing:
                    outdata.fill(0)
                    return
                
                end_sample = self.current_sample + frames
                
                if end_sample > self.total_samples:
                    # Reached end
                    remaining = self.total_samples - self.current_sample
                    if remaining > 0:
                        outdata[:remaining] = self.master_audio[self.current_sample:self.total_samples]
                        outdata[remaining:] = 0
                    else:
                        outdata.fill(0)
                    self.is_playing = False
                else:
                    outdata[:] = self.master_audio[self.current_sample:end_sample]
                
                self.current_sample = end_sample
                self.current_time = self.current_sample / self.sample_rate
                
                # Time callback
                if self.time_callback:
                    self.time_callback(self.current_time)
        
        self.stream = sd.OutputStream(
            samplerate=self.sample_rate,
            channels=2,
            callback=audio_callback,
            blocksize=1024
        )
        self.stream.start()
    
    def pause(self):
        """Pause audio playback"""
        self.is_playing = False
        if self.stream:
            self.stream.stop()
            self.stream.close()
            self.stream = None
    
    def stop(self):
        """Stop audio playback"""
        self.is_playing = False
        self.current_time = 0.0
        self.current_sample = 0
        
        if self.stream:
            self.stream.stop()
            self.stream.close()
            self.stream = None
    
    def seek(self, time: float):
        """Seek to specific time"""
        was_playing = self.is_playing
        
        if was_playing:
            self.pause()
        
        with self.lock:
            self.current_time = time
            self.current_sample = int(time * self.sample_rate)
        
        if was_playing:
            self.play(time)
    
    def get_current_time(self) -> float:
        """Get current playback time"""
        with self.lock:
            return self.current_time
# core/renderer.py - FFmpeg-based Rendering Engine
import os
import subprocess
import tempfile
import json
from typing import List, Optional
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import ffmpeg
from core.project import Project, Scene, OverlayObject

class VideoRenderer:
    """Professional video renderer using FFmpeg"""
    
    def __init__(self, project: Project):
        self.project = project
        self.temp_dir = tempfile.mkdtemp(prefix='capcut_render_')
        self.progress_callback = None
        
    def set_progress_callback(self, callback):
        """Set callback for rendering progress"""
        self.progress_callback = callback
    
    def render_scene_frame(self, scene: Scene, frame_time: float) -> np.ndarray:
        """Render single frame of a scene"""
        width = self.project.settings.width
        height = self.project.settings.height
        
        # Create base frame
        if scene.media_type == 'video' and scene.media_path:
            frame = self._get_video_frame(scene.media_path, frame_time)
            frame = cv2.resize(frame, (width, height))
        elif scene.media_type == 'image' and scene.media_path:
            frame = cv2.imread(scene.media_path)
            frame = cv2.resize(frame, (width, height))
        else:
            # Blank frame
            color = self._hex_to_bgr(scene.background_color)
            frame = np.full((height, width, 3), color, dtype=np.uint8)
        
        # Convert to PIL for overlay rendering
        frame_pil = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        
        # Render overlay objects
        for obj in scene.overlay_objects:
            if obj.start_time <= frame_time < obj.start_time + obj.duration:
                frame_pil = self._render_overlay(frame_pil, obj, frame_time - obj.start_time)
        
        # Apply effects
        for effect in scene.effects:
            frame_pil = self._apply_effect(frame_pil, effect)
        
        # Convert back to OpenCV format
        frame = cv2.cvtColor(np.array(frame_pil), cv2.COLOR_RGB2BGR)
        
        return frame
    
    def _render_overlay(self, frame: Image.Image, obj: OverlayObject, local_time: float) -> Image.Image:
        """Render overlay object on frame"""
        overlay = Image.new('RGBA', frame.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        
        # Apply animations
        x, y, width, height, rotation, opacity = self._apply_animations(
            obj, local_time
        )
        
        if obj.type == 'text':
            self._render_text_overlay(draw, obj, x, y, width, height, opacity)
        elif obj.type == 'image':
            self._render_image_overlay(overlay, obj, x, y, width, height, rotation, opacity)
        elif obj.type == 'video':
            self._render_video_overlay(overlay, obj, x, y, width, height, rotation, opacity, local_time)
        elif obj.type == 'shape':
            self._render_shape_overlay(draw, obj, x, y, width, height, opacity)
        
        # Composite overlay onto frame
        frame = frame.convert('RGBA')
        frame = Image.alpha_composite(frame, overlay)
        
        return frame.convert('RGB')
    
    def _render_text_overlay(self, draw, obj, x, y, width, height, opacity):
        """Render text overlay"""
        text = obj.properties.get('text', 'Text')
        font_size = obj.properties.get('font_size', 48)
        font_color = obj.properties.get('color', '#FFFFFF')
        
        try:
            font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', font_size)
        except:
            font = ImageFont.load_default()
        
        # Convert opacity
        color_rgba = self._hex_to_rgba(font_color, opacity)
        
        # Calculate text position (centered)
        bbox = draw.textbbox((0, 0), text, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]
        
        text_x = x + (width - text_width) / 2
        text_y = y + (height - text_height) / 2
        
        draw.text((text_x, text_y), text, font=font, fill=color_rgba)
    
    def _render_image_overlay(self, overlay, obj, x, y, width, height, rotation, opacity):
        """Render image overlay"""
        if 'image_path' not in obj.properties:
            return
        
        try:
            w, h = max(1, int(width)), max(1, int(height))
            img = Image.open(obj.properties['image_path']).convert('RGBA')
            img = img.resize((w, h), Image.Resampling.LANCZOS)
            
            # Apply rotation
            if rotation != 0:
                img = img.rotate(rotation, expand=True)
            
            # Apply opacity
            if opacity < 1.0:
                alpha = img.split()[3]
                alpha = alpha.point(lambda p: int(p * opacity))
                img.putalpha(alpha)
            
            # Paste onto overlay
            overlay.paste(img, (int(x), int(y)), img)
        except Exception as e:
            print(f"Error rendering image overlay: {e}")
            
    def _render_video_overlay(self, overlay, obj, x, y, width, height, rotation, opacity, local_time):
        if 'video_path' not in obj.properties:
            return
            
        try:
            w, h = max(1, int(width)), max(1, int(height))
            
            # Extract frame at local_time using video length or fallback to 0
            cap = cv2.VideoCapture(obj.properties['video_path'])
            # We must offset by start_time inside the video if we wanted trims, but let's assume it starts at 0 
            cap.set(cv2.CAP_PROP_POS_MSEC, local_time * 1000)
            ret, v_frame = cap.read()
            cap.release()
            
            if not ret:
                return
                
            v_frame = cv2.cvtColor(v_frame, cv2.COLOR_BGR2RGBA)
            img = Image.fromarray(v_frame)
            img = img.resize((w, h), Image.Resampling.LANCZOS)
            
            if rotation != 0:
                img = img.rotate(rotation, expand=True)
                
            if opacity < 1.0:
                alpha = img.split()[3]
                alpha = alpha.point(lambda p: int(p * opacity))
                img.putalpha(alpha)
                
            overlay.paste(img, (int(x), int(y)), img)
        except Exception as e:
            print(f"Error rendering video overlay: {e}")
    
    def _render_shape_overlay(self, draw, obj, x, y, width, height, opacity):
        """Render shape overlay"""
        shape_type = obj.properties.get('shape', 'rectangle')
        fill_color = self._hex_to_rgba(obj.properties.get('fill_color', '#FF0000'), opacity)
        outline_color = self._hex_to_rgba(obj.properties.get('outline_color', '#000000'), opacity)
        outline_width = obj.properties.get('outline_width', 2)
        
        if shape_type == 'rectangle':
            draw.rectangle(
                [x, y, x + width, y + height],
                fill=fill_color,
                outline=outline_color,
                width=outline_width
            )
        elif shape_type == 'ellipse':
            draw.ellipse(
                [x, y, x + width, y + height],
                fill=fill_color,
                outline=outline_color,
                width=outline_width
            )
    
    def _apply_animations(self, obj, local_time):
        """Apply animations to object properties securely maintaining states outside segments"""
        x, y = obj.x, obj.y
        width, height = obj.width, obj.height
        rotation = obj.rotation
        opacity = obj.opacity
        
        props = {}
        for anim in obj.animations:
            props.setdefault(anim['property'], []).append(anim)
            
        for prop, anims in props.items():
            anims.sort(key=lambda a: a['start_time'])
            
            val = None
            if local_time <= anims[0]['start_time']:
                val = anims[0]['from']
            elif local_time >= anims[-1]['end_time']:
                val = anims[-1]['to']
            else:
                for anim in anims:
                    if anim['start_time'] <= local_time <= anim['end_time']:
                        progress = (local_time - anim['start_time']) / max(0.001, anim['end_time'] - anim['start_time'])
                        if prop == 'position':
                            vx = self._interpolate(anim['from'][0], anim['to'][0], progress, anim.get('easing', 'linear'))
                            vy = self._interpolate(anim['from'][1], anim['to'][1], progress, anim.get('easing', 'linear'))
                            val = (vx, vy)
                        else:
                            val = self._interpolate(anim['from'], anim['to'], progress, anim.get('easing', 'linear'))
                        break
                if val is None:
                    prev = [a for a in anims if a['end_time'] < local_time]
                    val = prev[-1]['to'] if prev else None
            
            if val is None:
                continue

            if prop == 'position':
                x, y = val
            elif prop == 'scale':
                cx = x + width / 2
                cy = y + height / 2
                width *= val
                height *= val
                x = cx - width / 2
                y = cy - height / 2
            elif prop == 'rotation':
                rotation = val
            elif prop == 'opacity':
                opacity = val
        
        return x, y, width, height, rotation, opacity
    
    def _interpolate(self, start, end, progress, easing='linear'):
        """Interpolate between values with easing"""
        if easing == 'ease-in':
            progress = progress ** 2
        elif easing == 'ease-out':
            progress = 1 - (1 - progress) ** 2
        elif easing == 'ease-in-out':
            progress = 3 * progress ** 2 - 2 * progress ** 3
        
        return start + (end - start) * progress
    
    def _apply_effect(self, frame: Image.Image, effect: dict) -> Image.Image:
        """Apply visual effect to frame"""
        effect_type = effect.get('type')
        
        if effect_type == 'blur':
            from PIL import ImageFilter
            radius = effect.get('radius', 5)
            frame = frame.filter(ImageFilter.GaussianBlur(radius))
        elif effect_type == 'brightness':
            from PIL import ImageEnhance
            factor = effect.get('factor', 1.0)
            enhancer = ImageEnhance.Brightness(frame)
            frame = enhancer.enhance(factor)
        elif effect_type == 'contrast':
            from PIL import ImageEnhance
            factor = effect.get('factor', 1.0)
            enhancer = ImageEnhance.Contrast(frame)
            frame = enhancer.enhance(factor)
        elif effect_type == 'saturation':
            from PIL import ImageEnhance
            factor = effect.get('factor', 1.0)
            enhancer = ImageEnhance.Color(frame)
            frame = enhancer.enhance(factor)
        
        return frame
    
    def _get_video_frame(self, video_path: str, time: float) -> np.ndarray:
        """Extract frame from video at specific time"""
        cap = cv2.VideoCapture(video_path)
        cap.set(cv2.CAP_PROP_POS_MSEC, time * 1000)
        ret, frame = cap.read()
        cap.release()
        
        if not ret:
            # Return black frame if failed
            return np.zeros((self.project.settings.height, self.project.settings.width, 3), dtype=np.uint8)
        
        return frame
    
    def render_video(self, output_path: str, quality: str = 'high'):
        """Render complete video with audio"""
        width = self.project.settings.width
        height = self.project.settings.height
        fps = self.project.settings.fps
        
        # Quality presets
        quality_settings = {
            'low': {'crf': 28, 'preset': 'fast'},
            'medium': {'crf': 23, 'preset': 'medium'},
            'high': {'crf': 18, 'preset': 'slow'},
            'ultra': {'crf': 15, 'preset': 'slower'}
        }
        settings = quality_settings.get(quality, quality_settings['high'])
        
        # Create temporary video file (frames only)
        temp_video = os.path.join(self.temp_dir, 'temp_video.mp4')
        
        # Render frames
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        out = cv2.VideoWriter(temp_video, fourcc, fps, (width, height))
        
        total_duration = self.project.get_total_duration()
        frame_count = int(total_duration * fps)
        
        for frame_idx in range(frame_count):
            time = frame_idx / fps
            scene = self.project.get_scene_at_time(time)
            
            if scene:
                local_time = time - scene.start_time
                frame = self.render_scene_frame(scene, local_time)
                out.write(frame)
            
            # Progress callback
            if self.progress_callback:
                progress = (frame_idx + 1) / frame_count * 100
                self.progress_callback(progress)
        
        out.release()
        
        # Mix audio
        self._mix_audio_and_export(temp_video, output_path, settings)
    
    def _mix_audio_and_export(self, video_path: str, output_path: str, settings: dict):
        """Mix all audio tracks and export final video"""
        # Collect all audio sources
        audio_inputs = []
        filter_complex = []
        
        # Background music
        if self.project.settings.background_music:
            audio_inputs.append(
                ffmpeg.input(self.project.settings.background_music)
                .audio
                .filter('volume', self.project.settings.background_music_volume)
            )
        
        # Scene audio tracks
        for scene in self.project.scenes:
            if scene.audio_path:
                audio = (
                    ffmpeg.input(scene.audio_path)
                    .audio
                    .filter('atrim', start=0, duration=scene.duration)
                    .filter('asetpts', 'PTS-STARTPTS')
                    .filter('adelay', f'{int(scene.start_time * 1000)}|{int(scene.start_time * 1000)}')
                    .filter('volume', scene.audio_volume)
                )
                audio_inputs.append(audio)
        
        # Build FFmpeg command
        video_input = ffmpeg.input(video_path)
        
        if audio_inputs:
            # Mix all audio
            if len(audio_inputs) > 1:
                mixed_audio = ffmpeg.filter(audio_inputs, 'amix', inputs=len(audio_inputs), duration='longest')
            else:
                mixed_audio = audio_inputs[0]
            
            # Combine video and audio
            output = ffmpeg.output(
                video_input.video,
                mixed_audio,
                output_path,
                vcodec='libx264',
                acodec='aac',
                audio_bitrate='192k',
                crf=settings['crf'],
                preset=settings['preset'],
                pix_fmt='yuv420p'
            )
        else:
            # Video only
            output = ffmpeg.output(
                video_input,
                output_path,
                vcodec='libx264',
                crf=settings['crf'],
                preset=settings['preset'],
                pix_fmt='yuv420p'
            )
        
        # Run FFmpeg
        output.overwrite_output().run(capture_stdout=True, capture_stderr=True)
    
    def _hex_to_bgr(self, hex_color: str) -> tuple:
        """Convert hex color to BGR tuple"""
        hex_color = hex_color.lstrip('#')
        rgb = tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))
        return (rgb[2], rgb[1], rgb[0])  # BGR
    
    def _hex_to_rgba(self, hex_color: str, opacity: float = 1.0) -> tuple:
        """Convert hex color to RGBA tuple"""
        hex_color = hex_color.lstrip('#')
        rgb = tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))
        return (*rgb, int(255 * opacity))
    
    def cleanup(self):
        """Clean up temporary files"""
        import shutil
        if os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir)
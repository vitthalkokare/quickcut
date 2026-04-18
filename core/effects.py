# core/effects.py - Additional Effects and Filters
import cv2
import numpy as np
from typing import Dict, Any

class EffectsProcessor:
    """Process various video effects"""
    
    @staticmethod
    def apply_blur(frame: np.ndarray, radius: int = 5) -> np.ndarray:
        """Apply Gaussian blur"""
        return cv2.GaussianBlur(frame, (radius * 2 + 1, radius * 2 + 1), 0)
    
    @staticmethod
    def apply_brightness(frame: np.ndarray, factor: float = 1.0) -> np.ndarray:
        """Adjust brightness"""
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV).astype(np.float32)
        hsv[:, :, 2] = np.clip(hsv[:, :, 2] * factor, 0, 255)
        return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)
    
    @staticmethod
    def apply_contrast(frame: np.ndarray, factor: float = 1.0) -> np.ndarray:
        """Adjust contrast"""
        lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB).astype(np.float32)
        mean = lab[:, :, 0].mean()
        lab[:, :, 0] = np.clip((lab[:, :, 0] - mean) * factor + mean, 0, 255)
        return cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR)
    
    @staticmethod
    def apply_saturation(frame: np.ndarray, factor: float = 1.0) -> np.ndarray:
        """Adjust saturation"""
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV).astype(np.float32)
        hsv[:, :, 1] = np.clip(hsv[:, :, 1] * factor, 0, 255)
        return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)
    
    @staticmethod
    def apply_sharpen(frame: np.ndarray, strength: float = 1.0) -> np.ndarray:
        """Sharpen image"""
        kernel = np.array([[-1, -1, -1],
                          [-1,  9, -1],
                          [-1, -1, -1]]) * strength
        kernel[1, 1] += (1 - strength) * 8
        return cv2.filter2D(frame, -1, kernel)
    
    @staticmethod
    def apply_vignette(frame: np.ndarray, strength: float = 0.5) -> np.ndarray:
        """Apply vignette effect"""
        rows, cols = frame.shape[:2]
        
        # Create radial gradient
        kernel_x = cv2.getGaussianKernel(cols, cols / 2)
        kernel_y = cv2.getGaussianKernel(rows, rows / 2)
        kernel = kernel_y * kernel_x.T
        mask = kernel / kernel.max()
        
        # Apply strength
        mask = np.power(mask, strength)
        
        # Apply to all channels
        output = frame.copy().astype(np.float32)
        for i in range(3):
            output[:, :, i] = output[:, :, i] * mask
        
        return np.clip(output, 0, 255).astype(np.uint8)
    
    @staticmethod
    def apply_sepia(frame: np.ndarray) -> np.ndarray:
        """Apply sepia tone"""
        kernel = np.array([[0.272, 0.534, 0.131],
                          [0.349, 0.686, 0.168],
                          [0.393, 0.769, 0.189]])
        
        return cv2.transform(frame, kernel)
    
    @staticmethod
    def apply_grayscale(frame: np.ndarray) -> np.ndarray:
        """Convert to grayscale"""
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
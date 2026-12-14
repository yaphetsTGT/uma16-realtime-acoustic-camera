# Visualisation: heat map, overlay text and FPS (same steps as main.py)
import time

import numpy as np
import cv2

TEXT_COLOR = (255, 255, 255)   # white (BGR)


def create_heatmap(results, width, height):
    """Sum the detector results and turn them into a coloured heat map of size width x height.

    Returns (heatmap_color, max_db)."""
    output = sum(results)
    heatmap = 10*np.log10(output + 1e-12)  # Convert to dB scale, avoid log(0)
    heatmap = np.flipud(np.fliplr(heatmap))

    max_db = np.max(heatmap)
    min_db = np.min(heatmap)
    db_range = max(max_db - min_db, 1e-6)
    heatmap_norm = ((heatmap - min_db) / db_range * 255).astype(np.uint8)

    # Resize to match camera frame and apply colormap (bicubic interpolation)
    heatmap_resized = cv2.resize(heatmap_norm, (width, height), interpolation=cv2.INTER_CUBIC)
    heatmap_color = cv2.applyColorMap(heatmap_resized, cv2.COLORMAP_JET)
    return heatmap_color, max_db


def blend(frame, heatmap_color, alpha):
    """Lay the heat map over the camera frame (camera only until the first heat map exists)."""
    if heatmap_color is None:
        return frame.copy()
    return cv2.addWeighted(frame, 1 - alpha, heatmap_color, alpha, 0)


def draw_text(image, lines):
    """Write overlay text. lines = [(text, y_position, font_scale), ...]"""
    for text, y, scale in lines:
        cv2.putText(image, text, (20, y), cv2.FONT_HERSHEY_SIMPLEX, scale,
                    TEXT_COLOR, 2, cv2.LINE_AA)


class FpsCounter:
    """Smoothed framerate estimate."""

    def __init__(self):
        self.prev_time = time.perf_counter()
        self.fps = 0.0

    def update(self):
        now = time.perf_counter()
        dt = now - self.prev_time
        if dt > 0:
            inst_fps = 1.0 / dt
            self.fps = inst_fps if self.fps == 0.0 else (0.9 * self.fps + 0.1 * inst_fps)
        self.prev_time = now
        return self.fps

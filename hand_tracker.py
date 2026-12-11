"""Pracenje sake pomocu MediaPipe Hand Landmarker (Tasks API)."""
import math
import os
import urllib.request

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

import config

WRIST = 0
THUMB_MCP, THUMB_TIP = 2, 4
INDEX_MCP, INDEX_TIP = 5, 8
MIDDLE_MCP = 9

# Linije za crtanje skeleta sake
CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
]


def ensure_model() -> str:
    if not os.path.exists(config.MODEL_PATH):
        os.makedirs(os.path.dirname(config.MODEL_PATH), exist_ok=True)
        print("Skidam MediaPipe model za saku (jednom)...")
        urllib.request.urlretrieve(config.MODEL_URL, config.MODEL_PATH)
    return config.MODEL_PATH


class HandState:
    """Rezultat za jedan frejm."""

    def __init__(self, points, world=None, handedness="Right", handedness_score=1.0):
        self.points = points  # lista (x, y) u pikselima, 21 tacka
        self.world = world    # lista (x, y, z) u metrima, 21 tacka
        self.handedness = handedness          # "Left" ili "Right"
        self.handedness_score = handedness_score

    def _dist(self, a, b):
        (x1, y1), (x2, y2) = self.points[a], self.points[b]
        return math.hypot(x2 - x1, y2 - y1)

    @property
    def hand_size(self):
        return max(self._dist(WRIST, MIDDLE_MCP), 1e-6)

    @property
    def pinch_ratio(self):
        """Rastojanje palac-kaziprst podeljeno velicinom sake."""
        return self._dist(THUMB_TIP, INDEX_TIP) / self.hand_size

    def _finger_pointing(self, base, tip):
        """1 = prst uperen pravo u kameru, 0 = paralelan ekranu, negativno = od kamere.

        Koristi 3D tacke (world landmarks, u metrima): manji z = blize kameri.
        """
        (bx, by, bz), (tx, ty, tz) = self.world[base], self.world[tip]
        dx, dy, dz = tx - bx, ty - by, tz - bz
        length = math.sqrt(dx * dx + dy * dy + dz * dz)
        if length < 1e-6:
            return 0.0
        value = -dz / length
        return -value if config.INVERT_POINTING_CHECK else value

    @property
    def pointing(self):
        """Koliko su palac i kaziprst upereni ka kameri (uzima se slabiji od dva)."""
        if not self.world:
            return 1.0
        return min(self._finger_pointing(THUMB_MCP, THUMB_TIP),
                   self._finger_pointing(INDEX_MCP, INDEX_TIP))


class HandTracker:
    def __init__(self):
        options = vision.HandLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=ensure_model()),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=1,
            min_hand_detection_confidence=config.MIN_DETECTION_CONFIDENCE,
            min_hand_presence_confidence=config.MIN_PRESENCE_CONFIDENCE,
            min_tracking_confidence=config.MIN_TRACKING_CONFIDENCE,
        )
        self._landmarker = vision.HandLandmarker.create_from_options(options)

    def process(self, frame_bgr, timestamp_ms: int):
        """Vraca HandState ili None ako saka nije pronadjena."""
        h, w = frame_bgr.shape[:2]
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = self._landmarker.detect_for_video(image, timestamp_ms)
        if not result.hand_landmarks:
            return None
        lm = result.hand_landmarks[0]
        label, score = "Right", 1.0
        if result.handedness and result.handedness[0]:
            label = result.handedness[0][0].category_name
            score = result.handedness[0][0].score
        world = None
        if result.hand_world_landmarks:
            world = [(p.x, p.y, p.z) for p in result.hand_world_landmarks[0]]
        return HandState([(p.x * w, p.y * h) for p in lm], world, label, score)

    def close(self):
        self._landmarker.close()


def draw_hand(frame, hand: HandState, active: bool):
    pts = [(int(x), int(y)) for x, y in hand.points]
    for a, b in CONNECTIONS:
        cv2.line(frame, pts[a], pts[b], (200, 200, 200), 1)
    for p in pts:
        cv2.circle(frame, p, 3, (255, 255, 255), -1)
    color = (0, 220, 0) if active else (0, 140, 255)
    cv2.line(frame, pts[THUMB_TIP], pts[INDEX_TIP], color, 3)
    cv2.circle(frame, pts[THUMB_TIP], 8, color, -1)
    cv2.circle(frame, pts[INDEX_TIP], 8, color, -1)

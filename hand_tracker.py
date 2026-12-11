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


def ensure_model(path=None, url=None) -> str:
    path, url = path or config.MODEL_PATH, url or config.MODEL_URL
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        print(f"Skidam MediaPipe model {os.path.basename(path)} (jednom)...")
        urllib.request.urlretrieve(url, path)
    return path


class HandState:
    """Rezultat za jedan frejm."""

    def __init__(self, points, world=None, handedness="Right", handedness_score=1.0):
        self.points = points  # lista (x, y) u pikselima, 21 tacka
        self.world = world    # lista (x, y, z) u metrima, 21 tacka
        self.handedness = handedness          # "Left" ili "Right"
        self.handedness_score = handedness_score
        self.far = False  # nadjena u rezimu za daljinu (isecak)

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


# Pose tacke: (zglob, mali prst, kaziprst, palac) za levu i desnu ruku
POSE_HANDS = [(15, 17, 19, 21), (16, 18, 20, 22)]
POSE_L_SHOULDER, POSE_R_SHOULDER = 11, 12


def _to_mp_image(bgr):
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    return mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)


def _hand_options(mode):
    return vision.HandLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=ensure_model()),
        running_mode=mode,
        num_hands=1,
        min_hand_detection_confidence=config.MIN_DETECTION_CONFIDENCE,
        min_hand_presence_confidence=config.MIN_PRESENCE_CONFIDENCE,
        min_tracking_confidence=config.MIN_TRACKING_CONFIDENCE,
    )


def _to_state(result, mapper):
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
    return HandState([mapper(p.x, p.y) for p in lm], world, label, score)


class HandTracker:
    """Prvo trazi saku u celom kadru. Ako je ne nadje (npr. ruka je daleko i mala),
    Pose model nadje zglob ruke, pa se saka trazi na uvecanom isecku oko zgloba."""

    def __init__(self):
        self._hand_full = vision.HandLandmarker.create_from_options(
            _hand_options(vision.RunningMode.VIDEO))
        self._hand_crop = None
        self._pose = None
        if config.FAR_MODE:
            self._hand_crop = vision.HandLandmarker.create_from_options(
                _hand_options(vision.RunningMode.IMAGE))
            pose_opts = vision.PoseLandmarkerOptions(
                base_options=mp_python.BaseOptions(
                    model_asset_path=ensure_model(config.POSE_MODEL_PATH, config.POSE_MODEL_URL)),
                running_mode=vision.RunningMode.VIDEO,
                num_poses=1,
                min_pose_detection_confidence=0.5,
                min_pose_presence_confidence=0.5,
                min_tracking_confidence=0.5,
            )
            self._pose = vision.PoseLandmarker.create_from_options(pose_opts)
        self.last_crop = None    # (x0, y0, side) isecka koji se prikazuje
        self.body_found = False  # Pose je nasao telo (za poruku na ekranu)
        # Rezim za daljinu: kad se jednom ukljuci, isecak prati saku i ostaje
        # ukljucen, umesto da se svaki frejm prebacuje celi kadar <-> isecak.
        self.far_active = False
        self._crop = None        # (cx, cy, side) ublazen polozaj isecka
        self._far_last_ok = 0.0
        self._far_since = 0.0

    def process(self, frame_bgr, timestamp_ms: int):
        """Vraca HandState ili None ako saka nije pronadjena."""
        h, w = frame_bgr.shape[:2]
        now = timestamp_ms / 1000.0
        self.body_found = False

        if not self.far_active:
            self.last_crop = None
            result = self._hand_full.detect_for_video(_to_mp_image(frame_bgr), timestamp_ms)
            state = _to_state(result, lambda x, y: (x * w, y * h))
            if state is not None or self._pose is None:
                return state
            state = self._acquire_by_pose(frame_bgr, timestamp_ms)
            if state is not None:
                self.far_active = True
                self._far_since = now
                self._crop = None
                self._track(state, w, h, now)
            return state

        # --- rezim za daljinu je aktivan ---
        state = self._detect_in_crop(frame_bgr, *self._crop)
        if state is None:
            # Izgubljena u isecku: probaj da je nadjes preko tela
            state = self._acquire_by_pose(frame_bgr, timestamp_ms)
        if state is not None:
            self._track(state, w, h, now)
            if (state.hand_size > config.FAR_EXIT_HAND_PX
                    and now - self._far_since > config.FAR_HOLD_SECONDS):
                # Saka je dovoljno velika: nazad na ceo kadar
                self.far_active = False
                self._crop = None
            return state
        if now - self._far_last_ok > config.FAR_HOLD_SECONDS:
            self.far_active = False
            self._crop = None
            self.last_crop = None
        return None

    def _track(self, state, w, h, now):
        """Pomeri isecak na saku, ublazeno da ne skace."""
        xs = [p[0] for p in state.points]
        ys = [p[1] for p in state.points]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        side = max(max(xs) - min(xs), max(ys) - min(ys)) * config.CROP_MARGIN
        side = min(max(side, 96), w, h)
        if self._crop is None:
            self._crop = (cx, cy, side)
        else:
            a = config.CROP_SMOOTHING
            ox, oy, os_ = self._crop
            self._crop = (ox + a * (cx - ox), oy + a * (cy - oy), os_ + a * (side - os_))
        self._far_last_ok = now
        self.last_crop = self._crop_box(*self._crop, w, h)

    @staticmethod
    def _crop_box(cx, cy, side, w, h):
        side = int(min(side, w, h))
        x0 = int(min(max(cx - side / 2, 0), w - side))
        y0 = int(min(max(cy - side / 2, 0), h - side))
        return x0, y0, side

    def _detect_in_crop(self, frame_bgr, cx, cy, side):
        h, w = frame_bgr.shape[:2]
        x0, y0, side = self._crop_box(cx, cy, side, w, h)
        crop = frame_bgr[y0:y0 + side, x0:x0 + side]
        if crop.size == 0:
            return None
        crop = cv2.resize(crop, (config.CROP_SIZE, config.CROP_SIZE),
                          interpolation=cv2.INTER_CUBIC)
        result = self._hand_crop.detect(_to_mp_image(crop))
        state = _to_state(result, lambda x, y: (x0 + x * side, y0 + y * side))
        if state is not None:
            state.far = True
        return state

    def _acquire_by_pose(self, frame_bgr, timestamp_ms):
        """Nadji telo, pa probaj saku oko svakog vidljivog zgloba (visa ruka prva)."""
        h, w = frame_bgr.shape[:2]
        pose = self._pose.detect_for_video(_to_mp_image(frame_bgr), timestamp_ms)
        if not pose.pose_landmarks:
            return None
        lm = pose.pose_landmarks[0]
        self.body_found = True

        def px(i):
            return lm[i].x * w, lm[i].y * h

        (lsx, lsy), (rsx, rsy) = px(POSE_L_SHOULDER), px(POSE_R_SHOULDER)
        shoulder = math.hypot(lsx - rsx, lsy - rsy)

        candidates = []
        for ids in POSE_HANDS:
            wrist_vis = getattr(lm[ids[0]], "visibility", 1.0) or 0.0
            if wrist_vis < 0.2:
                continue
            pts = [px(i) for i in ids]
            # Centar: tacke prstiju iz Pose modela (malo dalje od zgloba, gde je saka)
            cx = sum(p[0] for p in pts[1:]) / 3
            cy = sum(p[1] for p in pts[1:]) / 3
            reach = max(math.hypot(p[0] - pts[0][0], p[1] - pts[0][1]) for p in pts[1:])
            # Detektor dlana trazi saku sa okolinom: isecak mora biti bar ~3x veci od sake
            base = config.CROP_SCALE * max(shoulder * 0.9, reach * 5, 96)
            candidates.append((cy, cx, base))
        candidates.sort()  # visa ruka (manji y) prva

        for scale in (1.0, 1.7):
            for cy, cx, base in candidates:
                state = self._detect_in_crop(frame_bgr, cx, cy, base * scale)
                if state is not None:
                    return state
        return None

    def close(self):
        self._hand_full.close()
        if self._hand_crop:
            self._hand_crop.close()
        if self._pose:
            self._pose.close()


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

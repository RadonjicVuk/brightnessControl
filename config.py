"""Podesavanja aplikacije. Menjaj vrednosti ovde, ne u kodu."""

# Kamera
CAMERA_INDEX = 0          # 0 = ugradjena kamera laptopa
FRAME_WIDTH = 640
FRAME_HEIGHT = 480
MIRROR = True             # prikaz kao u ogledalu

# MediaPipe model (skida se automatski pri prvom pokretanju)
MODEL_PATH = "models/hand_landmarker.task"
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/latest/hand_landmarker.task"
)
MIN_DETECTION_CONFIDENCE = 0.6
MIN_TRACKING_CONFIDENCE = 0.5

# Mapiranje rastojanja palac-kaziprst u osvetljenje.
# Rastojanje se deli sa velicinom sake (zglob -> koren srednjeg prsta),
# pa ne zavisi od toga koliko je ruka daleko od kamere.
RATIO_CLOSED = 0.25       # ovo i manje = prsti spojeni = 0%
RATIO_OPEN = 1.30         # ovo i vise = potpuno razdvojeni = 100%

# Ublazavanje: 0..1, manje = glatkije ali sporije reaguje
SMOOTHING = 0.25
# Osvetljenje se salje ekranu tek kad se promeni bar za ovoliko procenata
MIN_STEP = 2

# Pauza: stisnuta pesnica drzana ovoliko sekundi pali/gasi pauzu
PAUSE_HOLD_SECONDS = 1.0

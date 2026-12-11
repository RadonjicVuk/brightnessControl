"""Podesavanja aplikacije. Menjaj vrednosti ovde, ne u kodu."""

# Kamera
CAMERA_INDEX = 0          # 0 = ugradjena kamera laptopa
# Veca rezolucija = saka se bolje vidi sa vece daljine (ako FPS padne, vrati na 640x480)
FRAME_WIDTH = 1280
FRAME_HEIGHT = 720
MIRROR = True             # prikaz kao u ogledalu

# MediaPipe model (skida se automatski pri prvom pokretanju)
MODEL_PATH = "models/hand_landmarker.task"
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/latest/hand_landmarker.task"
)
# Rezim za daljinu: ako saka nije nadjena u celom kadru, Pose model nadje zglob
# ruke i saka se trazi na uvecanom isecku oko njega (radi i na 2+ m).
FAR_MODE = True
POSE_MODEL_PATH = "models/pose_landmarker_lite.task"
POSE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
    "pose_landmarker_lite/float16/latest/pose_landmarker_lite.task"
)
CROP_SIZE = 320     # isecak oko ruke se uvecava na ovu velicinu (px)
CROP_SCALE = 1.0    # vece = siri isecak oko zgloba
CROP_MARGIN = 2.2   # isecak koji prati saku = velicina sake x ovo
CROP_SMOOTHING = 0.4  # 0..1, manje = isecak se mirnije pomera
FAR_HOLD_SECONDS = 1.5  # rezim za daljinu ostaje ukljucen ovoliko posle gubitka sake
FAR_EXIT_HAND_PX = 70   # saka veca od ovoga (px) -> nazad na ceo kadar

# Nize = radi sa vece daljine, vise = manje laznih detekcija (npr. uvo).
# Lazne detekcije dodatno filtriraju STABLE_FRAMES i provera prstiju ka kameri.
MIN_DETECTION_CONFIDENCE = 0.6
MIN_PRESENCE_CONFIDENCE = 0.6
MIN_TRACKING_CONFIDENCE = 0.5

# Dodatne provere da je to stvarno saka
MIN_HANDEDNESS_SCORE = 0.7   # koliko je model siguran da je leva/desna saka
MIN_HAND_SIZE_PX = 0         # zglob -> koren srednjeg prsta u pikselima; 0 = bez ogranicenja daljine
STABLE_FRAMES = 4            # saka mora da prodje provere ovoliko frejmova zaredom

# Vrhovi palca i kaziprsta ka kameri: 1 = pravo u kameru, 0 = paralelno ekranu.
# Ispod ovoga kontrola ne radi. Manje = blaza provera.
FINGER_POINTING_MIN = 0.4
# Isto, ali u rezimu za daljinu (blaze, jer je saka mala i procena smera manje tacna)
FAR_POINTING_MIN = 0.15
# Ako kontrola radi samo kad su prsti upereni OD kamere, stavi True
INVERT_POINTING_CHECK = False

# Mapiranje rastojanja palac-kaziprst u osvetljenje.
# Rastojanje se deli sa velicinom sake (zglob -> koren srednjeg prsta),
# pa ne zavisi od toga koliko je ruka daleko od kamere.
RATIO_CLOSED = 0.25       # ovo i manje = prsti spojeni = 0%
RATIO_OPEN = 1.30         # ovo i vise = potpuno razdvojeni = 100%

# Ublazavanje: 0..1, manje = glatkije ali sporije reaguje
SMOOTHING = 0.25
# Osvetljenje se salje ekranu tek kad se promeni bar za ovoliko procenata
MIN_STEP = 2

# Zakljucavanje: ako palac i kaziprst miruju ovoliko sekundi, osvetljenje se zakljucava
LOCK_HOLD_SECONDS = 0.5
# Kad je zakljucano, prvi pokret prstiju pokrece buffer: ovoliko sekundi nista ne
# menja osvetljenje. Ako pokret traje i posle toga -> otkljucava se.
LOCK_BUFFER_SECONDS = 0.3
# Ako ruka nestane tokom buffera ili se prsti vrate na zakljucanu vrednost -> ostaje zakljucano
# "Mirovanje" = odnos prstiju se ne menja vise od ovoga (odnos je rastojanje / velicina sake)
STILL_TOLERANCE = 0.03
# Koliko mora da se promeni odnos prstiju (ukupno, od zakljucane vrednosti) da bi
# se pokrenuo buffer / otkljucalo. Brzina pokreta nije bitna, i spor pokret se racuna.
UNLOCK_TOLERANCE = 0.08
# Filter odnosa prstiju protiv treperenja: 0..1, manje = mirnije
RATIO_FILTER = 0.5

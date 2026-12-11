"""Kontrola osvetljenja ekrana pokretom ruke (palac + kaziprst).

Prsti spojeni = 0%, potpuno razdvojeni = 100%.
Prsti miruju 0.5 s = osvetljenje se zakljucava; pomeranje prstiju otkljucava.
Tasteri: P = pauza, H = uputstvo, D = detalji, Q ili Esc = izlaz.
"""
import os

os.environ.setdefault("GLOG_minloglevel", "2")       # utisaj MediaPipe poruke
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
os.chdir(os.path.dirname(os.path.abspath(__file__)))  # radi i na dupli klik

import ctypes
import threading
import time
import traceback

import cv2
import numpy as np

import config
from brightness import BrightnessController
from hand_tracker import HandTracker
from lock_logic import ACTIVE, BUFFER, LOCKED, LockController
from ui import Ui

WINDOW = "Kontrola osvetljenja"


def show_error(title, text):
    """Windows prozorce sa porukom (vidi se i kad nema konzole)."""
    try:
        ctypes.windll.user32.MessageBoxW(None, text, title, 0x10)
    except Exception:
        print(f"{title}: {text}")


def check_hand(hand):
    """Vraca None ako je saka u redu, inace poruku za korisnika."""
    if hand.handedness_score < config.MIN_HANDEDNESS_SCORE:
        return "Drži ruku mirno da je prepoznam"
    if hand.hand_size < config.MIN_HAND_SIZE_PX:
        return "Približi ruku kameri"
    if hand.pointing < config.FINGER_POINTING_MIN:
        return "Okreni prste ka kameri"
    return None


def ratio_to_brightness(ratio: float) -> float:
    return float(np.interp(ratio, [config.RATIO_CLOSED, config.RATIO_OPEN], [0, 100]))


class Camera:
    """Cita kameru u posebnoj niti i uvek daje NAJNOVIJI kadar.

    Bez ovoga, ako je obrada malo sporija od kamere, kadrovi se gomilaju u
    baferu drajvera i slika kasni (oseca se kao kocenje).
    """

    def __init__(self, cap):
        self._cap = cap
        self._frame = None
        self._seq = 0
        self._ok = True
        self._cond = threading.Condition()
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self):
        while self._running:
            ok, frame = self._cap.read()
            with self._cond:
                self._ok = ok
                if ok:
                    self._frame = frame
                    self._seq += 1
                self._cond.notify_all()
            if not ok:
                return

    def read(self, last_seq, timeout=2.0):
        """Ceka kadar noviji od last_seq. Vraca (ok, frame, seq)."""
        with self._cond:
            self._cond.wait_for(lambda: self._seq != last_seq or not self._ok, timeout)
            if self._seq == last_seq:
                return False, None, last_seq
            return True, self._frame, self._seq

    def release(self):
        self._running = False
        self._thread.join(timeout=1)
        self._cap.release()


def open_camera():
    cap = cv2.VideoCapture(config.CAMERA_INDEX, cv2.CAP_DSHOW)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.FRAME_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.FRAME_HEIGHT)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    if cap.isOpened():
        ok, _ = cap.read()
        if ok:
            return Camera(cap)
    cap.release()
    return None


def main():
    cap = open_camera()
    if cap is None:
        show_error("Kamera nije dostupna",
                   "Ne mogu da uključim kameru.\n\n"
                   "• Zatvori programe koji je možda koriste (Zoom, Teams, Discord...)\n"
                   "• Proveri da je kamera dozvoljena: Podešavanja > Privatnost > Kamera\n"
                   "• Ako laptop ima poklopac preko kamere, skloni ga\n\n"
                   "Zatim ponovo pokreni program.")
        return

    screen = BrightnessController(min_step=config.MIN_STEP)
    if not screen.available:
        show_error("Osvetljenje nije podržano",
                   "Ne mogu da menjam osvetljenje ovog ekrana.\n\n"
                   "Program radi sa ekranom laptopa. Spoljni monitori često ne "
                   "dozvoljavaju menjanje osvetljenja iz programa.")
        cap.release()
        screen.stop()
        return

    tracker = HandTracker()
    lock = LockController()
    ui = Ui()

    cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(WINDOW, 960, 720)

    smoothed = float(screen.current)
    paused = False
    show_help = True
    show_debug = False
    stable_count = 0
    ratio_f = None
    prev_state = lock.state
    start = time.monotonic()
    last_ts = -1
    prev_t = time.monotonic()
    fps = 0.0
    seq = 0

    try:
        while True:
            ok, frame, seq = cap.read(seq)
            if not ok:
                show_error("Kamera je prestala da radi",
                           "Kamera više ne šalje sliku. Možda ju je preuzeo drugi program.\n"
                           "Ponovo pokreni Kontrolu osvetljenja.")
                break
            if config.MIRROR:
                frame = cv2.flip(frame, 1)

            now = time.monotonic()
            ts = max(int((now - start) * 1000), last_ts + 1)  # MediaPipe trazi rastuce vreme
            last_ts = ts
            hand = tracker.process(frame, ts)
            reject = check_hand(hand) if hand else None
            stable_count = stable_count + 1 if (hand and reject is None) else 0
            valid = stable_count >= config.STABLE_FRAMES
            # Nevazeca saka se tretira kao da ruke nema (zakljucano ostaje zakljucano)
            if valid:
                raw = hand.pinch_ratio
                # Filter protiv treperenja
                ratio_f = raw if ratio_f is None else ratio_f + config.RATIO_FILTER * (raw - ratio_f)
            else:
                ratio_f = None
            ratio = ratio_f

            if valid and show_help:
                show_help = False  # ruka je tu, skloni uputstvo

            if paused:
                state = "PAUZA"
                can_change = False
                hint = "Pauza. Pritisni P za nastavak."
            else:
                can_change = lock.update(ratio, now)
                state = lock.state
                if state == LOCKED:
                    hint = f"Zaključano na {int(round(smoothed))}%. Pomeri prste za promenu."
                elif state == BUFFER:
                    hint = "Nastavi da pomeraš prste za promenu"
                elif hand is None:
                    hint = "Podigni ruku ispred kamere"
                elif reject:
                    hint = reject
                elif not valid:
                    hint = "Prepoznajem ruku…"
                elif lock.progress(now) > 0.3:
                    hint = "Drži mirno da zaključaš"
                else:
                    hint = "Raširi ili spoji palac i kažiprst"

                if state != prev_state:
                    if state == LOCKED and prev_state == ACTIVE:
                        ui.toast(f"Zaključano na {int(round(smoothed))}%", now)
                    elif state == ACTIVE and prev_state == BUFFER:
                        ui.toast("Otključano", now, seconds=1.0)
                    prev_state = state

            if can_change:
                target = ratio_to_brightness(ratio)
                smoothed += config.SMOOTHING * (target - smoothed)
                screen.request(smoothed)

            fps = 0.9 * fps + 0.1 * (1.0 / max(now - prev_t, 1e-6))
            prev_t = now

            debug_lines = None
            if show_debug:
                debug_lines = [
                    f"FPS: {fps:.0f}",
                    f"Ekran: {screen.current}%",
                    f"Odnos prstiju: {ratio:.2f}" if ratio is not None else "Odnos prstiju: -",
                    f"Prsti ka kameri: {hand.pointing:.2f}" if hand else "Prsti ka kameri: -",
                    f"Stanje: {state}",
                ]

            view = ui.render(
                frame, now=now, hand=hand, hand_active=(state == ACTIVE and valid),
                level=smoothed, state=state, hint=hint,
                lock_progress=lock.progress(now), buffer_progress=lock.buffer_progress(now),
                show_help=show_help, debug_lines=debug_lines,
            )
            cv2.imshow(WINDOW, view)

            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), ord("Q"), 27):
                break
            if key in (ord("p"), ord("P")):
                paused = not paused
                ui.toast("Pauza" if paused else "Nastavljeno", now, seconds=1.0)
            if key in (ord("h"), ord("H")):
                show_help = not show_help
            if key in (ord("d"), ord("D")):
                show_debug = not show_debug
            if cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()
        tracker.close()
        screen.stop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        with open("greska.log", "w", encoding="utf-8") as f:
            f.write(traceback.format_exc())
        show_error("Greška", "Došlo je do neočekivane greške.\n"
                   "Detalji su sačuvani u fajlu greska.log u folderu programa.")

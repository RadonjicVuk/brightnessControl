"""Kontrola osvetljenja ekrana pokretom ruke (palac + kaziprst).

Prsti spojeni = 0%, potpuno razdvojeni = 100%.
Prsti miruju 0.5 s = osvetljenje se zakljucava; pomeranje prstiju otkljucava.
Tasteri: P = rucna pauza, S = sacuvaj kadar (za proveru), Q ili Esc = izlaz.
"""
import os
import time

import cv2
import numpy as np

import config
from brightness import BrightnessController
from hand_tracker import HandTracker, draw_hand
from lock_logic import ACTIVE, BUFFER, LOCKED, LockController

WINDOW = "Brightness Control"
STATE_COLORS = {
    ACTIVE: (0, 220, 0),
    BUFFER: (0, 200, 255),
    LOCKED: (0, 140, 255),
    "PAUZA": (160, 160, 160),
}


def check_hand(hand):
    """Vraca None ako je saka u redu, inace poruku zasto se ne koristi."""
    if hand.handedness_score < config.MIN_HANDEDNESS_SCORE:
        return "Nije sigurno da je saka"
    if hand.hand_size < config.MIN_HAND_SIZE_PX:
        return "Saka je predaleko"
    min_pointing = config.FAR_POINTING_MIN if hand.far else config.FINGER_POINTING_MIN
    if hand.pointing < min_pointing:
        return "Uperi prste ka kameri"
    return None


def ratio_to_brightness(ratio: float) -> float:
    return float(np.interp(ratio, [config.RATIO_CLOSED, config.RATIO_OPEN], [0, 100]))


def draw_overlay(frame, level, applied, label, status, fps, lock_progress, buffer_progress):
    h, w = frame.shape[:2]
    color = STATE_COLORS[label]

    # Traka osvetljenja
    x0, y0, x1, y1 = 20, 80, 50, h - 60
    cv2.rectangle(frame, (x0, y0), (x1, y1), (255, 255, 255), 2)
    fill_y = int(np.interp(level, [0, 100], [y1, y0]))
    cv2.rectangle(frame, (x0 + 2, fill_y), (x1 - 2, y1 - 2), color, -1)
    cv2.putText(frame, f"{int(round(level))}%", (x0 - 5, y1 + 30),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)

    cv2.putText(frame, f"Ekran: {applied}%", (70, 40),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    cv2.putText(frame, label, (w - 210, 40),
                cv2.FONT_HERSHEY_SIMPLEX, 0.9, color, 2)
    cv2.putText(frame, status, (70, h - 20),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (230, 230, 230), 1)
    cv2.putText(frame, f"FPS {fps:.0f}", (w - 110, h - 20),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (230, 230, 230), 1)

    # Progres do zakljucavanja / bafera: traka ispod natpisa stanja
    px0, py0, px1, py1 = w - 210, 55, w - 20, 65
    progress = buffer_progress if label == BUFFER else lock_progress
    if label in (ACTIVE, BUFFER) and progress > 0:
        cv2.rectangle(frame, (px0, py0), (px1, py1), (255, 255, 255), 1)
        cv2.rectangle(frame, (px0 + 1, py0 + 1),
                      (px0 + 1 + int((px1 - px0 - 2) * progress), py1 - 1), color, -1)


def main():
    cap = cv2.VideoCapture(config.CAMERA_INDEX, cv2.CAP_DSHOW)
    # MJPG omogucava vecu rezoluciju bez pada FPS-a na vecini web kamera
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.FRAME_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.FRAME_HEIGHT)
    if not cap.isOpened():
        raise SystemExit("Ne mogu da otvorim kameru. Proveri CAMERA_INDEX u config.py.")

    tracker = HandTracker()
    screen = BrightnessController(min_step=config.MIN_STEP)
    lock = LockController()

    smoothed = float(screen.current)
    paused = False
    stable_count = 0
    ratio_f = None
    start = time.monotonic()
    last_ts = -1
    prev_t = time.monotonic()
    fps = 0.0

    print("Pokrenuto. Q/Esc = izlaz, P = pauza. Prsti mirni 0.5 s = zakljucavanje.")
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                print("Kamera ne vraca sliku.")
                break
            if config.MIRROR:
                frame = cv2.flip(frame, 1)
            raw = frame.copy()  # za taster S (snimak bez crteza)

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
                # Filter protiv treperenja (vazno kad je ruka daleko i mala u slici)
                ratio_f = raw if ratio_f is None else ratio_f + config.RATIO_FILTER * (raw - ratio_f)
            else:
                ratio_f = None
            ratio = ratio_f

            if paused:
                label = "PAUZA"
                status = "Rucna pauza (P za nastavak)"
                can_change = False
            else:
                can_change = lock.update(ratio, now)
                label = lock.state
                if lock.state == BUFFER:
                    status = "Pokret posle zakljucavanja - proveravam..."
                elif lock.state == LOCKED:
                    status = "Zakljucano - pomeri prste za otkljucavanje"
                elif hand is None:
                    status = ("Vidim telo, ne vidim saku - podigni ruku"
                              if tracker.body_found else "Ruka nije pronadjena")
                elif reject:
                    status = f"{reject} (ka kameri: {hand.pointing:.2f})"
                elif not valid:
                    status = "Proveravam saku..."
                else:
                    status = f"Odnos prstiju: {ratio:.2f}  Prsti ka kameri: {hand.pointing:.2f}"

            if can_change:
                target = ratio_to_brightness(ratio)
                smoothed += config.SMOOTHING * (target - smoothed)
                screen.request(smoothed)

            if tracker.last_crop:
                x0, y0, side = tracker.last_crop
                cv2.rectangle(frame, (x0, y0), (x0 + side, y0 + side), (255, 200, 0), 1)
                cv2.putText(frame, "daljina", (x0, max(y0 - 5, 12)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 200, 0), 1)
            if hand is not None:
                draw_hand(frame, hand, active=(label == ACTIVE and valid))

            fps = 0.9 * fps + 0.1 * (1.0 / max(now - prev_t, 1e-6))
            prev_t = now

            draw_overlay(frame, smoothed, screen.current, label, status, fps,
                         lock.progress(now), lock.buffer_progress(now))
            cv2.imshow(WINDOW, frame)

            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):
                break
            if key == ord("p"):
                paused = not paused
            if key == ord("s"):
                os.makedirs("snimci", exist_ok=True)
                path = os.path.join("snimci", time.strftime("kadar_%H%M%S.png"))
                cv2.imwrite(path, raw)
                print("Sacuvan", path)
            if cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()
        tracker.close()
        screen.stop()


if __name__ == "__main__":
    main()

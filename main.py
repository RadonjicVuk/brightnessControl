"""Kontrola osvetljenja ekrana pokretom ruke (palac + kaziprst).

Prsti spojeni = 0%, potpuno razdvojeni = 100%.
Stisnuta pesnica ~1 s = pauza / nastavak. Tasteri: P = pauza, Q ili Esc = izlaz.
"""
import time

import cv2
import numpy as np

import config
from brightness import BrightnessController
from hand_tracker import HandTracker, draw_hand


def ratio_to_brightness(ratio: float) -> float:
    return float(np.interp(ratio, [config.RATIO_CLOSED, config.RATIO_OPEN], [0, 100]))


def draw_overlay(frame, level, applied, paused, status, fps, fist_progress):
    h, w = frame.shape[:2]
    # Traka osvetljenja
    x0, y0, x1, y1 = 20, 80, 50, h - 60
    cv2.rectangle(frame, (x0, y0), (x1, y1), (255, 255, 255), 2)
    fill_y = int(np.interp(level, [0, 100], [y1, y0]))
    color = (0, 140, 255) if paused else (0, 220, 0)
    cv2.rectangle(frame, (x0 + 2, fill_y), (x1 - 2, y1 - 2), color, -1)
    cv2.putText(frame, f"{int(round(level))}%", (x0 - 5, y1 + 30),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)

    cv2.putText(frame, f"Ekran: {applied}%", (70, 40),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    label = "PAUZA" if paused else "AKTIVNO"
    cv2.putText(frame, label, (w - 170, 40),
                cv2.FONT_HERSHEY_SIMPLEX, 0.9, color, 2)
    cv2.putText(frame, status, (70, h - 20),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (230, 230, 230), 1)
    cv2.putText(frame, f"FPS {fps:.0f}", (w - 110, h - 20),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (230, 230, 230), 1)
    if fist_progress > 0:
        cx, cy = w // 2, 60
        cv2.ellipse(frame, (cx, cy), (25, 25), -90, 0, int(360 * fist_progress),
                    (0, 200, 255), 4)


def main():
    cap = cv2.VideoCapture(config.CAMERA_INDEX, cv2.CAP_DSHOW)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.FRAME_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.FRAME_HEIGHT)
    if not cap.isOpened():
        raise SystemExit("Ne mogu da otvorim kameru. Proveri CAMERA_INDEX u config.py.")

    tracker = HandTracker()
    screen = BrightnessController(min_step=config.MIN_STEP)

    smoothed = float(screen.current)
    paused = False
    fist_start = None
    fist_toggled = False
    start = time.monotonic()
    last_ts = -1
    prev_t = time.monotonic()
    fps = 0.0

    print("Pokrenuto. Q/Esc = izlaz, P = pauza, pesnica ~1 s = pauza.")
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                print("Kamera ne vraca sliku.")
                break
            if config.MIRROR:
                frame = cv2.flip(frame, 1)

            ts = int((time.monotonic() - start) * 1000)
            ts = max(ts, last_ts + 1)  # MediaPipe trazi rastuce vreme
            last_ts = ts
            hand = tracker.process(frame, ts)

            fist_progress = 0.0
            if hand is None:
                status = "Ruka nije pronadjena"
                fist_start, fist_toggled = None, False
            elif hand.is_fist:
                now = time.monotonic()
                if fist_start is None:
                    fist_start, fist_toggled = now, False
                held = now - fist_start
                fist_progress = min(held / config.PAUSE_HOLD_SECONDS, 1.0)
                if held >= config.PAUSE_HOLD_SECONDS and not fist_toggled:
                    paused = not paused
                    fist_toggled = True
                status = "Pesnica: drzi za pauzu/nastavak"
                draw_hand(frame, hand, active=False)
            else:
                fist_start, fist_toggled = None, False
                if paused:
                    status = "Pauza (pesnica ili P za nastavak)"
                    draw_hand(frame, hand, active=False)
                elif hand.others_folded:
                    # Ruka se verovatno steze u pesnicu: ne diraj osvetljenje
                    status = "Ispruzi ostale prste za kontrolu"
                    draw_hand(frame, hand, active=False)
                else:
                    target = ratio_to_brightness(hand.pinch_ratio)
                    smoothed += config.SMOOTHING * (target - smoothed)
                    screen.request(smoothed)
                    status = f"Odnos prstiju: {hand.pinch_ratio:.2f}"
                    draw_hand(frame, hand, active=True)

            now = time.monotonic()
            fps = 0.9 * fps + 0.1 * (1.0 / max(now - prev_t, 1e-6))
            prev_t = now

            draw_overlay(frame, smoothed, screen.current, paused, status, fps, fist_progress)
            cv2.imshow("Brightness Control", frame)

            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):
                break
            if key == ord("p"):
                paused = not paused
            if cv2.getWindowProperty("Brightness Control", cv2.WND_PROP_VISIBLE) < 1:
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()
        tracker.close()
        screen.stop()


if __name__ == "__main__":
    main()

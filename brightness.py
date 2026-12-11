"""Postavljanje osvetljenja ekrana u pozadinskoj niti.

Windows (WMI) ume da bude spor pri menjanju osvetljenja, pa se to radi
u posebnoj niti da kamera ne bi kocila.
"""
import threading

import screen_brightness_control as sbc


class BrightnessController:
    def __init__(self, min_step: int = 2):
        self.min_step = min_step
        self.available = True
        try:
            self.current = int(sbc.get_brightness(display=0)[0])
        except Exception as exc:  # npr. eksterni monitor bez podrske
            print(f"[upozorenje] Ne mogu da procitam osvetljenje: {exc}")
            self.current = 50
            self.available = False
        self._target = None
        self._cond = threading.Condition()
        self._running = True
        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()

    def request(self, value: float) -> None:
        """Trazi novo osvetljenje (0-100). Salje se samo ako je razlika dovoljna."""
        value = int(round(max(0, min(100, value))))
        if abs(value - self.current) < self.min_step and value not in (0, 100):
            return
        if value == self.current:
            return
        with self._cond:
            self._target = value
            self._cond.notify()

    def _worker(self) -> None:
        while True:
            with self._cond:
                while self._target is None and self._running:
                    self._cond.wait()
                if not self._running:
                    return
                value, self._target = self._target, None
            try:
                sbc.set_brightness(value, display=0)
                self.current = value
            except Exception as exc:
                print(f"[greska] Ne mogu da postavim osvetljenje: {exc}")

    def stop(self) -> None:
        with self._cond:
            self._running = False
            self._cond.notify()
        self._thread.join(timeout=1)

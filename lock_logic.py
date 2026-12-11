"""Zakljucavanje osvetljenja kad palac i kaziprst miruju.

Stanja:
  AKTIVNO     - pokret prstiju menja osvetljenje
  ZAKLJUCANO  - prsti su mirovali LOCK_HOLD_SECONDS; osvetljenje stoji
  BUFFER      - bilo je zakljucano i prsti su se pomerili (ukupno > UNLOCK_TOLERANCE). Tokom
                LOCK_BUFFER_SECONDS nista ne menja osvetljenje:
                  * ruka nestane ili se prsti vrate -> nazad na ZAKLJUCANO
                    (to je bilo samo spustanje ruke)
                  * prsti i dalje pomereni posle buffera -> AKTIVNO
"""
from collections import deque

import config

ACTIVE = "AKTIVNO"
BUFFER = "BUFFER"
LOCKED = "ZAKLJUCANO"


class LockController:
    def __init__(self):
        self.state = ACTIVE
        self._history = deque()    # (vreme, odnos) za merenje mirovanja (AKTIVNO)
        self._still_start = None   # od kad su prsti mirni (u okviru tolerancije)
        self._unlock_ref = None    # odnos prstiju u zakljucanom stanju
        self._buffer_start = None

    def update(self, ratio, now):
        """ratio = odnos palac-kaziprst ili None ako ruke nema (ili nije vazeca).

        Vraca True ako osvetljenje sme da se menja u ovom frejmu.
        """
        if self.state == ACTIVE:
            return self._update_active(ratio, now)
        if self.state == LOCKED:
            self._update_locked(ratio, now)
            return False
        return self._update_buffer(ratio, now)

    # --- AKTIVNO ---
    def _update_active(self, ratio, now):
        if ratio is None:
            self._history.clear()
            self._still_start = None
            return False
        self._history.append((now, ratio))
        while self._history and now - self._history[0][0] > 2 * config.LOCK_HOLD_SECONDS:
            self._history.popleft()

        # Mirovanje = raspon (najveci - najmanji odnos) u poslednjem periodu je mali.
        # Tako sitno drhtanje ne ponistava napredak, samo stvaran pokret.
        lo = hi = ratio
        start, total, n = now, 0.0, 0
        for t, r in reversed(self._history):
            lo, hi = min(lo, r), max(hi, r)
            if hi - lo > config.STILL_TOLERANCE:
                break
            start, total, n = t, total + r, n + 1
        self._still_start = start
        if now - start >= config.LOCK_HOLD_SECONDS:
            self._lock(total / n)  # zakljucaj na prosek mirnog perioda
            return False
        return True

    # --- ZAKLJUCANO ---
    def _update_locked(self, ratio, now):
        if ratio is None:
            self._unlock_ref = None  # ruka nestala: ostaje zakljucano
            return
        if self._unlock_ref is None:
            self._unlock_ref = ratio  # ruka se (ponovo) pojavila
            return
        if abs(ratio - self._unlock_ref) > config.UNLOCK_TOLERANCE:
            self.state = BUFFER
            self._buffer_start = now

    # --- BUFFER ---
    def _update_buffer(self, ratio, now):
        if ratio is None:
            self._lock(None)  # ruka spustena / nestala
            return False
        if now - self._buffer_start < config.LOCK_BUFFER_SECONDS:
            return False
        # Buffer istekao: gleda se UKUPNA promena od zakljucane vrednosti, ne brzina,
        # pa se racuna i mali/spor pokret.
        if abs(ratio - self._unlock_ref) > config.UNLOCK_TOLERANCE:
            self.state = ACTIVE
            self._history.clear()
            self._history.append((now, ratio))
            self._still_start = now
            return True
        # Prsti su se vratili na zakljucanu vrednost: ostaje zakljucano
        self.state = LOCKED
        self._buffer_start = None
        return False

    def _lock(self, ratio):
        self.state = LOCKED
        self._unlock_ref = ratio
        self._history.clear()
        self._still_start = None
        self._buffer_start = None

    # --- prikaz ---
    def progress(self, now):
        """0..1 napredak do zakljucavanja (samo u stanju AKTIVNO)."""
        if self.state != ACTIVE or self._still_start is None:
            return 0.0
        return min((now - self._still_start) / config.LOCK_HOLD_SECONDS, 1.0)

    def buffer_progress(self, now):
        if self.state != BUFFER:
            return 0.0
        return min((now - self._buffer_start) / config.LOCK_BUFFER_SECONDS, 1.0)

"""Zakljucavanje osvetljenja kad palac i kaziprst miruju.

Stanja:
  AKTIVNO     - pokret prstiju menja osvetljenje
  ZAKLJUCANO  - prsti su mirovali LOCK_HOLD_SECONDS; osvetljenje stoji
  BUFFER      - bilo je zakljucano i prsti su se pomerili. Tokom
                LOCK_BUFFER_SECONDS nista ne menja osvetljenje:
                  * ruka nestane ili se smiri -> nazad na ZAKLJUCANO
                    (to je bilo samo spustanje ruke)
                  * pokret traje i posle buffera -> AKTIVNO
"""
import config

ACTIVE = "AKTIVNO"
BUFFER = "BUFFER"
LOCKED = "ZAKLJUCANO"


class LockController:
    def __init__(self):
        self.state = ACTIVE
        self._still_ref = None     # odnos prstiju od kog se meri mirovanje (AKTIVNO)
        self._still_start = None
        self._unlock_ref = None    # odnos prstiju u zakljucanom stanju
        self._buffer_start = None
        self._move_ref = None      # poslednji polozaj kad je bilo pokreta (BUFFER)
        self._last_move = None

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
            self._still_ref = self._still_start = None
            return False
        if self._still_ref is None or abs(ratio - self._still_ref) > config.STILL_TOLERANCE:
            self._still_ref, self._still_start = ratio, now
        elif now - self._still_start >= config.LOCK_HOLD_SECONDS:
            self._lock(ratio)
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
            self._move_ref, self._last_move = ratio, now

    # --- BUFFER ---
    def _update_buffer(self, ratio, now):
        if ratio is None:
            self._lock(None)  # ruka spustena / nestala
            return False
        if abs(ratio - self._move_ref) > config.STILL_TOLERANCE:
            self._move_ref, self._last_move = ratio, now
        if now - self._last_move >= config.BUFFER_STILL_SECONDS:
            self._lock(ratio)  # smirila se: nije bila namera da se menja
            return False
        if now - self._buffer_start >= config.LOCK_BUFFER_SECONDS:
            # Pokret i dalje traje: korisnik zeli da menja osvetljenje
            self.state = ACTIVE
            self._still_ref, self._still_start = ratio, now
            return True
        return False

    def _lock(self, ratio):
        self.state = LOCKED
        self._unlock_ref = ratio
        self._still_ref = self._still_start = None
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

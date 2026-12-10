"""Zakljucavanje osvetljenja kad palac i kaziprst miruju.

Stanja:
  AKTIVNO     - pokret prstiju menja osvetljenje
  BUFFER      - upravo zakljucano; nista ne menja osvetljenje dok traje
  ZAKLJUCANO  - osvetljenje stoji; pomeranje prstiju u kadru otkljucava
"""
import config

ACTIVE = "AKTIVNO"
BUFFER = "BUFFER"
LOCKED = "ZAKLJUCANO"


class LockController:
    def __init__(self):
        self.state = ACTIVE
        self._still_ref = None     # odnos prstiju od kog se meri mirovanje
        self._still_start = None   # kad je mirovanje pocelo
        self._buffer_start = None
        self._unlock_ref = None    # odnos prstiju kad je zakljucano stanje "videlo" ruku

    def update(self, ratio, now):
        """ratio = odnos palac-kaziprst ili None ako ruke nema.

        Vraca True ako osvetljenje sme da se menja u ovom frejmu.
        """
        if self.state == BUFFER:
            if now - self._buffer_start >= config.LOCK_BUFFER_SECONDS:
                self.state = LOCKED
                # Pocetna tacka za otkljucavanje: trenutni polozaj (ako je ruka tu)
                self._unlock_ref = ratio
            return False

        if self.state == LOCKED:
            if ratio is None:
                self._unlock_ref = None  # ruka nestala: ostaje zakljucano
                return False
            if self._unlock_ref is None:
                self._unlock_ref = ratio  # ruka se ponovo pojavila
                return False
            if abs(ratio - self._unlock_ref) > config.UNLOCK_TOLERANCE:
                self._unlock()
                self._reset_still(ratio, now)
                return True
            return False

        # AKTIVNO
        if ratio is None:
            self._still_ref = self._still_start = None
            return False
        if self._still_ref is None or abs(ratio - self._still_ref) > config.STILL_TOLERANCE:
            self._reset_still(ratio, now)
        elif now - self._still_start >= config.LOCK_HOLD_SECONDS:
            self.state = BUFFER
            self._buffer_start = now
            return False
        return True

    def progress(self, now):
        """0..1 napredak do zakljucavanja (samo u stanju AKTIVNO)."""
        if self.state != ACTIVE or self._still_start is None:
            return 0.0
        return min((now - self._still_start) / config.LOCK_HOLD_SECONDS, 1.0)

    def buffer_progress(self, now):
        if self.state != BUFFER:
            return 0.0
        return min((now - self._buffer_start) / config.LOCK_BUFFER_SECONDS, 1.0)

    def _reset_still(self, ratio, now):
        self._still_ref = ratio
        self._still_start = now

    def _unlock(self):
        self.state = ACTIVE
        self._unlock_ref = None
        self._buffer_start = None

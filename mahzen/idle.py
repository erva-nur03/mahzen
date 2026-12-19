"""Hareketsizlik izleyicisi (otomatik kilitlenme için). Arayüzden bağımsız, test edilebilir."""

from __future__ import annotations

import time
from typing import Callable


class IdleTracker:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._last = clock()

    def touch(self) -> None:
        """Kullanıcı bir şey yaptı; sayacı sıfırla."""
        self._last = self._clock()

    def idle_seconds(self) -> float:
        return self._clock() - self._last

    def expired(self, timeout_seconds: float | None) -> bool:
        """timeout None/0/negatifse hiç dolmaz ('asla' ayarı)."""
        if not timeout_seconds or timeout_seconds <= 0:
            return False
        return self.idle_seconds() >= timeout_seconds

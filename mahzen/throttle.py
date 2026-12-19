"""Yanlış parola denemelerinde kademeli bekleme.

DİKKAT: Bu yalnızca arayüzün başında oturan birine karşı bir sürtünmedir.
Kasa klasörünü kopyalayıp kendi bilgisayarında deneyen biri arayüzü hiç kullanmaz;
ona karşı asıl koruma parolanın uzunluğu ve scrypt maliyetidir.
"""

from __future__ import annotations

import time
from typing import Callable

FREE_ATTEMPTS = 3  # ilk 3 yanlış denemede bekleme yok
BASE_DELAY = 5  # saniye
MAX_DELAY = 300
MAX_TRACKED_FAILURES = 1000


def delay_after(failures: int) -> float:
    """Ardışık `failures` yanlış denemeden sonra beklenecek süre (sn): 5, 10, 20, 40, ... en çok 300."""
    if failures < FREE_ATTEMPTS:
        return 0.0
    exponent = min(failures - FREE_ATTEMPTS, 20)
    return float(min(BASE_DELAY * 2**exponent, MAX_DELAY))


class LoginThrottle:
    def __init__(
        self,
        failures: int = 0,
        last_failure: float = 0.0,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.failures = max(0, min(int(failures), MAX_TRACKED_FAILURES))
        self.last_failure = float(last_failure)
        self._clock = clock

    @classmethod
    def from_settings(cls, data: dict, clock: Callable[[], float] = time.time) -> "LoginThrottle":
        return cls(data.get("login_failures", 0), data.get("last_failure_at", 0.0), clock)

    def to_dict(self) -> dict:
        return {"login_failures": self.failures, "last_failure_at": self.last_failure}

    def remaining(self) -> float:
        """Yeni deneme yapılabilmesi için kalan saniye (0 = şimdi deneyebilir)."""
        delay = delay_after(self.failures)
        if delay == 0:
            return 0.0
        left = self.last_failure + delay - self._clock()
        # Sistem saati geriye alınırsa bekleme en fazla `delay` kadar sürsün.
        return max(0.0, min(left, delay))

    def record_failure(self) -> None:
        self.failures = min(self.failures + 1, MAX_TRACKED_FAILURES)
        self.last_failure = self._clock()

    def record_success(self) -> None:
        self.failures = 0
        self.last_failure = 0.0

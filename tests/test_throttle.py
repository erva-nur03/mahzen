from mahzen.throttle import (
    FREE_ATTEMPTS,
    MAX_DELAY,
    LoginThrottle,
    delay_after,
)


class FakeClock:
    def __init__(self, now=1_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


def test_delay_schedule():
    assert [delay_after(i) for i in range(0, 10)] == [0, 0, 0, 5, 10, 20, 40, 80, 160, 300]
    assert delay_after(500) == MAX_DELAY


def test_free_attempts_then_delay():
    clock = FakeClock()
    t = LoginThrottle(clock=clock)
    for _ in range(FREE_ATTEMPTS - 1):
        t.record_failure()
        assert t.remaining() == 0
    t.record_failure()  # 3. yanlış
    assert t.remaining() == 5
    clock.now += 2
    assert t.remaining() == 3
    clock.now += 3
    assert t.remaining() == 0


def test_delay_grows_with_each_failure():
    clock = FakeClock()
    t = LoginThrottle(clock=clock)
    for _ in range(4):
        t.record_failure()
    assert t.remaining() == 10


def test_success_resets():
    t = LoginThrottle(failures=6, last_failure=1_000_000.0, clock=FakeClock())
    assert t.remaining() > 0
    t.record_success()
    assert t.failures == 0
    assert t.remaining() == 0


def test_clock_set_backwards_cannot_extend_wait_beyond_delay():
    clock = FakeClock(1_000_000.0)
    t = LoginThrottle(clock=clock)
    for _ in range(3):
        t.record_failure()
    clock.now -= 10_000  # saat geri alındı
    assert t.remaining() == 5


def test_persistence_roundtrip():
    clock = FakeClock()
    t = LoginThrottle(clock=clock)
    for _ in range(5):
        t.record_failure()
    restored = LoginThrottle.from_settings(t.to_dict(), clock=clock)
    assert restored.failures == 5
    assert restored.remaining() == t.remaining() == 20


def test_from_settings_with_missing_keys_and_huge_values():
    assert LoginThrottle.from_settings({}).failures == 0
    assert LoginThrottle(failures=10**9).failures == 1000
    assert LoginThrottle(failures=-5).failures == 0

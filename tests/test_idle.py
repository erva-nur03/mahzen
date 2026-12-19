from mahzen.idle import IdleTracker


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_expires_after_timeout():
    clock = FakeClock()
    idle = IdleTracker(clock)
    assert not idle.expired(300)
    clock.now += 299
    assert not idle.expired(300)
    clock.now += 1
    assert idle.expired(300)


def test_touch_resets_timer():
    clock = FakeClock()
    idle = IdleTracker(clock)
    clock.now += 250
    idle.touch()
    clock.now += 250
    assert not idle.expired(300)
    assert idle.idle_seconds() == 250


def test_zero_or_none_never_expires():
    clock = FakeClock()
    idle = IdleTracker(clock)
    clock.now += 10**6
    assert not idle.expired(0)
    assert not idle.expired(None)
    assert not idle.expired(-5)

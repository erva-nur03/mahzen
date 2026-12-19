from mahzen.gui import protect


class FakeWindow:
    def update_idletasks(self):
        pass

    def winfo_id(self):
        return 111


class FakeUser32:
    def __init__(self, accept=(protect.WDA_EXCLUDEFROMCAPTURE, protect.WDA_MONITOR, protect.WDA_NONE), parent=222):
        self.accept = accept
        self.parent = parent
        self.calls = []

    def GetParent(self, hwnd):
        return self.parent

    def SetWindowDisplayAffinity(self, hwnd, mode):
        self.calls.append((hwnd, mode))
        return 1 if mode in self.accept else 0


def test_enable_uses_exclude_from_capture_on_top_level_window():
    u = FakeUser32()
    assert protect.set_capture_protection(FakeWindow(), True, user32=u) is True
    assert u.calls == [(222, protect.WDA_EXCLUDEFROMCAPTURE)]


def test_enable_falls_back_to_monitor_mode_on_old_windows():
    u = FakeUser32(accept=(protect.WDA_MONITOR,))
    assert protect.set_capture_protection(FakeWindow(), True, user32=u) is True
    assert [m for _, m in u.calls] == [protect.WDA_EXCLUDEFROMCAPTURE, protect.WDA_MONITOR]


def test_disable_clears_protection():
    u = FakeUser32()
    assert protect.set_capture_protection(FakeWindow(), False, user32=u) is True
    assert u.calls == [(222, protect.WDA_NONE)]


def test_uses_child_handle_when_no_parent():
    u = FakeUser32(parent=0)
    protect.set_capture_protection(FakeWindow(), True, user32=u)
    assert u.calls[0][0] == 111


def test_returns_false_when_api_refuses():
    u = FakeUser32(accept=())
    assert protect.set_capture_protection(FakeWindow(), True, user32=u) is False


def test_returns_false_on_exception():
    class Broken(FakeUser32):
        def SetWindowDisplayAffinity(self, hwnd, mode):
            raise OSError("boom")

    assert protect.set_capture_protection(FakeWindow(), True, user32=Broken()) is False


def test_returns_false_off_windows(monkeypatch):
    monkeypatch.setattr(protect.os, "name", "posix")
    assert protect.set_capture_protection(FakeWindow(), True) is False

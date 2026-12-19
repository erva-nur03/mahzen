import json

from mahzen import settings


def test_missing_file_gives_defaults(tmp_path):
    data = settings.load(tmp_path / "yok.json")
    assert data == {
        "vault_path": settings.default_vault_path(),
        "auto_lock_minutes": settings.DEFAULT_AUTO_LOCK,
        "capture_protection": True,
        "lock_on_minimize": False,
        "login_failures": 0,
        "last_failure_at": 0.0,
    }


def test_save_and_load_roundtrip(tmp_path):
    path = tmp_path / "alt" / "settings.json"
    stored = {
        "vault_path": str(tmp_path / "kasam"),
        "auto_lock_minutes": 15,
        "capture_protection": False,
        "lock_on_minimize": True,
        "login_failures": 4,
        "last_failure_at": 1_800_000_000.5,
    }
    settings.save(stored, path)
    assert settings.load(path) == stored
    assert not list(path.parent.glob("*.part"))


def test_unicode_path_roundtrip(tmp_path):
    path = tmp_path / "settings.json"
    name = str(tmp_path / "Şifreli Kasa ğüöçı")
    settings.save({"vault_path": name, "auto_lock_minutes": 0}, path)
    assert settings.load(path)["vault_path"] == name
    assert settings.load(path)["auto_lock_minutes"] == 0


def test_corrupt_json_gives_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{bu json degil", encoding="utf-8")
    assert settings.load(path)["auto_lock_minutes"] == settings.DEFAULT_AUTO_LOCK


def test_non_dict_json_gives_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("[1, 2, 3]", encoding="utf-8")
    assert settings.load(path)["vault_path"] == settings.default_vault_path()


def test_invalid_values_are_ignored(tmp_path):
    path = tmp_path / "settings.json"
    for bad in (7, "5", True, None, -1, 3.5):
        path.write_text(json.dumps({"vault_path": "  ", "auto_lock_minutes": bad}), encoding="utf-8")
        data = settings.load(path)
        assert data["auto_lock_minutes"] == settings.DEFAULT_AUTO_LOCK, bad
        assert data["vault_path"] == settings.default_vault_path()


def test_invalid_capture_protection_ignored(tmp_path):
    path = tmp_path / "settings.json"
    for bad in ("evet", 1, None, []):
        path.write_text(json.dumps({"capture_protection": bad}), encoding="utf-8")
        assert settings.load(path)["capture_protection"] is True, bad


def test_invalid_new_settings_ignored(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps(
            {
                "lock_on_minimize": "evet",
                "login_failures": -3,
                "last_failure_at": "dün",
            }
        ),
        encoding="utf-8",
    )
    data = settings.load(path)
    assert data["lock_on_minimize"] is False
    assert data["login_failures"] == 0
    assert data["last_failure_at"] == 0.0
    for bad in (True, 10**6, 1.5, None):
        path.write_text(json.dumps({"login_failures": bad}), encoding="utf-8")
        assert settings.load(path)["login_failures"] == 0, bad


def test_settings_path_is_under_config_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    p = settings.settings_path()
    assert p.name == "settings.json"
    assert p.parent.name == "Mahzen"
    assert tmp_path in p.parents

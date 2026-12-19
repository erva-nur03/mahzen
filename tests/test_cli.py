"""CLI uçtan uca: init -> add -> list -> get -> passwd -> rm."""

import getpass

import pytest

from mahzen import cli, vault as vault_module
from tests.conftest import FAST_KDF


@pytest.fixture(autouse=True)
def fast_default_kdf(monkeypatch):
    monkeypatch.setattr(vault_module, "DEFAULT_KDF", FAST_KDF)


def _feed_passwords(monkeypatch, *answers):
    it = iter(answers)
    monkeypatch.setattr(getpass, "getpass", lambda prompt="": next(it))


def test_full_flow(tmp_path, monkeypatch, capsys):
    kasa = str(tmp_path / "kasa")
    src = tmp_path / "not.txt"
    src.write_text("merhaba dünya", encoding="utf-8")
    out_dir = tmp_path / "cikti"

    _feed_passwords(monkeypatch, "parola-12345", "parola-12345")
    assert cli.main(["--vault", kasa, "init"]) == 0

    _feed_passwords(monkeypatch, "parola-12345")
    assert cli.main(["--vault", kasa, "add", str(src)]) == 0

    _feed_passwords(monkeypatch, "parola-12345")
    assert cli.main(["--vault", kasa, "list"]) == 0
    assert "not.txt" in capsys.readouterr().out

    _feed_passwords(monkeypatch, "parola-12345")
    assert cli.main(["--vault", kasa, "get", "1", "-o", str(out_dir)]) == 0
    assert (out_dir / "not.txt").read_text(encoding="utf-8") == "merhaba dünya"

    _feed_passwords(monkeypatch, "parola-12345", "yeni-parola-99", "yeni-parola-99")
    assert cli.main(["--vault", kasa, "passwd"]) == 0

    _feed_passwords(monkeypatch, "yeni-parola-99")
    assert cli.main(["--vault", kasa, "rm", "1", "-y"]) == 0


def test_rename_verify_backup(tmp_path, monkeypatch, capsys):
    kasa = str(tmp_path / "kasa")
    src = tmp_path / "belge.txt"
    src.write_text("icerik", encoding="utf-8")
    _feed_passwords(monkeypatch, "parola-12345", "parola-12345")
    cli.main(["--vault", kasa, "init"])
    _feed_passwords(monkeypatch, "parola-12345")
    cli.main(["--vault", kasa, "add", str(src)])

    _feed_passwords(monkeypatch, "parola-12345")
    assert cli.main(["--vault", kasa, "rename", "1", "yeni.txt"]) == 0
    _feed_passwords(monkeypatch, "parola-12345")
    assert cli.main(["--vault", kasa, "verify"]) == 0
    assert "sağlam" in capsys.readouterr().out

    out = tmp_path / "yedek.zip"
    _feed_passwords(monkeypatch, "parola-12345")
    assert cli.main(["--vault", kasa, "backup", str(out)]) == 0
    assert out.is_file()

    # blob'u boz: verify hata kodu dönmeli
    blob = next((tmp_path / "kasa" / "blobs").iterdir())
    blob.write_bytes(b"bozuk")
    _feed_passwords(monkeypatch, "parola-12345")
    assert cli.main(["--vault", kasa, "verify"]) == 1
    assert "sorunlu" in capsys.readouterr().err


def test_wrong_password_returns_error(tmp_path, monkeypatch, capsys):
    kasa = str(tmp_path / "kasa")
    _feed_passwords(monkeypatch, "parola-12345", "parola-12345")
    cli.main(["--vault", kasa, "init"])

    _feed_passwords(monkeypatch, "yanlis")
    assert cli.main(["--vault", kasa, "list"]) == 1
    assert "Parola yanlış" in capsys.readouterr().err


def test_short_password_rejected(tmp_path, monkeypatch, capsys):
    _feed_passwords(monkeypatch, "kisa")
    assert cli.main(["--vault", str(tmp_path / "kasa"), "init"]) == 1
    assert "en az 12" in capsys.readouterr().err

    _feed_passwords(monkeypatch, "onbirkarakte")  # 12 karakter: kabul
    _feed_passwords(monkeypatch, "elli-ikinci")  # 11 karakter: reddedilmeli
    assert cli.main(["--vault", str(tmp_path / "kasa2"), "init"]) == 1

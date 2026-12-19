import os
import sqlite3

import pytest

from mahzen import (
    CorruptDataError,
    EntryNotFoundError,
    Vault,
    VaultExistsError,
    VaultNotFoundError,
    WrongPasswordError,
)

PW = "ana-parola-123"


@pytest.fixture
def vault_dir(tmp_path):
    return tmp_path / "kasa"


@pytest.fixture
def sample(tmp_path):
    p = tmp_path / "Gizli Belge ğüşiöç.txt"
    p.write_bytes(b"cok gizli icerik\n" * 1000)
    return p


def test_create_open_and_wrong_password(vault_dir, fast_kdf):
    Vault.create(vault_dir, PW, kdf=fast_kdf).close()
    with Vault.open(vault_dir, PW) as v:
        assert v.list_files() == []
    with pytest.raises(WrongPasswordError):
        Vault.open(vault_dir, "yanlis-parola")


def test_create_twice_and_open_missing(vault_dir, tmp_path, fast_kdf):
    Vault.create(vault_dir, PW, kdf=fast_kdf).close()
    with pytest.raises(VaultExistsError):
        Vault.create(vault_dir, PW, kdf=fast_kdf)
    with pytest.raises(VaultNotFoundError):
        Vault.open(tmp_path / "yok", PW)


def test_add_list_export_roundtrip(vault_dir, sample, tmp_path, fast_kdf):
    with Vault.create(vault_dir, PW, kdf=fast_kdf) as v:
        entry = v.add_file(sample)
        assert entry.name == sample.name
        assert entry.size == sample.stat().st_size
        assert sample.exists()  # orijinal varsayılan olarak silinmez

    with Vault.open(vault_dir, PW) as v:
        entries = v.list_files()
        assert [e.name for e in entries] == [sample.name]
        out = v.export_file(entries[0].id, tmp_path / "cikti")
    assert out.read_bytes() == sample.read_bytes()
    assert out.name == sample.name


def test_nothing_sensitive_on_disk(vault_dir, sample, fast_kdf):
    secret_marker = b"cok gizli icerik"
    with Vault.create(vault_dir, PW, kdf=fast_kdf) as v:
        v.add_file(sample)

    for path in vault_dir.rglob("*"):
        if path.is_file():
            raw = path.read_bytes()
            assert secret_marker not in raw, f"düz metin sızdı: {path}"
            assert "Gizli Belge".encode() not in raw, f"dosya adı sızdı: {path}"
            assert "Gizli Belge" not in path.name


def test_delete_original(vault_dir, sample, fast_kdf):
    with Vault.create(vault_dir, PW, kdf=fast_kdf) as v:
        v.add_file(sample, delete_original=True)
    assert not sample.exists()


def test_add_missing_file(vault_dir, tmp_path, fast_kdf):
    with Vault.create(vault_dir, PW, kdf=fast_kdf) as v:
        with pytest.raises(FileNotFoundError):
            v.add_file(tmp_path / "yok.txt")
        assert v.list_files() == []


def test_export_does_not_overwrite(vault_dir, sample, tmp_path, fast_kdf):
    out_dir = tmp_path / "cikti"
    with Vault.create(vault_dir, PW, kdf=fast_kdf) as v:
        fid = v.add_file(sample).id
        a = v.export_file(fid, out_dir)
        b = v.export_file(fid, out_dir)
    assert a != b
    assert b.name.endswith(" (1).txt")


def test_empty_file(vault_dir, tmp_path, fast_kdf):
    empty = tmp_path / "bos.bin"
    empty.write_bytes(b"")
    with Vault.create(vault_dir, PW, kdf=fast_kdf) as v:
        fid = v.add_file(empty).id
        out = v.export_file(fid, tmp_path / "cikti")
    assert out.read_bytes() == b""


def test_remove_file(vault_dir, sample, fast_kdf):
    with Vault.create(vault_dir, PW, kdf=fast_kdf) as v:
        fid = v.add_file(sample).id
        assert len(list((vault_dir / "blobs").iterdir())) == 1
        v.remove_file(fid)
        assert v.list_files() == []
        assert list((vault_dir / "blobs").iterdir()) == []
        with pytest.raises(EntryNotFoundError):
            v.remove_file(fid)
        with pytest.raises(EntryNotFoundError):
            v.export_file(fid, vault_dir)


def test_change_password_keeps_files(vault_dir, sample, tmp_path, fast_kdf):
    with Vault.create(vault_dir, PW, kdf=fast_kdf) as v:
        fid = v.add_file(sample).id
        v.change_password("yeni-parola-456", kdf=fast_kdf)

    with pytest.raises(WrongPasswordError):
        Vault.open(vault_dir, PW)
    with Vault.open(vault_dir, "yeni-parola-456") as v:
        out = v.export_file(fid, tmp_path / "cikti")
    assert out.read_bytes() == sample.read_bytes()


def test_tampered_blob_leaves_no_output(vault_dir, sample, tmp_path, fast_kdf):
    out_dir = tmp_path / "cikti"
    with Vault.create(vault_dir, PW, kdf=fast_kdf) as v:
        fid = v.add_file(sample).id
        blob = next((vault_dir / "blobs").iterdir())
        raw = bytearray(blob.read_bytes())
        raw[-1] ^= 0xFF
        blob.write_bytes(bytes(raw))
        with pytest.raises(CorruptDataError):
            v.export_file(fid, out_dir)
    assert not out_dir.exists() or list(out_dir.iterdir()) == []  # ne dosya ne .part kalır


def test_missing_blob_reports_corruption(vault_dir, sample, tmp_path, fast_kdf):
    with Vault.create(vault_dir, PW, kdf=fast_kdf) as v:
        fid = v.add_file(sample).id
        next((vault_dir / "blobs").iterdir()).unlink()
        with pytest.raises(CorruptDataError):
            v.export_file(fid, tmp_path / "cikti")


def test_malicious_filename_cannot_escape(vault_dir, tmp_path, fast_kdf):
    from mahzen import crypto
    from mahzen.vault import _NAME_AAD

    src = tmp_path / "x.txt"
    src.write_bytes(b"abc")
    with Vault.create(vault_dir, PW, kdf=fast_kdf) as v:
        fid = v.add_file(src).id
        # Kayıttaki adı '../../kacis.txt' ile değiştir (kasa anahtarını bilen biri bunu yapabilir).
        _, meta_key = v._keys()
        evil = crypto.seal(meta_key, b"../../kacis.txt", _NAME_AAD)
        v._conn.execute("UPDATE files SET name_enc = ? WHERE id = ?", (evil, fid))
        v._conn.commit()
        out_dir = tmp_path / "a" / "b" / "cikti"
        out = v.export_file(fid, out_dir)
    assert out.parent == out_dir
    assert not (tmp_path / "kacis.txt").exists()


def test_tampered_kdf_params_rejected(vault_dir, fast_kdf):
    Vault.create(vault_dir, PW, kdf=fast_kdf).close()
    conn = sqlite3.connect(vault_dir / "vault.db")
    conn.execute("UPDATE vault_meta SET kdf_n = ?", (2**30,))
    conn.commit()
    conn.close()
    with pytest.raises(CorruptDataError):
        Vault.open(vault_dir, PW)


def test_rename_file(vault_dir, sample, tmp_path, fast_kdf):
    with Vault.create(vault_dir, PW, kdf=fast_kdf) as v:
        fid = v.add_file(sample).id
        entry = v.rename_file(fid, "  Yeni Ad ğüş.pdf ")
        assert entry.name == "Yeni Ad ğüş.pdf"
        assert entry.size == sample.stat().st_size
    with Vault.open(vault_dir, PW) as v:
        assert [e.name for e in v.list_files()] == ["Yeni Ad ğüş.pdf"]
        out = v.export_file(fid, tmp_path / "cikti")
    assert out.name == "Yeni Ad ğüş.pdf"
    assert out.read_bytes() == sample.read_bytes()
    for path in vault_dir.rglob("*"):
        if path.is_file():
            assert "Yeni Ad".encode() not in path.read_bytes()


def test_rename_validation(vault_dir, sample, fast_kdf):
    from mahzen import InvalidNameError

    with Vault.create(vault_dir, PW, kdf=fast_kdf) as v:
        fid = v.add_file(sample).id
        with pytest.raises(InvalidNameError):
            v.rename_file(fid, "   ")
        with pytest.raises(InvalidNameError):
            v.rename_file(fid, "a" * 201)
        with pytest.raises(EntryNotFoundError):
            v.rename_file(999, "x")
        # yol gezintisi temizlenir
        assert v.rename_file(fid, "../../kotu.txt").name == "kotu.txt"
        assert v.rename_file(fid, 'a:b*c?.txt').name == "a_b_c_.txt"


def test_verify_all_ok_and_detects_problems(vault_dir, tmp_path, fast_kdf):
    files = []
    for i in range(3):
        f = tmp_path / f"d{i}.bin"
        f.write_bytes(os.urandom(3000))
        files.append(f)
    with Vault.create(vault_dir, PW, kdf=fast_kdf) as v:
        ids = [v.add_file(f).id for f in files]
        total, problems = v.verify_all()
        assert (total, problems) == (3, [])

        # Hangi blob hangi kayda ait: veritabanından bul (blob adları rastgele).
        blob_dir = vault_dir / "blobs"
        corrupted = blob_dir / v._get_row(ids[0])[0]
        deleted = blob_dir / v._get_row(ids[1])[0]
        raw = bytearray(corrupted.read_bytes())
        raw[40] ^= 0x01
        corrupted.write_bytes(bytes(raw))
        deleted.unlink()

        seen = []
        total, problems = v.verify_all(lambda i, n, name: seen.append((i, n)))
        assert total == 3
        assert seen == [(1, 3), (2, 3), (3, 3)]
        assert len(problems) == 2
        assert all(isinstance(why, str) and why for _, why in problems)
        with pytest.raises(CorruptDataError):
            v.verify_file(ids[0])


def test_verify_detects_size_mismatch(vault_dir, sample, fast_kdf):
    with Vault.create(vault_dir, PW, kdf=fast_kdf) as v:
        fid = v.add_file(sample).id
        v._conn.execute("UPDATE files SET size = size + 1 WHERE id = ?", (fid,))
        v._conn.commit()
        with pytest.raises(CorruptDataError):
            v.verify_file(fid)


def test_backup_and_restore(vault_dir, sample, tmp_path, fast_kdf):
    import zipfile

    backup = tmp_path / "yedek" / "kasa.zip"
    backup.parent.mkdir()
    with Vault.create(vault_dir, PW, kdf=fast_kdf) as v:
        v.add_file(sample)
        assert v.backup_to(backup) == backup
        # kasa klasörünün içine yedek alınamaz
        with pytest.raises(Exception, match="içine"):
            v.backup_to(vault_dir / "blobs" / "x.zip")
    assert not list(backup.parent.glob("*.part"))

    restored = tmp_path / "geri"
    with zipfile.ZipFile(backup) as z:
        names = z.namelist()
        assert "vault.db" in names and any(n.startswith("blobs/") for n in names)
        z.extractall(restored)
    with Vault.open(restored, PW) as v:
        out = v.export_file(v.list_files()[0].id, tmp_path / "cikti")
    assert out.read_bytes() == sample.read_bytes()


def test_backup_contains_no_plaintext(vault_dir, sample, tmp_path, fast_kdf):
    backup = tmp_path / "kasa.zip"
    with Vault.create(vault_dir, PW, kdf=fast_kdf) as v:
        v.add_file(sample)
        v.backup_to(backup)
    raw = backup.read_bytes()
    assert b"cok gizli icerik" not in raw
    assert "Gizli Belge".encode() not in raw


def test_open_temp_and_cleanup_on_close(vault_dir, sample, fast_kdf):
    v = Vault.create(vault_dir, PW, kdf=fast_kdf)
    fid = v.add_file(sample).id
    path = v.open_temp(fid)
    assert path.name == sample.name
    assert path.read_bytes() == sample.read_bytes()
    assert path.parent.name.startswith("mahzen_open_")

    second = v.open_temp(fid)
    assert second.parent != path.parent

    v.close()
    assert not path.exists() and not second.exists()
    assert not path.parent.exists()
    assert v.leftover_temp == []


def test_open_temp_failure_leaves_nothing(vault_dir, sample, fast_kdf):
    import tempfile
    from pathlib import Path

    with Vault.create(vault_dir, PW, kdf=fast_kdf) as v:
        fid = v.add_file(sample).id
        next((vault_dir / "blobs").iterdir()).unlink()
        before = set(Path(tempfile.gettempdir()).glob("mahzen_open_*"))
        with pytest.raises(CorruptDataError):
            v.open_temp(fid)
        assert set(Path(tempfile.gettempdir()).glob("mahzen_open_*")) == before


def test_close_reports_leftover_when_cleanup_fails(vault_dir, sample, fast_kdf, monkeypatch):
    from mahzen import vault as vault_module

    v = Vault.create(vault_dir, PW, kdf=fast_kdf)
    path = v.open_temp(v.add_file(sample).id)
    real_rmtree = vault_module.shutil.rmtree
    monkeypatch.setattr(vault_module.shutil, "rmtree", lambda *a, **k: None)  # silinemiyor gibi
    v.close()
    assert v.leftover_temp == [path.parent]
    monkeypatch.setattr(vault_module.shutil, "rmtree", real_rmtree)
    from mahzen.vault import sweep_stale_temp

    assert sweep_stale_temp() >= 1
    assert not path.parent.exists()


def test_vault_usable_from_worker_threads(vault_dir, tmp_path, fast_kdf):
    """Arayüz uzun işleri arka plan iş parçacığında çalıştırır; kasa buna dayanmalı."""
    import threading

    files = []
    for i in range(6):
        f = tmp_path / f"dosya{i}.txt"
        f.write_bytes(os.urandom(5000))
        files.append(f)

    errors = []
    with Vault.create(vault_dir, PW, kdf=fast_kdf) as v:

        def work(batch):
            try:
                for f in batch:
                    v.add_file(f)
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        threads = [threading.Thread(target=work, args=(files[i::2],)) for i in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == []
        entries = v.list_files()
        assert sorted(e.name for e in entries) == sorted(f.name for f in files)

        out = {}

        def export():
            out["path"] = v.export_file(entries[0].id, tmp_path / "cikti")

        t = threading.Thread(target=export)
        t.start()
        t.join()
        assert out["path"].exists()


def test_closed_vault_refuses_use(vault_dir, fast_kdf):
    v = Vault.create(vault_dir, PW, kdf=fast_kdf)
    v.close()
    with pytest.raises(RuntimeError):
        v.list_files()

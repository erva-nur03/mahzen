"""Kasa: SQLite (üst bilgi) + blobs/ klasörü (şifreli dosyalar).

Disk düzeni:
    <kasa_klasörü>/
        vault.db            -> sarılı kasa anahtarı, KDF parametreleri, kayıt listesi
        blobs/<rastgele>.mhz -> şifreli dosyalar (orijinal ad diskte görünmez)

Şifreli olanlar : dosya içerikleri, orijinal dosya adları, kasa anahtarı.
Açıkta olanlar  : dosya sayısı, boyutlar, eklenme zamanı (README'de açıklandı).
"""

from __future__ import annotations

import functools
import os
import re
import secrets
import shutil
import sqlite3
import tempfile
import threading
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from . import crypto
from .crypto import KdfParams
from .errors import (
    CorruptDataError,
    EntryNotFoundError,
    InvalidNameError,
    MahzenError,
    VaultExistsError,
    VaultNotFoundError,
)

DB_NAME = "vault.db"
BLOB_DIR = "blobs"
BLOB_SUFFIX = ".mhz"
DEFAULT_KDF = KdfParams()
TEMP_PREFIX = "mahzen_open_"
MAX_NAME_LENGTH = 200
_NAME_AAD = b"name"

_SCHEMA = """
CREATE TABLE vault_meta (
    id             INTEGER PRIMARY KEY CHECK (id = 1),
    format_version INTEGER NOT NULL,
    kdf_salt       BLOB    NOT NULL,
    kdf_n          INTEGER NOT NULL,
    kdf_r          INTEGER NOT NULL,
    kdf_p          INTEGER NOT NULL,
    wrapped_key    BLOB    NOT NULL
);
CREATE TABLE files (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    blob_name TEXT    NOT NULL UNIQUE,
    name_enc  BLOB    NOT NULL,
    size      INTEGER NOT NULL,
    added_at  TEXT    NOT NULL
);
"""


def _locked(method):
    """Kasa işlemlerini sıraya sok: arayüz uzun işleri arka plan iş parçacığında çalıştırır."""

    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)

    return wrapper


@dataclass(frozen=True)
class VaultEntry:
    id: int
    name: str
    size: int
    added_at: str


class Vault:
    """Açık (kilidi çözülmüş) bir kasa. `with Vault.open(...) as v:` şeklinde kullan."""

    def __init__(self, path: Path, conn: sqlite3.Connection, vault_key: bytes) -> None:
        self._path = path
        self._conn = conn
        self._vault_key: bytes | None = vault_key
        self._meta_key: bytes | None = crypto.derive_meta_key(vault_key)
        self._lock = threading.RLock()
        self._temp_dirs: list[Path] = []
        self.leftover_temp: list[Path] = []  # kapanışta silinemeyen geçici klasörler

    # ------------------------------------------------------------------ oluştur / aç
    @classmethod
    def create(cls, path: str | Path, password: str, kdf: KdfParams | None = None) -> "Vault":
        path = Path(path)
        kdf = kdf or DEFAULT_KDF
        if (path / DB_NAME).exists():
            raise VaultExistsError(f"Bu klasörde zaten bir kasa var: {path}")
        path.mkdir(parents=True, exist_ok=True)
        (path / BLOB_DIR).mkdir(exist_ok=True)

        salt = crypto.generate_salt()
        kek = crypto.derive_kek(password, salt, kdf)
        vault_key = crypto.generate_vault_key()
        wrapped = crypto.wrap_key(kek, vault_key)

        conn = sqlite3.connect(path / DB_NAME, check_same_thread=False)
        try:
            conn.executescript(_SCHEMA)
            conn.execute(
                "INSERT INTO vault_meta VALUES (1, ?, ?, ?, ?, ?, ?)",
                (crypto.FORMAT_VERSION, salt, kdf.n, kdf.r, kdf.p, wrapped),
            )
            conn.commit()
        except Exception:
            conn.close()
            raise
        return cls(path, conn, vault_key)

    @classmethod
    def open(cls, path: str | Path, password: str) -> "Vault":
        path = Path(path)
        db_path = path / DB_NAME
        if not db_path.is_file():
            raise VaultNotFoundError(f"Bu klasörde kasa bulunamadı: {path}")

        conn = sqlite3.connect(db_path, check_same_thread=False)
        try:
            row = conn.execute(
                "SELECT kdf_salt, kdf_n, kdf_r, kdf_p, wrapped_key FROM vault_meta WHERE id = 1"
            ).fetchone()
            if row is None:
                raise CorruptDataError("Kasa üst bilgisi eksik")
            salt, n, r, p, wrapped = row
            kek = crypto.derive_kek(password, salt, KdfParams(n, r, p))
            vault_key = crypto.unwrap_key(kek, wrapped)  # yanlış parola -> WrongPasswordError
        except Exception:
            conn.close()
            raise
        return cls(path, conn, vault_key)

    # ------------------------------------------------------------------ yaşam döngüsü
    @_locked
    def close(self) -> None:
        """Bağlantıyı kapat ve anahtar referanslarını bırak.

        Açılmış geçici kopyalar da silinir (silinemeyenler `leftover_temp` içinde kalır).
        Not: Python'da bellekteki baytları garantili silemeyiz; bu "en iyi çaba"dır.
        """
        self.leftover_temp = self.cleanup_temp()
        self._vault_key = None
        self._meta_key = None
        self._conn.close()

    def __enter__(self) -> "Vault":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

    def _keys(self) -> tuple[bytes, bytes]:
        if self._vault_key is None or self._meta_key is None:
            raise RuntimeError("Kasa kapalı")
        return self._vault_key, self._meta_key

    # ------------------------------------------------------------------ işlemler
    @_locked
    def add_file(self, src: str | Path, *, delete_original: bool = False) -> VaultEntry:
        """Dosyayı şifreleyip kasaya ekle. Orijinal varsayılan olarak SİLİNMEZ."""
        vault_key, meta_key = self._keys()
        src = Path(src)
        if not src.is_file():
            raise FileNotFoundError(f"Dosya bulunamadı: {src}")

        blob_name = secrets.token_hex(16) + BLOB_SUFFIX
        blob_path = self._path / BLOB_DIR / blob_name
        tmp_path = blob_path.with_name(blob_name + ".part")
        try:
            with open(src, "rb") as fin, open(tmp_path, "wb") as fout:
                size = crypto.encrypt_stream(vault_key, fin, fout)
                fout.flush()
                os.fsync(fout.fileno())
            os.replace(tmp_path, blob_path)

            name_enc = crypto.seal(meta_key, src.name.encode("utf-8"), _NAME_AAD)
            added_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
            cur = self._conn.execute(
                "INSERT INTO files (blob_name, name_enc, size, added_at) VALUES (?, ?, ?, ?)",
                (blob_name, name_enc, size, added_at),
            )
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            tmp_path.unlink(missing_ok=True)
            blob_path.unlink(missing_ok=True)
            raise

        if delete_original:
            # Normal silme: SSD/yedek/geri dönüşüm kutusu nedeniyle güvenli imha DEĞİLDİR.
            src.unlink()
        return VaultEntry(cur.lastrowid, src.name, size, added_at)

    @_locked
    def list_files(self) -> list[VaultEntry]:
        _, meta_key = self._keys()
        rows = self._conn.execute(
            "SELECT id, name_enc, size, added_at FROM files ORDER BY id"
        ).fetchall()
        return [
            VaultEntry(
                id=fid,
                name=crypto.unseal(meta_key, name_enc, _NAME_AAD).decode("utf-8"),
                size=size,
                added_at=added_at,
            )
            for fid, name_enc, size, added_at in rows
        ]

    @_locked
    def export_file(self, file_id: int, dest_dir: str | Path) -> Path:
        """Dosyayı çözüp dest_dir'e yaz. Aynı ad varsa ezmez: 'ad (1).uzantı' kullanır."""
        vault_key, meta_key = self._keys()
        blob_name, name_enc = self._get_row(file_id)
        name = _safe_filename(crypto.unseal(meta_key, name_enc, _NAME_AAD).decode("utf-8"))

        blob_path = self._path / BLOB_DIR / blob_name
        if not blob_path.is_file():
            raise CorruptDataError("Şifreli dosya diskte bulunamadı (silinmiş olabilir)")

        dest_dir = Path(dest_dir)
        dest_dir.mkdir(parents=True, exist_ok=True)
        target = _unique_path(dest_dir, name)
        tmp = target.with_name(target.name + ".part")
        try:
            with open(blob_path, "rb") as fin, open(tmp, "wb") as fout:
                crypto.decrypt_stream(vault_key, fin, fout)
            os.replace(tmp, target)  # yalnızca doğrulama başarılıysa görünür olur
        except Exception:
            tmp.unlink(missing_ok=True)
            raise
        return target

    @_locked
    def remove_file(self, file_id: int) -> None:
        blob_name, _ = self._get_row(file_id)
        self._conn.execute("DELETE FROM files WHERE id = ?", (file_id,))
        self._conn.commit()
        # Önce kayıt silinir; yarıda kesilirse geriye zararsız yetim blob kalır.
        (self._path / BLOB_DIR / blob_name).unlink(missing_ok=True)

    @_locked
    def change_password(self, new_password: str, kdf: KdfParams | None = None) -> None:
        """Ana parolayı değiştir. Dosyalar yeniden şifrelenmez; yalnızca anahtar yeniden sarılır."""
        vault_key, _ = self._keys()
        kdf = kdf or DEFAULT_KDF
        salt = crypto.generate_salt()
        kek = crypto.derive_kek(new_password, salt, kdf)
        wrapped = crypto.wrap_key(kek, vault_key)
        self._conn.execute(
            "UPDATE vault_meta SET kdf_salt = ?, kdf_n = ?, kdf_r = ?, kdf_p = ?, wrapped_key = ? "
            "WHERE id = 1",
            (salt, kdf.n, kdf.r, kdf.p, wrapped),
        )
        self._conn.commit()

    @_locked
    def rename_file(self, file_id: int, new_name: str) -> VaultEntry:
        """Dosyayı yeniden şifrelemeden adını değiştir (ad zaten ayrı ve şifreli saklanır)."""
        _, meta_key = self._keys()
        name = new_name.strip()
        if not name:
            raise InvalidNameError("Dosya adı boş olamaz")
        if len(name) > MAX_NAME_LENGTH:
            raise InvalidNameError(f"Dosya adı en fazla {MAX_NAME_LENGTH} karakter olabilir")
        name = _safe_filename(name)
        self._get_row(file_id)
        self._conn.execute(
            "UPDATE files SET name_enc = ? WHERE id = ?",
            (crypto.seal(meta_key, name.encode("utf-8"), _NAME_AAD), file_id),
        )
        self._conn.commit()
        size, added_at = self._conn.execute(
            "SELECT size, added_at FROM files WHERE id = ?", (file_id,)
        ).fetchone()
        return VaultEntry(file_id, name, size, added_at)

    @_locked
    def verify_file(self, file_id: int) -> None:
        """Dosyayı çözmeyi dener (hiçbir yere yazmaz). Sorun varsa CorruptDataError fırlatır."""
        vault_key, _ = self._keys()
        blob_name, _ = self._get_row(file_id)
        (expected_size,) = self._conn.execute(
            "SELECT size FROM files WHERE id = ?", (file_id,)
        ).fetchone()
        blob_path = self._path / BLOB_DIR / blob_name
        if not blob_path.is_file():
            raise CorruptDataError("Şifreli dosya diskte bulunamadı (silinmiş olabilir)")
        with open(blob_path, "rb") as fin:
            actual = crypto.decrypt_stream(vault_key, fin, _NullSink())
        if actual != expected_size:
            raise CorruptDataError("Dosya boyutu kayıtla uyuşmuyor")

    def verify_all(
        self, progress: Callable[[int, int, str], None] | None = None
    ) -> tuple[int, list[tuple[VaultEntry, str]]]:
        """Tüm dosyaları doğrula. (toplam, [(kayıt, sorun)]) döndürür."""
        entries = self.list_files()
        problems: list[tuple[VaultEntry, str]] = []
        for i, entry in enumerate(entries, start=1):
            if progress:
                progress(i, len(entries), entry.name)
            try:
                self.verify_file(entry.id)
            except (MahzenError, OSError) as exc:
                problems.append((entry, str(exc)))
        return len(entries), problems

    @_locked
    def backup_to(self, dest: str | Path) -> Path:
        """Kasayı (şifreli haliyle) tek bir zip olarak yedekle.

        Zip'i bir klasöre çıkarıp o klasörü kasa klasörü olarak seçersen aynı ana
        parolayla açılır. Yedek de şifrelidir; bulutta/USB'de saklamak güvenlidir.
        """
        self._keys()
        dest = Path(dest)
        if self._path.resolve() in dest.resolve().parents:
            raise MahzenError("Yedek, kasa klasörünün içine kaydedilemez")
        blob_names = [
            row[0] for row in self._conn.execute("SELECT blob_name FROM files ORDER BY id")
        ]
        work = Path(tempfile.mkdtemp(prefix="mahzen_bk_"))
        tmp_zip = dest.with_name(dest.name + ".part")
        try:
            snapshot = work / DB_NAME
            target_db = sqlite3.connect(snapshot)
            try:
                self._conn.backup(target_db)  # tutarlı bir anlık görüntü
            finally:
                target_db.close()
            with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_STORED) as archive:
                archive.write(snapshot, DB_NAME)
                for blob_name in blob_names:
                    blob = self._path / BLOB_DIR / blob_name
                    if blob.is_file():
                        archive.write(blob, f"{BLOB_DIR}/{blob_name}")
            os.replace(tmp_zip, dest)
        finally:
            shutil.rmtree(work, ignore_errors=True)
            tmp_zip.unlink(missing_ok=True)
        return dest

    @_locked
    def open_temp(self, file_id: int) -> Path:
        """Dosyayı geçici bir klasöre çöz (varsayılan programla açmak için).

        Kasa kapanınca (close) geçici kopya silinir. Dosya açık kaldığı sürece diskte
        ŞİFRESİZ durur ve orijinal adını taşır.
        """
        tmp_dir = Path(tempfile.mkdtemp(prefix=TEMP_PREFIX))
        try:
            path = self.export_file(file_id, tmp_dir)
        except Exception:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            raise
        self._temp_dirs.append(tmp_dir)
        return path

    def cleanup_temp(self) -> list[Path]:
        """Açılmış geçici kopyaları sil. Silinemeyenleri (ör. başka program kullanıyor) döndürür."""
        left: list[Path] = []
        for directory in self._temp_dirs:
            shutil.rmtree(directory, ignore_errors=True)
            if directory.exists():
                left.append(directory)
        self._temp_dirs = left
        return left

    # ------------------------------------------------------------------ yardımcılar
    def _get_row(self, file_id: int) -> tuple[str, bytes]:
        row = self._conn.execute(
            "SELECT blob_name, name_enc FROM files WHERE id = ?", (file_id,)
        ).fetchone()
        if row is None:
            raise EntryNotFoundError(f"Kasada {file_id} numaralı kayıt yok")
        return row


class _NullSink:
    """Doğrulama için: çözülen veriyi bir yere yazmadan atar."""

    def write(self, data: bytes) -> int:
        return len(data)


def sweep_stale_temp() -> int:
    """Önceki oturumdan (çökme, açık dosya vb.) kalan geçici kopyaları sil. Silinen sayısını döndürür."""
    removed = 0
    for directory in Path(tempfile.gettempdir()).glob(TEMP_PREFIX + "*"):
        if directory.is_dir():
            shutil.rmtree(directory, ignore_errors=True)
            removed += 0 if directory.exists() else 1
    return removed


_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _safe_filename(name: str) -> str:
    """Yol gezintisini (../) ve Windows'ta geçersiz karakterleri engelle."""
    # Path().name kullanılmaz: Windows'ta "a:b.txt" içindeki "a:" sürücü harfi sayılıp silinirdi.
    last = name.replace("\\", "/").rstrip("/").split("/")[-1]
    name = _INVALID_CHARS.sub("_", last).strip(" .")
    return name or "dosya"


def _unique_path(directory: Path, name: str) -> Path:
    candidate = directory / name
    if not candidate.exists():
        return candidate
    stem, suffix = Path(name).stem, Path(name).suffix
    i = 1
    while True:
        candidate = directory / f"{stem} ({i}){suffix}"
        if not candidate.exists():
            return candidate
        i += 1

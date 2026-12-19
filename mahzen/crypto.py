"""Mahzen şifreleme çekirdeği.

Tasarım (kısaca):

  parola --scrypt--> KEK (anahtar şifreleme anahtarı)
  kasa anahtarı (rastgele 32 bayt) KEK ile AES-256-GCM kullanılarak sarılır.
      -> Parola değişince yalnızca bu sarma yenilenir, dosyalar yeniden
         şifrelenmez.
  kasa anahtarı --HKDF--> meta anahtarı (dosya adları için)
                    \\--> dosya başına ayrı anahtar (16 baytlık rastgele tuzla)

Dosyalar 1 MiB'lik parçalar halinde AES-256-GCM ile şifrelenir (büyük dosyalar
belleği doldurmaz). Her parçanın nonce'u sayaçtır; "son parça mı?" bilgisi ve
başlık, GCM'in doğrulanan ek verisine (AAD) girer. Böylece parçaları silmek,
sırasını değiştirmek veya dosyayı kısaltmak şifre çözerken fark edilir.

Kendi algoritmamızı yazmıyoruz: yalnızca `cryptography` kütüphanesinin
hazır yapıları kullanılıyor.
"""

from __future__ import annotations

import os
import struct
import unicodedata
from dataclasses import dataclass
from typing import BinaryIO

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from .errors import CorruptDataError, WrongPasswordError

KEY_LEN = 32  # AES-256
SALT_LEN = 16
NONCE_LEN = 12
TAG_LEN = 16

MAGIC = b"MAHZEN"
FORMAT_VERSION = 1
DEFAULT_CHUNK_SIZE = 1024 * 1024  # 1 MiB
MAX_CHUNK_SIZE = 64 * 1024 * 1024  # bozuk başlıkla dev bellek ayrılmasın
HEADER_LEN = len(MAGIC) + 1 + 4 + SALT_LEN  # magic + sürüm + chunk boyutu + tuz

_WRAP_AAD = b"mahzen/wrapped-key/v1"
_META_INFO = b"mahzen/meta/v1"
_FILE_INFO = b"mahzen/file/v1"


# --------------------------------------------------------------------------
# Parola -> KEK
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class KdfParams:
    """scrypt parametreleri. Varsayılan: N=2^18, r=8, p=1 (~256 MiB bellek, ~1 sn).

    Eski kasalar kendi parametreleriyle açılır; parola değiştirilince yenisine geçer.
    """

    n: int = 2**18
    r: int = 8
    p: int = 1

    def validate(self) -> None:
        """Kurcalanmış kasa dosyası aşırı bellek/CPU istemesin diye üst sınır."""
        if self.n < 2 or self.n & (self.n - 1):
            raise CorruptDataError("Geçersiz KDF parametresi (n)")
        if self.n > 2**20 or not (1 <= self.r <= 16) or not (1 <= self.p <= 4):
            raise CorruptDataError("KDF parametreleri izin verilen sınırların dışında")


def generate_salt() -> bytes:
    return os.urandom(SALT_LEN)


def _password_bytes(password: str) -> bytes:
    if not password:
        raise ValueError("Parola boş olamaz")
    # Aynı parola farklı işletim sistemlerinde aynı baytlara dönüşsün (ö, ş, ğ...).
    return unicodedata.normalize("NFC", password).encode("utf-8")


def derive_kek(password: str, salt: bytes, params: KdfParams) -> bytes:
    params.validate()
    kdf = Scrypt(salt=salt, length=KEY_LEN, n=params.n, r=params.r, p=params.p)
    return kdf.derive(_password_bytes(password))


# --------------------------------------------------------------------------
# Kasa anahtarı sarma / açma
# --------------------------------------------------------------------------
def generate_vault_key() -> bytes:
    return os.urandom(KEY_LEN)


def seal(key: bytes, plaintext: bytes, aad: bytes = b"") -> bytes:
    """Küçük veriyi şifrele. Çıktı: nonce (12) + şifreli metin + etiket (16)."""
    nonce = os.urandom(NONCE_LEN)
    return nonce + AESGCM(key).encrypt(nonce, plaintext, aad)


def unseal(key: bytes, sealed: bytes, aad: bytes = b"") -> bytes:
    if len(sealed) < NONCE_LEN + TAG_LEN:
        raise CorruptDataError("Şifreli veri çok kısa")
    nonce, body = sealed[:NONCE_LEN], sealed[NONCE_LEN:]
    try:
        return AESGCM(key).decrypt(nonce, body, aad)
    except InvalidTag:
        raise CorruptDataError("Şifreli veri doğrulanamadı (bozuk ya da kurcalanmış)") from None


def wrap_key(kek: bytes, vault_key: bytes) -> bytes:
    return seal(kek, vault_key, _WRAP_AAD)


def unwrap_key(kek: bytes, wrapped: bytes) -> bytes:
    """Sarılı kasa anahtarını açar. Başarısızlık = parola yanlış (ya da kasa bozuk)."""
    try:
        return unseal(kek, wrapped, _WRAP_AAD)
    except CorruptDataError:
        raise WrongPasswordError("Parola yanlış") from None


# --------------------------------------------------------------------------
# Alt anahtarlar
# --------------------------------------------------------------------------
def _hkdf(vault_key: bytes, info: bytes, salt: bytes | None = None) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=KEY_LEN, salt=salt, info=info).derive(vault_key)


def derive_meta_key(vault_key: bytes) -> bytes:
    return _hkdf(vault_key, _META_INFO)


def derive_file_key(vault_key: bytes, file_salt: bytes) -> bytes:
    return _hkdf(vault_key, _FILE_INFO, salt=file_salt)


# --------------------------------------------------------------------------
# Dosya akışı şifreleme (parçalı AES-256-GCM)
# --------------------------------------------------------------------------
def _read_exact(src: BinaryIO, n: int) -> bytes:
    """Dosya bitmedikçe tam n bayt oku (kısa okumalara karşı)."""
    buf = bytearray()
    while len(buf) < n:
        part = src.read(n - len(buf))
        if not part:
            break
        buf.extend(part)
    return bytes(buf)


def _nonce(counter: int) -> bytes:
    return counter.to_bytes(NONCE_LEN, "big")


def _aad(header: bytes, final: bool) -> bytes:
    return header + (b"\x01" if final else b"\x00")


def encrypt_stream(
    vault_key: bytes,
    src: BinaryIO,
    dst: BinaryIO,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
) -> int:
    """src'yi şifreleyip dst'ye yaz. Şifrelenen düz metin bayt sayısını döndürür."""
    if not 1 <= chunk_size <= MAX_CHUNK_SIZE:
        raise ValueError("Geçersiz chunk boyutu")

    file_salt = os.urandom(SALT_LEN)
    header = MAGIC + bytes([FORMAT_VERSION]) + struct.pack(">I", chunk_size) + file_salt
    aead = AESGCM(derive_file_key(vault_key, file_salt))
    dst.write(header)

    total = 0
    counter = 0
    current = _read_exact(src, chunk_size)
    while True:
        # Bir sonraki parçayı önceden oku: "son parça" olup olmadığını bilmeliyiz.
        nxt = _read_exact(src, chunk_size) if len(current) == chunk_size else b""
        final = not nxt
        dst.write(aead.encrypt(_nonce(counter), current, _aad(header, final)))
        total += len(current)
        counter += 1
        if final:
            return total
        current = nxt


def decrypt_stream(vault_key: bytes, src: BinaryIO, dst: BinaryIO) -> int:
    """Şifreli akışı çöz. Bozulma/kurcalama durumunda CorruptDataError fırlatır.

    DİKKAT: Hata sonda (ör. kısaltılmış dosya) fark edilebilir; o ana kadar
    dst'ye düz metin yazılmış olabilir. Çağıran, dst'yi geçici dosya yapıp
    yalnızca başarıda yerine koymalıdır (Vault.export_file bunu yapar).
    """
    header = _read_exact(src, HEADER_LEN)
    if len(header) != HEADER_LEN or header[: len(MAGIC)] != MAGIC:
        raise CorruptDataError("Bu bir Mahzen dosyası değil")
    version = header[len(MAGIC)]
    if version != FORMAT_VERSION:
        raise CorruptDataError(f"Desteklenmeyen dosya sürümü: {version}")
    (chunk_size,) = struct.unpack(">I", header[len(MAGIC) + 1 : len(MAGIC) + 5])
    if not 1 <= chunk_size <= MAX_CHUNK_SIZE:
        raise CorruptDataError("Geçersiz chunk boyutu")
    file_salt = header[len(MAGIC) + 5 :]
    aead = AESGCM(derive_file_key(vault_key, file_salt))

    enc_size = chunk_size + TAG_LEN
    total = 0
    counter = 0
    current = _read_exact(src, enc_size)
    while True:
        nxt = _read_exact(src, enc_size) if len(current) == enc_size else b""
        final = not nxt
        if len(current) < TAG_LEN:
            raise CorruptDataError("Dosya eksik (kısaltılmış olabilir)")
        try:
            plain = aead.decrypt(_nonce(counter), current, _aad(header, final))
        except InvalidTag:
            raise CorruptDataError(
                "Dosya doğrulanamadı: bozuk, kısaltılmış ya da kurcalanmış"
            ) from None
        dst.write(plain)
        total += len(plain)
        counter += 1
        if final:
            return total
        current = nxt

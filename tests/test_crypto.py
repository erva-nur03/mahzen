import io
import os

import pytest

from mahzen import crypto
from mahzen.crypto import HEADER_LEN, TAG_LEN
from mahzen.errors import CorruptDataError, WrongPasswordError

CHUNK = 64  # testte küçük parçalar: sınır durumlarını kolay yakalarız


def _enc(key: bytes, data: bytes, chunk: int = CHUNK) -> bytes:
    out = io.BytesIO()
    n = crypto.encrypt_stream(key, io.BytesIO(data), out, chunk_size=chunk)
    assert n == len(data)
    return out.getvalue()


def _dec(key: bytes, blob: bytes) -> bytes:
    out = io.BytesIO()
    crypto.decrypt_stream(key, io.BytesIO(blob), out)
    return out.getvalue()


@pytest.fixture
def key() -> bytes:
    return crypto.generate_vault_key()


@pytest.mark.parametrize(
    "size", [0, 1, CHUNK - 1, CHUNK, CHUNK + 1, 2 * CHUNK, 3 * CHUNK + 5]
)
def test_roundtrip_boundary_sizes(key, size):
    data = os.urandom(size)
    assert _dec(key, _enc(key, data)) == data


def test_roundtrip_default_chunk_size(key):
    data = os.urandom(crypto.DEFAULT_CHUNK_SIZE + 123)
    out = io.BytesIO()
    crypto.encrypt_stream(key, io.BytesIO(data), out)
    assert _dec(key, out.getvalue()) == data


def test_same_plaintext_gives_different_ciphertext(key):
    data = b"ayni icerik" * 10
    assert _enc(key, data) != _enc(key, data)


def test_wrong_key_fails(key):
    blob = _enc(key, b"gizli veri")
    with pytest.raises(CorruptDataError):
        _dec(crypto.generate_vault_key(), blob)


def test_flipped_bit_in_body_detected(key):
    blob = bytearray(_enc(key, os.urandom(200)))
    blob[HEADER_LEN + 3] ^= 0x01
    with pytest.raises(CorruptDataError):
        _dec(key, bytes(blob))


def test_flipped_bit_in_header_detected(key):
    blob = bytearray(_enc(key, os.urandom(200)))
    blob[-(TAG_LEN + 1)] ^= 0x01  # sondaki parçada
    with pytest.raises(CorruptDataError):
        _dec(key, bytes(blob))


def test_truncation_at_chunk_boundary_detected(key):
    blob = _enc(key, os.urandom(3 * CHUNK))
    enc_chunk = CHUNK + TAG_LEN
    truncated = blob[: HEADER_LEN + 2 * enc_chunk]  # tam parça sınırında kes
    with pytest.raises(CorruptDataError):
        _dec(key, truncated)


def test_truncation_mid_chunk_detected(key):
    blob = _enc(key, os.urandom(3 * CHUNK))
    with pytest.raises(CorruptDataError):
        _dec(key, blob[:-5])


def test_chunk_reordering_detected(key):
    blob = _enc(key, os.urandom(3 * CHUNK + 10))
    enc_chunk = CHUNK + TAG_LEN
    header, body = blob[:HEADER_LEN], blob[HEADER_LEN:]
    c0, c1, rest = body[:enc_chunk], body[enc_chunk : 2 * enc_chunk], body[2 * enc_chunk :]
    with pytest.raises(CorruptDataError):
        _dec(key, header + c1 + c0 + rest)


def test_appended_garbage_detected(key):
    blob = _enc(key, os.urandom(CHUNK))
    with pytest.raises(CorruptDataError):
        _dec(key, blob + b"x" * 5)


def test_not_a_mahzen_file(key):
    with pytest.raises(CorruptDataError):
        _dec(key, b"bu bir mahzen dosyasi degil, sadece duz metin" * 3)
    with pytest.raises(CorruptDataError):
        _dec(key, b"")


def test_wrap_unwrap_and_wrong_password(fast_kdf):
    salt = crypto.generate_salt()
    vault_key = crypto.generate_vault_key()
    wrapped = crypto.wrap_key(crypto.derive_kek("dogru-parola-1", salt, fast_kdf), vault_key)

    ok = crypto.unwrap_key(crypto.derive_kek("dogru-parola-1", salt, fast_kdf), wrapped)
    assert ok == vault_key
    with pytest.raises(WrongPasswordError):
        crypto.unwrap_key(crypto.derive_kek("yanlis-parola", salt, fast_kdf), wrapped)


def test_password_normalization_turkish_chars(fast_kdf):
    salt = crypto.generate_salt()
    composed = "şifre-ğüöçı-İ"  # NFC
    import unicodedata

    decomposed = unicodedata.normalize("NFD", composed)
    assert composed != decomposed
    assert crypto.derive_kek(composed, salt, fast_kdf) == crypto.derive_kek(decomposed, salt, fast_kdf)


def test_empty_password_rejected(fast_kdf):
    with pytest.raises(ValueError):
        crypto.derive_kek("", crypto.generate_salt(), fast_kdf)


def test_kdf_params_upper_bound():
    with pytest.raises(CorruptDataError):
        crypto.KdfParams(n=2**25, r=8, p=1).validate()
    with pytest.raises(CorruptDataError):
        crypto.KdfParams(n=1000, r=8, p=1).validate()


def test_seal_unseal_and_aad(key):
    sealed = crypto.seal(key, b"merhaba", b"ctx")
    assert crypto.unseal(key, sealed, b"ctx") == b"merhaba"
    with pytest.raises(CorruptDataError):
        crypto.unseal(key, sealed, b"baska-ctx")
    with pytest.raises(CorruptDataError):
        crypto.unseal(key, b"kisa")

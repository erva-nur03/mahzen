import pytest

from mahzen import KdfParams

# Testlerde hızlı olsun diye zayıf scrypt parametreleri (gerçek kullanımda varsayılan güçlü olanlar).
FAST_KDF = KdfParams(n=2**10, r=8, p=1)


@pytest.fixture
def fast_kdf() -> KdfParams:
    return FAST_KDF

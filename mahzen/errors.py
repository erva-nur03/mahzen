"""Mahzen'e özgü hatalar. Arayüz/CLI hepsini MahzenError ile yakalayabilir."""


class MahzenError(Exception):
    """Tüm Mahzen hatalarının tabanı."""


class WrongPasswordError(MahzenError):
    """Ana parola yanlış."""


class CorruptDataError(MahzenError):
    """Şifreli veri bozuk, eksik ya da kurcalanmış."""


class VaultExistsError(MahzenError):
    """Bu klasörde zaten bir kasa var."""


class VaultNotFoundError(MahzenError):
    """Bu klasörde kasa bulunamadı."""


class EntryNotFoundError(MahzenError):
    """İstenen kayıt kasada yok."""


class InvalidNameError(MahzenError):
    """Geçersiz dosya adı."""

"""Parola önerisi ve güç tahmini. Arayüzden bağımsız."""

from __future__ import annotations

import math
import secrets
from dataclasses import dataclass

MIN_PASSWORD_LENGTH = 12

# Karıştırılan karakterler (l/1/I, O/0) bilerek çıkarıldı: parola kâğıttan okunabilsin.
_LOWER = "abcdefghijkmnopqrstuvwxyz"
_UPPER = "ABCDEFGHJKLMNPQRSTUVWXYZ"
_DIGITS = "23456789"
_SYMBOLS = "!@#$%^&*-_+=?"
_ALL = _LOWER + _UPPER + _DIGITS + _SYMBOLS

_COMMON = {
    "password", "parola", "sifre", "şifre", "qwerty", "qwertyuiop", "asdfghjkl", "admin",
    "letmein", "welcome", "iloveyou", "123456", "12345678", "123456789", "1234567890",
    "111111", "000000", "abc123", "passw0rd", "p@ssw0rd", "mahzen", "kasa", "galatasaray",
    "fenerbahce", "besiktas", "trabzonspor",
}

# Elle yazılan parolalar karakter başına rastgele üretilmiş kadar belirsiz değildir;
# tahmini temkinli tutmak için karakter başına üst sınır koyuyoruz.
_MAX_BITS_PER_CHAR = 3.5

LABELS = ("Çok zayıf", "Zayıf", "Orta", "İyi", "Çok güçlü")
_THRESHOLDS = (28, 40, 56, 72)  # bit; altındakiler sırayla 0,1,2,3, üstü 4


@dataclass(frozen=True)
class Strength:
    score: int  # 0..4
    label: str
    bits: float


def generate_password(length: int = 20) -> str:
    """Kriptografik rastgelelikle (secrets) güçlü bir parola üret.

    Her karakter sınıfından (küçük, büyük, rakam, simge) en az bir karakter içerir.
    """
    if length < 12:
        raise ValueError("Parola en az 12 karakter olmalı")
    classes = (_LOWER, _UPPER, _DIGITS, _SYMBOLS)
    while True:
        password = "".join(secrets.choice(_ALL) for _ in range(length))
        if all(any(c in cls for c in password) for cls in classes):
            return password


def _pool_size(password: str) -> int:
    pool = 0
    if any(c.islower() and c.isascii() for c in password):
        pool += 26
    if any(c.isupper() and c.isascii() for c in password):
        pool += 26
    if any(c.isdigit() for c in password):
        pool += 10
    if any(c.isascii() and not c.isalnum() for c in password):
        pool += 33
    if any(not c.isascii() for c in password):
        pool += 32  # ş, ğ, ı, ö, ü, ç ve diğerleri
    return pool


def estimate_strength(password: str) -> Strength:
    """Kabaca bir güç tahmini. Gerçek bir kırma süresi hesabı DEĞİLDİR.

    Ardışık karakterler (aaa, 123, abc) çok az, bitişik olmayan tekrarlar yarım sayılır;
    yaygın parolalar doğrudan "çok zayıf" olur. Sözlük kelimelerinden oluşan cümleleri olduğundan
    güçlü gösterebilir; bu yüzden karakter başına bit sayısı temkinli tutuldu.
    """
    if not password:
        return Strength(0, "", 0.0)
    if password.casefold() in _COMMON:
        return Strength(0, LABELS[0], 0.0)

    seen: set[str] = set()
    effective = 0.0
    previous = ""
    for ch in password:
        adjacent = previous != "" and abs(ord(ch) - ord(previous)) <= 1
        if adjacent:
            effective += 0.25
        elif ch in seen:
            effective += 0.5
        else:
            effective += 1.0
        seen.add(ch)
        previous = ch

    per_char = min(math.log2(max(_pool_size(password), 2)), _MAX_BITS_PER_CHAR)
    bits = effective * per_char
    score = sum(bits >= t for t in _THRESHOLDS)
    return Strength(score, LABELS[score], bits)

"""Mahzen: internetsiz, yerel şifreli dosya kasası."""

from .crypto import KdfParams
from .errors import (
    CorruptDataError,
    EntryNotFoundError,
    InvalidNameError,
    MahzenError,
    VaultExistsError,
    VaultNotFoundError,
    WrongPasswordError,
)
from .vault import Vault, VaultEntry

__version__ = "0.5.1"

__all__ = [
    "Vault",
    "VaultEntry",
    "KdfParams",
    "MahzenError",
    "WrongPasswordError",
    "CorruptDataError",
    "VaultExistsError",
    "VaultNotFoundError",
    "EntryNotFoundError",
    "InvalidNameError",
]

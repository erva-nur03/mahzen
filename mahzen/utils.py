"""Küçük yardımcılar (CLI ve arayüz ortak kullanır)."""

from __future__ import annotations

from datetime import datetime


def format_size(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{int(size)} B" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{n} B"


def format_timestamp(iso: str) -> str:
    """ISO 8601 (UTC) zamanı yerel saate çevirip '01.12.2026 13:45' biçimine sokar."""
    try:
        return datetime.fromisoformat(iso).astimezone().strftime("%d.%m.%Y %H:%M")
    except (ValueError, OSError):
        return iso

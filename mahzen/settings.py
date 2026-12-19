"""Uygulama ayarları (kasa klasörü, otomatik kilit süresi).

Kasa içeriğiyle ilgisi yoktur; gizli bilgi içermez. Windows'ta
%APPDATA%\\Mahzen\\settings.json, diğerlerinde ~/.config/Mahzen/settings.json.
Dosya bozuksa ya da değerler geçersizse sessizce varsayılanlara dönülür.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

AUTO_LOCK_CHOICES = (1, 5, 15, 30, 0)  # dakika; 0 = asla
DEFAULT_AUTO_LOCK = 5


def default_vault_path() -> str:
    return str(Path.home() / "MahzenKasa")


def settings_path() -> Path:
    if os.name == "nt":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "Mahzen" / "settings.json"


def load(path: str | Path | None = None) -> dict:
    data: dict = {
        "vault_path": default_vault_path(),
        "auto_lock_minutes": DEFAULT_AUTO_LOCK,
        "capture_protection": True,
        "lock_on_minimize": False,
        "login_failures": 0,
        "last_failure_at": 0.0,
    }
    try:
        raw = json.loads(Path(path or settings_path()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return data
    if not isinstance(raw, dict):
        return data

    vault_path = raw.get("vault_path")
    if isinstance(vault_path, str) and vault_path.strip():
        data["vault_path"] = vault_path
    minutes = raw.get("auto_lock_minutes")
    if isinstance(minutes, int) and not isinstance(minutes, bool) and minutes in AUTO_LOCK_CHOICES:
        data["auto_lock_minutes"] = minutes
    protection = raw.get("capture_protection")
    if isinstance(protection, bool):
        data["capture_protection"] = protection
    lock_min = raw.get("lock_on_minimize")
    if isinstance(lock_min, bool):
        data["lock_on_minimize"] = lock_min
    failures = raw.get("login_failures")
    if isinstance(failures, int) and not isinstance(failures, bool) and 0 <= failures <= 1000:
        data["login_failures"] = failures
    last = raw.get("last_failure_at")
    if isinstance(last, (int, float)) and not isinstance(last, bool) and 0 <= last < 1e11:
        data["last_failure_at"] = float(last)
    return data


def save(data: dict, path: str | Path | None = None) -> None:
    target = Path(path or settings_path())
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".part")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, target)

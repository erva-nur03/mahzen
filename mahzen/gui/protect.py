"""Ekran görüntüsü / ekran kaydı koruması (yalnızca Windows).

Windows'un SetWindowDisplayAffinity özelliğini kullanır (WhatsApp, banka
uygulamaları vb. de aynısını yapar). Açıkken Mahzen penceresi ekran
görüntülerinde ve ekran kayıtlarında görünmez ya da siyah çıkar.

Sınırları:
  * Telefonla ekranın fotoğrafını çekmeyi engelleyemez.
  * Çekirdek düzeyinde çalışan ya da özel donanımlı yakalama araçlarını
    engelleyemez; amaç yanlışlıkla/rutin yakalamalara karşı bir katman eklemek.
  * Windows 10 (2004) ve üstünde pencere yakalamada tamamen görünmez olur;
    daha eski sürümlerde siyah dikdörtgen olarak görünür.
"""

from __future__ import annotations

import os

WDA_NONE = 0x00
WDA_MONITOR = 0x01  # yakalamada siyah görünür (eski Windows'ta da çalışır)
WDA_EXCLUDEFROMCAPTURE = 0x11  # yakalamada hiç görünmez (Windows 10 2004+)


def _real_user32():
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    user32.GetParent.argtypes = [wintypes.HWND]
    user32.GetParent.restype = wintypes.HWND
    user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
    return user32


def set_capture_protection(window, enabled: bool, user32=None) -> bool:
    """Pencerenin yakalanmasını engelle/serbest bırak. Başarılıysa True döner.

    `window`: Tk penceresi (winfo_id ve update_idletasks olmalı).
    `user32`: testlerde sahte nesne verilebilir; boşsa gerçek Windows API'si.
    """
    if user32 is None:
        try:
            user32 = _real_user32()
        except Exception:  # noqa: BLE001
            return False
        if user32 is None:  # Windows değil
            return False
    try:
        window.update_idletasks()
        child = window.winfo_id()
        # Tk'nin winfo_id()'si iç pencereyi verir; koruma üst düzey pencereye uygulanmalı.
        hwnd = user32.GetParent(child) or child
        modes = (WDA_EXCLUDEFROMCAPTURE, WDA_MONITOR) if enabled else (WDA_NONE,)
        for mode in modes:
            if user32.SetWindowDisplayAffinity(hwnd, mode):
                return True
        return False
    except Exception:  # noqa: BLE001
        return False

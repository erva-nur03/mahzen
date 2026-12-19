"""Mahzen masaüstü arayüzü (CustomTkinter).

Ekranlar:  LoginScreen (kasa oluştur / kilidi aç)
           -> VaultScreen (dosya listesi: ekle, aç, çıkar, sil, yeniden adlandır, doğrula, yedekle)
           -> ChangePasswordScreen

Uzun işler (scrypt, şifreleme) arka plan iş parçacığında çalışır ki pencere
donmasın; sonuç ana iş parçacığına bir kuyrukla döner (App.run_task).
Otomatik kilit: hareketsizlik süresi dolunca (ya da pencere küçültülünce, ayarlıysa)
kasa kapanır ve giriş ekranı gelir.
"""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
from datetime import date
from pathlib import Path
from tkinter import BooleanVar, PhotoImage, filedialog, messagebox
from typing import Callable

import customtkinter as ctk

from .. import settings
from ..errors import MahzenError, WrongPasswordError
from ..idle import IdleTracker
from ..passwords import MIN_PASSWORD_LENGTH, estimate_strength, generate_password
from ..throttle import LoginThrottle
from ..utils import format_size, format_timestamp
from ..vault import DB_NAME, Vault, VaultEntry, sweep_stale_temp
from .protect import set_capture_protection

ERROR_COLOR = "#ff6b6b"
WARN_COLOR = "#f0ad4e"
MUTED_COLOR = "gray60"
DANGER_COLOR = "#c0392b"
DANGER_HOVER = "#992d22"
CARD_TEXT_WIDTH = 380
CLIPBOARD_CLEAR_MS = 30_000
STRENGTH_COLORS = ("#c0392b", "#e67e22", "#f0ad4e", "#7dbb42", "#2ecc71")

TEMP_OPEN_WARNING = (
    "Dosya geçici olarak çözülüp bilgisayarındaki varsayılan programla açılacak.\n\n"
    "• Açık kaldığı sürece dosya diskte ŞİFRESİZ durur.\n"
    "• Kasayı kilitleyince ya da uygulamayı kapatınca geçici kopya silinir.\n"
    "• Açılan kopyada yaptığın değişiklikler kasaya kaydedilmez.\n\n"
    "Devam edilsin mi?"
)


def describe_error(exc: BaseException) -> str:
    """İstisnayı kullanıcıya gösterilecek Türkçe metne çevir."""
    if isinstance(exc, MahzenError):
        return str(exc)
    if isinstance(exc, PermissionError):
        return f"Erişim reddedildi: {exc}"
    if isinstance(exc, FileNotFoundError):
        return str(exc)
    return f"Beklenmeyen hata: {exc}"


def shorten(text: str, limit: int = 60) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"


def open_with_default_app(path: Path) -> None:
    """Dosyayı işletim sisteminin varsayılan programıyla aç."""
    if hasattr(os, "startfile"):  # Windows
        os.startfile(path)  # noqa: S606
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


# ======================================================================
# Uygulama penceresi
# ======================================================================
class App(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Mahzen")
        self.geometry("1020x680")
        self.minsize(900, 540)

        self.settings = settings.load()
        self.throttle = LoginThrottle.from_settings(self.settings)
        self.vault: Vault | None = None
        self.vault_path: Path | None = None
        self.idle = IdleTracker()
        self.is_busy = False
        self.dialog_depth = 0
        self.temp_warned = False
        self.current_screen = None
        self._clip_token: object | None = None
        self._icon_image = None

        try:
            sweep_stale_temp()  # önceki oturumdan kalmış geçici kopyalar
        except Exception:  # noqa: BLE001
            pass

        # Alt durum çubuğu önce paketlenir ki ekranlar onu aşağı itmesin.
        self.status_bar = ctk.CTkFrame(self, height=30, corner_radius=0)
        self.status_bar.pack(side="bottom", fill="x")
        self.status_label = ctk.CTkLabel(self.status_bar, text="", anchor="w")
        self.status_label.pack(side="left", padx=12, pady=4)
        self.progress = ctk.CTkProgressBar(self.status_bar, mode="indeterminate", width=160)

        for sequence in ("<Any-KeyPress>", "<Any-ButtonPress>", "<Motion>", "<MouseWheel>"):
            self.bind_all(sequence, self._on_activity, add="+")
        self.bind("<Unmap>", self._on_unmap, add="+")
        self.protocol("WM_DELETE_WINDOW", self.on_close)

        self.show_login()
        self.after(1000, self._check_idle)
        self.after(300, self.apply_capture_protection)  # pencere ekrana çıktıktan sonra
        self.after(250, self._set_icon)  # CustomTkinter kendi simgesini ~200 ms sonra koyar; sonra biz

    def _set_icon(self) -> None:
        """Pencere/görev çubuğu simgesi. Bulunamazsa ya da desteklenmezse sessizce atlanır."""
        try:
            if os.name == "nt":
                self.iconbitmap(str(ASSETS_DIR / "mahzen.ico"))
            else:
                self._icon_image = PhotoImage(file=str(ASSETS_DIR / "mahzen.png"))
                self.iconphoto(True, self._icon_image)
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------ ekranlar
    def show_screen(self, screen) -> None:
        if self.current_screen is not None:
            self.current_screen.destroy()
        self.current_screen = screen
        screen.pack(fill="both", expand=True)

    def show_login(self, notice: str | None = None) -> None:
        self.show_screen(LoginScreen(self, notice))

    def show_vault(self) -> None:
        self.show_screen(VaultScreen(self))

    def show_change_password(self) -> None:
        self.show_screen(ChangePasswordScreen(self))

    def lock(self, notice: str | None = None) -> None:
        """Kasayı kapat, anahtarı ve geçici kopyaları bırak, giriş ekranına dön."""
        leftovers: list = []
        if self.vault is not None:
            try:
                self.vault.close()
                leftovers = list(self.vault.leftover_temp)
            except Exception:  # noqa: BLE001
                pass
            self.vault = None
        if leftovers:
            extra = (
                "Açık olan bazı dosyaların geçici kopyası silinemedi (başka bir program "
                "kullanıyor olabilir); kapattıktan sonra Mahzen'i yeniden açınca temizlenir."
            )
            notice = f"{notice} {extra}" if notice else extra
        self.temp_warned = False
        self.set_status("")
        self.show_login(notice)

    # ------------------------------------------------------------ yardımcılar
    def set_status(self, text: str) -> None:
        self.status_label.configure(text=text)

    def save_settings(self) -> None:
        try:
            settings.save(self.settings)
        except OSError:
            pass  # ayar kaydedilemezse uygulama yine de çalışsın

    def save_throttle(self) -> None:
        self.settings.update(self.throttle.to_dict())
        self.save_settings()

    def apply_capture_protection(self) -> bool:
        """Ayara göre ekran görüntüsü/kayıt korumasını uygula (yalnızca Windows'ta etkili)."""
        return set_capture_protection(self, bool(self.settings.get("capture_protection", True)))

    def set_capture_protection_enabled(self, enabled: bool) -> None:
        self.settings["capture_protection"] = enabled
        self.save_settings()
        if not self.apply_capture_protection() and enabled and os.name == "nt":
            self.set_status("Ekran koruması bu Windows sürümünde etkinleştirilemedi.")

    def set_lock_on_minimize(self, enabled: bool) -> None:
        self.settings["lock_on_minimize"] = enabled
        self.save_settings()

    def copy_secret(self, text: str) -> None:
        """Panoya kopyala ve 30 sn sonra (hâlâ aynı içerikse) temizle."""
        self.clipboard_clear()
        self.clipboard_append(text)
        self.update()
        token = object()
        self._clip_token = token

        def clear() -> None:
            if self._clip_token is not token:
                return
            try:
                if self.clipboard_get() == text:
                    self.clipboard_clear()
                    self.clipboard_append("")
            except Exception:  # noqa: BLE001
                pass

        self.after(CLIPBOARD_CLEAR_MS, clear)

    def ask(self, fn: Callable, *args, **kwargs):
        """Yerel iletişim kutusu aç. Açıkken ve kapandıktan hemen sonra otomatik kilit tetiklenmez."""
        self.dialog_depth += 1
        try:
            return fn(*args, **kwargs)
        finally:
            self.dialog_depth -= 1
            self.idle.touch()

    def _on_activity(self, _event=None) -> None:
        self.idle.touch()

    def _check_idle(self) -> None:
        try:
            minutes = self.settings.get("auto_lock_minutes", 0)
            if (
                self.vault is not None
                and not self.is_busy
                and self.dialog_depth == 0
                and self.idle.expired(minutes * 60)
            ):
                self.lock("Hareketsiz kaldığın için kasa otomatik kilitlendi.")
        finally:
            self.after(1000, self._check_idle)

    # ------------------------------------------------------------ küçültünce kilitle
    def _on_unmap(self, event=None) -> None:
        if event is not None and event.widget is not self:
            return  # alt bileşenlerin Unmap olayları
        if self.settings.get("lock_on_minimize"):
            self.after(50, self._maybe_lock_on_minimize)

    def _maybe_lock_on_minimize(self) -> None:
        if self.vault is None or not self.settings.get("lock_on_minimize"):
            return
        if self.state() != "iconic":
            return
        if self.is_busy or self.dialog_depth > 0:
            self.after(1000, self._maybe_lock_on_minimize)  # iş bitince tekrar bak
            return
        self.lock("Pencere küçültüldüğü için kasa kilitlendi.")

    # ------------------------------------------------------------ arka plan işleri
    def run_task(
        self,
        job: Callable[[Callable[[str], None]], object],
        on_done: Callable[[bool, object], None],
        busy_text: str,
    ) -> None:
        """job(progress)'i arka plan iş parçacığında çalıştır; bitince on_done(başarılı_mı, sonuç_ya_da_hata).

        job içinden arayüze DOKUNMA; ilerleme metni için progress("...") çağır.
        """
        if self.is_busy:
            return
        self._set_busy(True, busy_text)
        results: queue.Queue = queue.Queue()

        def progress(text: str) -> None:
            results.put(("progress", text))

        def worker() -> None:
            try:
                results.put(("ok", job(progress)))
            except BaseException as exc:  # noqa: BLE001
                results.put(("error", exc))

        threading.Thread(target=worker, daemon=True).start()

        def poll() -> None:
            finished = None
            try:
                while True:
                    kind, value = results.get_nowait()
                    if kind == "progress":
                        self.set_status(value)
                    else:
                        finished = (kind, value)
                        break
            except queue.Empty:
                pass
            if finished is None:
                self.after(60, poll)
                return
            self._set_busy(False)
            kind, value = finished
            on_done(kind == "ok", value)

        self.after(60, poll)

    def _set_busy(self, busy: bool, text: str = "") -> None:
        self.is_busy = busy
        if busy:
            self.set_status(text)
            self.progress.pack(side="right", padx=12)
            self.progress.start()
        else:
            self.progress.stop()
            self.progress.pack_forget()
            self.set_status("")
        screen = self.current_screen
        if screen is not None and hasattr(screen, "on_busy_changed"):
            screen.on_busy_changed(busy)

    # ------------------------------------------------------------ kapanış
    def on_close(self) -> None:
        if self.is_busy and not self.ask(
            messagebox.askyesno,
            "İşlem sürüyor",
            "Bir işlem devam ediyor. Şimdi kapatırsan yarım kalabilir. Yine de çıkılsın mı?",
            parent=self,
        ):
            return
        if self.vault is not None:
            try:
                self.vault.close()
            except Exception:  # noqa: BLE001
                pass
            self.vault = None
        self.destroy()


# ======================================================================
# Ortak bileşenler
# ======================================================================
class StrengthIndicator(ctk.CTkFrame):
    """Parola gücü çubuğu + etiket."""

    def __init__(self, master) -> None:
        super().__init__(master, fg_color="transparent")
        self.bar = ctk.CTkProgressBar(self, width=200, height=8)
        self.bar.pack(side="left")
        self.bar.set(0)
        self.label = ctk.CTkLabel(self, text="", width=150, anchor="w")
        self.label.pack(side="left", padx=8)

    def show(self, password: str, generated: bool = False) -> None:
        if not password:
            self.bar.set(0)
            self.label.configure(text="")
            return
        if generated:
            score, text = 4, "Çok güçlü (rastgele)"
        else:
            strength = estimate_strength(password)
            score, text = strength.score, strength.label
        color = STRENGTH_COLORS[score]
        self.bar.set((score + 1) / 5)
        self.bar.configure(progress_color=color)
        self.label.configure(text=text, text_color=color)


class NewPasswordFields(ctk.CTkFrame):
    """Yeni parola + tekrar, Öner/Kopyala düğmeleri, güç göstergesi (oluşturma ve değiştirme ekranları)."""

    def __init__(self, master, app: App, label: str, confirm_label: str, on_submit=None) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.generated: str | None = None
        self._alive = True

        ctk.CTkLabel(self, text=label, anchor="w").pack(fill="x")
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", pady=(0, 4))
        self.entry = ctk.CTkEntry(row, show="•", width=210)
        self.entry.pack(side="left")
        ctk.CTkButton(row, text="Öner", width=60, command=self.suggest).pack(side="left", padx=(6, 0))
        ctk.CTkButton(row, text="Kopyala", width=70, command=self.copy).pack(side="left", padx=(6, 0))

        self.meter = StrengthIndicator(self)
        self.meter.pack(fill="x", pady=(0, 6))

        ctk.CTkLabel(self, text=confirm_label, anchor="w").pack(fill="x")
        self.confirm = ctk.CTkEntry(self, show="•", width=330)
        self.confirm.pack(anchor="w", pady=(0, 6))

        self.show_var = BooleanVar(value=False)
        ctk.CTkCheckBox(
            self, text="Parolayı göster", variable=self.show_var, command=self.toggle_show
        ).pack(anchor="w", pady=(0, 4))

        self.hint = ctk.CTkLabel(
            self,
            text=f"En az {MIN_PASSWORD_LENGTH} karakter. Uzun bir cümle ya da \"Öner\" ile üretilen parola en güvenlisidir.",
            text_color=MUTED_COLOR,
            wraplength=CARD_TEXT_WIDTH,
            justify="left",
        )
        self.hint.pack(anchor="w")

        self.entry.bind("<KeyRelease>", lambda _e: self.on_typed(), add="+")
        if on_submit is not None:
            self.entry.bind("<Return>", lambda _e: on_submit())
            self.confirm.bind("<Return>", lambda _e: on_submit())

    def destroy(self) -> None:
        self._alive = False
        super().destroy()

    def password(self) -> str:
        return self.entry.get()

    def confirmation(self) -> str:
        return self.confirm.get()

    def toggle_show(self) -> None:
        show = "" if self.show_var.get() else "•"
        self.entry.configure(show=show)
        self.confirm.configure(show=show)

    def on_typed(self) -> None:
        if not self._alive:
            return
        text = self.entry.get()
        self.meter.show(text, generated=(text == self.generated))

    def suggest(self) -> None:
        pw = generate_password()
        self.generated = pw
        for field in (self.entry, self.confirm):
            field.delete(0, "end")
            field.insert(0, pw)
        self.show_var.set(True)
        self.toggle_show()
        self.meter.show(pw, generated=True)
        self.hint.configure(
            text="Bu parolayı şimdi güvenli bir yere kaydet (kâğıt ya da parola yöneticisi). "
            "Unutursan dosyalarını geri getirmenin yolu yoktur.",
            text_color=WARN_COLOR,
        )

    def copy(self) -> None:
        text = self.entry.get()
        if not text:
            return
        self.app.copy_secret(text)
        self.hint.configure(
            text="Parola panoya kopyalandı; 30 saniye sonra temizlenecek.", text_color=MUTED_COLOR
        )

    def clear(self) -> None:
        self.generated = None
        for field in (self.entry, self.confirm):
            field.delete(0, "end")
        self.meter.show("")


def validate_new_password(password: str, confirmation: str) -> str | None:
    """Hata metnini döndürür; sorun yoksa None."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Parola en az {MIN_PASSWORD_LENGTH} karakter olmalı."
    if password != confirmation:
        return "Parolalar eşleşmiyor."
    return None


# ======================================================================
# Giriş / kasa oluşturma ekranı
# ======================================================================
class LoginScreen(ctk.CTkFrame):
    def __init__(self, app: App, notice: str | None = None) -> None:
        super().__init__(app, fg_color="transparent")
        self.app = app
        self.notice = notice
        self.card = None
        self.creating = False
        self._alive = True
        self.build()

    def destroy(self) -> None:
        self._alive = False
        super().destroy()

    @property
    def vault_path(self) -> Path:
        return Path(self.app.settings["vault_path"])

    def build(self) -> None:
        if self.card is not None:
            self.card.destroy()
        self.creating = not (self.vault_path / DB_NAME).is_file()
        self.show_var = BooleanVar(value=False)
        self.ack_var = BooleanVar(value=False)
        self.fields: NewPasswordFields | None = None

        if self.creating:
            # Oluşturma ekranı uzun; küçük pencerelerde/ekranlarda kaydırılabilsin.
            holder = ctk.CTkScrollableFrame(self, fg_color="transparent")
            holder.pack(fill="both", expand=True)
            card = ctk.CTkFrame(holder, corner_radius=16)
            card.pack(pady=16)
            self.card = holder
        else:
            card = ctk.CTkFrame(self, corner_radius=16)
            card.place(relx=0.5, rely=0.5, anchor="center")
            self.card = card

        ctk.CTkLabel(card, text="Mahzen", font=ctk.CTkFont(size=32, weight="bold")).pack(
            padx=40, pady=(30, 2)
        )
        ctk.CTkLabel(
            card,
            text="Dosyaların yalnızca bu bilgisayarda, şifreli olarak saklanır.",
            text_color=MUTED_COLOR,
            wraplength=CARD_TEXT_WIDTH,
        ).pack(padx=40, pady=(0, 10))

        if self.notice:
            ctk.CTkLabel(
                card, text=self.notice, text_color=WARN_COLOR, wraplength=CARD_TEXT_WIDTH
            ).pack(padx=40, pady=(0, 8))

        ctk.CTkLabel(card, text="Kasa klasörü", anchor="w", text_color=MUTED_COLOR).pack(
            padx=40, fill="x"
        )
        ctk.CTkLabel(
            card, text=str(self.vault_path), anchor="w", justify="left", wraplength=CARD_TEXT_WIDTH
        ).pack(padx=40, fill="x")
        ctk.CTkButton(
            card,
            text="Klasörü değiştir",
            width=140,
            height=26,
            fg_color="transparent",
            border_width=1,
            command=self.change_folder,
        ).pack(padx=40, pady=(6, 14), anchor="w")

        heading = "Yeni kasa oluştur" if self.creating else "Kasanın kilidini aç"
        ctk.CTkLabel(card, text=heading, font=ctk.CTkFont(size=16, weight="bold")).pack(
            padx=40, pady=(0, 8), anchor="w"
        )

        if self.creating:
            ctk.CTkLabel(
                card,
                text=(
                    "Dikkat: ana parolayı unutursan dosyalarını geri getirmenin yolu yoktur "
                    "(kurtarma anahtarı ya da hesap yok; her şey yalnızca bu bilgisayarda)."
                ),
                text_color=WARN_COLOR,
                wraplength=CARD_TEXT_WIDTH,
                justify="left",
            ).pack(padx=40, pady=(0, 8), anchor="w")

            self.fields = NewPasswordFields(
                card, self.app, "Ana parola", "Ana parola (tekrar)", on_submit=self.submit
            )
            self.fields.pack(padx=40, fill="x")
            self.pw_entry = self.fields.entry
            self.confirm_entry = self.fields.confirm
        else:
            ctk.CTkLabel(card, text="Ana parola", anchor="w").pack(padx=40, fill="x")
            self.pw_entry = ctk.CTkEntry(card, show="•", width=330)
            self.pw_entry.pack(padx=40, pady=(0, 8))
            self.pw_entry.bind("<Return>", lambda _e: self.submit())
            self.confirm_entry = None
            ctk.CTkCheckBox(
                card, text="Parolayı göster", variable=self.show_var, command=self.toggle_show
            ).pack(padx=40, pady=(0, 6), anchor="w")

        self.protect_var = BooleanVar(value=bool(self.app.settings.get("capture_protection", True)))
        ctk.CTkCheckBox(
            card,
            text="Ekran görüntüsü ve kaydını engelle",
            variable=self.protect_var,
            command=lambda: self.app.set_capture_protection_enabled(self.protect_var.get()),
        ).pack(padx=40, pady=(6, 6), anchor="w")

        if self.creating:
            ctk.CTkCheckBox(
                card, text="Parolayı unutursam verilerim kurtarılamaz, anlıyorum", variable=self.ack_var
            ).pack(padx=40, pady=(0, 6), anchor="w")

        self.error_label = ctk.CTkLabel(
            card, text="", text_color=ERROR_COLOR, wraplength=CARD_TEXT_WIDTH
        )
        self.error_label.pack(padx=40, pady=(4, 0))

        self.submit_button = ctk.CTkButton(
            card,
            text="Kasayı Oluştur" if self.creating else "Kilidi Aç",
            width=330,
            height=40,
            command=self.submit,
        )
        self.submit_button.pack(padx=40, pady=(8, 30))

        self.after(150, self._focus_password)
        if not self.creating:
            self._tick_cooldown()

    def _focus_password(self) -> None:
        try:
            self.pw_entry.focus_set()
        except Exception:  # noqa: BLE001
            pass

    def toggle_show(self) -> None:
        self.pw_entry.configure(show="" if self.show_var.get() else "•")

    def change_folder(self) -> None:
        parent_dir = self.vault_path.parent
        chosen = self.app.ask(
            filedialog.askdirectory,
            parent=self.app,
            title="Kasa klasörünü seç",
            initialdir=str(parent_dir if parent_dir.exists() else Path.home()),
        )
        if not chosen:
            return
        self.app.settings["vault_path"] = str(Path(chosen))
        self.app.save_settings()
        self.notice = None
        self.build()

    def fail(self, message: str) -> None:
        self.error_label.configure(text=message)

    # ------------------------------------------------------------ yanlış parola beklemesi
    def _tick_cooldown(self) -> None:
        if not self._alive or self.creating:
            return
        wait = self.app.throttle.remaining()
        if wait > 0:
            self.fail(f"Çok fazla yanlış deneme. {int(wait) + 1} saniye sonra tekrar dene.")
            self.submit_button.configure(state="disabled")
            self.after(500, self._tick_cooldown)
        else:
            if self.error_label.cget("text").startswith("Çok fazla"):
                self.fail("")
            if not self.app.is_busy:
                self.submit_button.configure(state="normal")

    # ------------------------------------------------------------ gönder
    def submit(self) -> None:
        if self.app.is_busy:
            return
        password = self.pw_entry.get()
        path = self.vault_path

        if self.creating:
            error = validate_new_password(password, self.confirm_entry.get())
            if error:
                return self.fail(error)
            if not self.ack_var.get():
                return self.fail("Devam etmek için onay kutusunu işaretlemelisin.")

            def job(_progress):
                return Vault.create(path, password)

            busy_text = "Kasa oluşturuluyor..."
        else:
            if self.app.throttle.remaining() > 0:
                return self._tick_cooldown()
            if not password:
                return self.fail("Ana parolayı yaz.")

            def job(_progress):
                return Vault.open(path, password)

            busy_text = "Kasa açılıyor..."

        self.fail("")
        self.app.run_task(job, self.on_result, busy_text)

    def on_result(self, ok: bool, value) -> None:
        if not self._alive:
            if ok:  # ekran bu arada değişti; açılan kasayı sızdırma
                value.close()
            return
        if not ok:
            self.pw_entry.delete(0, "end")
            if self.fields is not None:
                self.fields.clear()
            self.fail(describe_error(value))
            if isinstance(value, WrongPasswordError):
                self.app.throttle.record_failure()
                self.app.save_throttle()
                self._tick_cooldown()
            self._focus_password()
            return

        if self.app.throttle.failures:
            self.app.throttle.record_success()
            self.app.save_throttle()
        self.pw_entry.delete(0, "end")
        if self.fields is not None:
            self.fields.clear()
        self.app.vault = value
        self.app.vault_path = self.vault_path
        self.app.idle.touch()
        self.app.show_vault()

    def on_busy_changed(self, busy: bool) -> None:
        if busy:
            self.submit_button.configure(state="disabled")
        else:
            self._tick_cooldown()
            if self.creating or self.app.throttle.remaining() <= 0:
                self.submit_button.configure(state="normal")


# ======================================================================
# Kasa ekranı (dosya listesi)
# ======================================================================
class VaultScreen(ctk.CTkFrame):
    def __init__(self, app: App) -> None:
        super().__init__(app, fg_color="transparent")
        self.app = app
        self.entries: list[VaultEntry] = []
        self.visible: list[VaultEntry] = []
        self.check_vars: dict[int, BooleanVar] = {}
        self.row_widgets: list = []
        self.busy_controls: list = []
        self.delete_original_var = BooleanVar(value=False)
        self.select_all_var = BooleanVar(value=False)
        self._build()
        self.load()

    # ------------------------------------------------------------ arayüz kurulumu
    def _build(self) -> None:
        # --- üst çubuk
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=18, pady=(16, 4))
        ctk.CTkLabel(top, text="Kasan", font=ctk.CTkFont(size=24, weight="bold")).pack(side="left")
        self.summary_label = ctk.CTkLabel(top, text="", text_color=MUTED_COLOR)
        self.summary_label.pack(side="left", padx=14)

        lock_button = ctk.CTkButton(
            top, text="Kilitle", width=90, command=lambda: self.app.lock("Kasa kilitlendi.")
        )
        lock_button.pack(side="right")
        password_button = ctk.CTkButton(
            top,
            text="Parolayı Değiştir",
            width=140,
            fg_color="transparent",
            border_width=1,
            command=self.app.show_change_password,
        )
        password_button.pack(side="right", padx=8)
        self.lock_labels = {m: ("Asla" if m == 0 else f"{m} dk") for m in settings.AUTO_LOCK_CHOICES}
        self.timeout_menu = ctk.CTkOptionMenu(
            top, values=list(self.lock_labels.values()), width=90, command=self.on_timeout_changed
        )
        self.timeout_menu.set(self.lock_labels[self.app.settings["auto_lock_minutes"]])
        self.timeout_menu.pack(side="right")
        ctk.CTkLabel(top, text="Otomatik kilit:", text_color=MUTED_COLOR).pack(side="right", padx=(0, 6))
        self.busy_controls += [lock_button, password_button]

        # --- ana işlemler
        actions = ctk.CTkFrame(self, fg_color="transparent")
        actions.pack(fill="x", padx=18, pady=(8, 4))
        add_button = ctk.CTkButton(actions, text="+ Dosya Ekle", width=130, command=self.add_files)
        add_button.pack(side="left")
        ctk.CTkCheckBox(
            actions, text="Eklenince orijinali sil", variable=self.delete_original_var
        ).pack(side="left", padx=14)
        delete_button = ctk.CTkButton(
            actions,
            text="Seçilenleri Sil",
            width=130,
            fg_color=DANGER_COLOR,
            hover_color=DANGER_HOVER,
            command=self.remove_selected,
        )
        delete_button.pack(side="right")
        export_button = ctk.CTkButton(
            actions, text="Seçilenleri Çıkar", width=140, command=self.export_selected
        )
        export_button.pack(side="right", padx=8)
        self.busy_controls += [add_button, delete_button, export_button]

        # --- arama + ikincil işlemler
        tools = ctk.CTkFrame(self, fg_color="transparent")
        tools.pack(fill="x", padx=18, pady=(4, 8))
        self.search_entry = ctk.CTkEntry(tools, width=240, placeholder_text="Dosya ara...")
        self.search_entry.pack(side="left")
        self.search_entry.bind("<KeyRelease>", lambda _e: self.render(), add="+")

        open_button = ctk.CTkButton(tools, text="Aç", width=70, command=self.open_selected)
        open_button.pack(side="right")
        rename_button = ctk.CTkButton(
            tools,
            text="Yeniden Adlandır",
            width=130,
            fg_color="transparent",
            border_width=1,
            command=self.rename_selected,
        )
        rename_button.pack(side="right", padx=6)
        verify_button = ctk.CTkButton(
            tools,
            text="Kasayı Doğrula",
            width=120,
            fg_color="transparent",
            border_width=1,
            command=self.verify_all,
        )
        verify_button.pack(side="right")
        backup_button = ctk.CTkButton(
            tools,
            text="Yedek Al",
            width=90,
            fg_color="transparent",
            border_width=1,
            command=self.backup,
        )
        backup_button.pack(side="right", padx=6)
        self.busy_controls += [open_button, rename_button, verify_button, backup_button]

        # --- ayar kutuları
        options = ctk.CTkFrame(self, fg_color="transparent")
        options.pack(fill="x", padx=18, pady=(0, 6))
        self.protect_var = BooleanVar(value=bool(self.app.settings.get("capture_protection", True)))
        ctk.CTkCheckBox(
            options,
            text="Ekran görüntüsünü engelle",
            variable=self.protect_var,
            command=lambda: self.app.set_capture_protection_enabled(self.protect_var.get()),
        ).pack(side="left")
        self.minimize_var = BooleanVar(value=bool(self.app.settings.get("lock_on_minimize", False)))
        ctk.CTkCheckBox(
            options,
            text="Pencere küçültülünce kilitle",
            variable=self.minimize_var,
            command=lambda: self.app.set_lock_on_minimize(self.minimize_var.get()),
        ).pack(side="left", padx=18)
        ctk.CTkLabel(
            options, text="İpucu: dosyaya çift tıklayınca açılır.", text_color=MUTED_COLOR
        ).pack(side="right")

        # --- liste başlığı + liste
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=18)
        self._configure_columns(header)
        ctk.CTkCheckBox(
            header, text="", variable=self.select_all_var, width=28, command=self.toggle_select_all
        ).grid(row=0, column=0, padx=(8, 0))
        for column, (text, anchor) in enumerate(
            (("Ad", "w"), ("Boyut", "e"), ("Eklenme", "w")), start=1
        ):
            ctk.CTkLabel(
                header, text=text, anchor=anchor, font=ctk.CTkFont(weight="bold")
            ).grid(row=0, column=column, sticky="ew", padx=6)

        self.list_frame = ctk.CTkScrollableFrame(self)
        self.list_frame.pack(fill="both", expand=True, padx=18, pady=(2, 12))

    @staticmethod
    def _configure_columns(frame) -> None:
        frame.grid_columnconfigure(0, minsize=40)
        frame.grid_columnconfigure(1, weight=1)
        frame.grid_columnconfigure(2, minsize=100)
        frame.grid_columnconfigure(3, minsize=150)

    # ------------------------------------------------------------ liste
    def load(self) -> None:
        """Kasadan kayıtları yeniden oku ve listeyi çiz."""
        vault = self.app.vault
        if vault is None:
            return
        try:
            self.entries = vault.list_files()
        except Exception as exc:  # noqa: BLE001
            self.entries = []
            self.app.set_status(describe_error(exc))
        self.render()

    refresh = load  # eski ad

    def _query(self) -> str:
        return self.search_entry.get().strip().casefold()

    def render(self) -> None:
        """Arama filtresine göre listeyi çiz (seçimler yalnızca görünen satırlarda korunur)."""
        query = self._query()
        previously_checked = {i for i, var in self.check_vars.items() if var.get()}
        self.visible = [e for e in self.entries if query in e.name.casefold()]

        for widget in self.row_widgets:
            widget.destroy()
        self.row_widgets.clear()
        self.check_vars.clear()
        self.select_all_var.set(False)

        if not self.visible:
            text = (
                'Kasa boş. "Dosya Ekle" ile başlayabilirsin.'
                if not self.entries
                else "Aramayla eşleşen dosya yok."
            )
            empty = ctk.CTkLabel(self.list_frame, text=text, text_color=MUTED_COLOR)
            empty.pack(pady=40)
            self.row_widgets.append(empty)
        for entry in self.visible:
            self._add_row(entry, checked=entry.id in previously_checked)

        total = sum(e.size for e in self.entries)
        summary = f"{len(self.entries)} dosya · toplam {format_size(total)}"
        if query:
            summary += f" · {len(self.visible)} gösteriliyor"
        self.summary_label.configure(text=summary)

    def _add_row(self, entry: VaultEntry, checked: bool = False) -> None:
        row = ctk.CTkFrame(self.list_frame, fg_color="transparent")
        row.pack(fill="x", pady=1)
        self._configure_columns(row)
        var = BooleanVar(value=checked)
        self.check_vars[entry.id] = var
        ctk.CTkCheckBox(row, text="", variable=var, width=28).grid(row=0, column=0, padx=(8, 0), pady=4)
        name_label = ctk.CTkLabel(row, text=shorten(entry.name), anchor="w")
        name_label.grid(row=0, column=1, sticky="ew", padx=6)
        size_label = ctk.CTkLabel(row, text=format_size(entry.size), anchor="e")
        size_label.grid(row=0, column=2, sticky="ew", padx=6)
        date_label = ctk.CTkLabel(row, text=format_timestamp(entry.added_at), anchor="w")
        date_label.grid(row=0, column=3, sticky="ew", padx=6)
        for widget in (row, name_label, size_label, date_label):
            widget.bind("<Double-Button-1>", lambda _e, item=entry: self.open_entry(item), add="+")
        self.row_widgets.append(row)

    def selected(self) -> list[VaultEntry]:
        """Yalnızca ekranda görünen ve işaretli kayıtlar."""
        return [e for e in self.visible if self.check_vars[e.id].get()]

    def toggle_select_all(self) -> None:
        state = self.select_all_var.get()
        for var in self.check_vars.values():
            var.set(state)

    def on_timeout_changed(self, label: str) -> None:
        for minutes, text in self.lock_labels.items():
            if text == label:
                self.app.settings["auto_lock_minutes"] = minutes
                self.app.save_settings()
                self.app.idle.touch()
                return

    def on_busy_changed(self, busy: bool) -> None:
        state = "disabled" if busy else "normal"
        for control in self.busy_controls:
            control.configure(state=state)

    def _need_selection(self, what: str, exactly_one: bool = False) -> list[VaultEntry] | None:
        chosen = self.selected()
        if not chosen:
            self.app.ask(
                messagebox.showinfo, "Seçim yok", f"Önce listeden {what} dosya(ları) işaretle.", parent=self.app
            )
            return None
        if exactly_one and len(chosen) != 1:
            self.app.ask(
                messagebox.showinfo, "Tek dosya seç", f"{what.capitalize()} için tek bir dosya işaretle.", parent=self.app
            )
            return None
        return chosen

    # ------------------------------------------------------------ işlemler
    def add_files(self) -> None:
        if self.app.is_busy:
            return
        paths = self.app.ask(
            filedialog.askopenfilenames, parent=self.app, title="Kasaya eklenecek dosyaları seç"
        )
        if not paths:
            return
        delete_original = self.delete_original_var.get()
        if delete_original and not self.app.ask(
            messagebox.askyesno,
            "Orijinaller silinsin mi?",
            "Eklenen dosyaların orijinalleri normal şekilde silinecek.\n\n"
            "Bu güvenli imha DEĞİLDİR: SSD'lerde, yedeklerde ve geri dönüşüm kutusunda "
            "izleri kalabilir. Devam edilsin mi?",
            parent=self.app,
        ):
            return

        vault = self.app.vault

        def job(progress):
            added, failed = [], []
            for i, path in enumerate(paths, start=1):
                name = Path(path).name
                progress(f"Şifreleniyor ({i}/{len(paths)}): {name}")
                try:
                    vault.add_file(path, delete_original=delete_original)
                    added.append(name)
                except Exception as exc:  # noqa: BLE001
                    failed.append((name, describe_error(exc)))
            return added, failed

        def finished(ok: bool, value) -> None:
            if not ok:
                self.app.ask(messagebox.showerror, "Hata", describe_error(value), parent=self.app)
                return
            added, failed = value
            self.load()
            self.app.set_status(f"{len(added)} dosya şifrelenip kasaya eklendi.")
            if failed:
                self._report_failures("Bazı dosyalar eklenemedi", failed)

        self.app.run_task(job, finished, "Dosyalar şifreleniyor...")

    # --- aç (geçici kopya)
    def open_selected(self) -> None:
        if self.app.is_busy:
            return
        chosen = self._need_selection("açılacak", exactly_one=True)
        if chosen:
            self.open_entry(chosen[0])

    def open_entry(self, entry: VaultEntry) -> None:
        if self.app.is_busy or self.app.vault is None:
            return
        if not self.app.temp_warned:
            if not self.app.ask(
                messagebox.askokcancel, "Dosya geçici olarak açılacak", TEMP_OPEN_WARNING, parent=self.app
            ):
                return
            self.app.temp_warned = True

        vault = self.app.vault

        def job(_progress):
            return vault.open_temp(entry.id)

        def finished(ok: bool, value) -> None:
            if not ok:
                self.app.ask(messagebox.showerror, "Hata", describe_error(value), parent=self.app)
                return
            try:
                open_with_default_app(value)
            except Exception as exc:  # noqa: BLE001
                self.app.ask(
                    messagebox.showerror,
                    "Dosya açılamadı",
                    f"Bu dosya türünü açacak bir program bulunamadı ya da açılamadı:\n{exc}",
                    parent=self.app,
                )
                return
            self.app.set_status(f"{entry.name} açıldı. Kasayı kilitleyince geçici kopya silinecek.")

        self.app.run_task(job, finished, f"Çözülüyor: {entry.name}")

    # --- çıkar
    def export_selected(self) -> None:
        if self.app.is_busy:
            return
        chosen = self._need_selection("çıkarılacak")
        if not chosen:
            return
        folder = self.app.ask(
            filedialog.askdirectory, parent=self.app, title="Dosyalar nereye çıkarılsın?"
        )
        if not folder:
            return

        vault = self.app.vault

        def job(progress):
            done, failed = [], []
            for i, entry in enumerate(chosen, start=1):
                progress(f"Çözülüyor ({i}/{len(chosen)}): {entry.name}")
                try:
                    done.append(vault.export_file(entry.id, folder))
                except Exception as exc:  # noqa: BLE001
                    failed.append((entry.name, describe_error(exc)))
            return done, failed

        def finished(ok: bool, value) -> None:
            if not ok:
                self.app.ask(messagebox.showerror, "Hata", describe_error(value), parent=self.app)
                return
            done, failed = value
            self.app.set_status(f"{len(done)} dosya çıkarıldı.")
            if failed:
                self._report_failures("Bazı dosyalar çıkarılamadı", failed)
            if not done:
                return
            message = (
                f"{len(done)} dosya çıkarıldı:\n{folder}\n\n"
                "Çıkarılan dosyalar şifresizdir; işin bitince silmeyi unutma."
            )
            if hasattr(os, "startfile"):  # yalnızca Windows
                if self.app.ask(
                    messagebox.askyesno,
                    "Tamamlandı",
                    message + "\n\nKlasör açılsın mı?",
                    parent=self.app,
                ):
                    try:
                        os.startfile(folder)
                    except OSError:
                        pass
            else:
                self.app.ask(messagebox.showinfo, "Tamamlandı", message, parent=self.app)

        self.app.run_task(job, finished, "Dosyalar çözülüyor...")

    # --- sil
    def remove_selected(self) -> None:
        if self.app.is_busy:
            return
        chosen = self._need_selection("silinecek")
        if not chosen:
            return
        names = "\n".join(f"• {shorten(e.name, 50)}" for e in chosen[:8])
        if len(chosen) > 8:
            names += f"\n… ve {len(chosen) - 8} dosya daha"
        if not self.app.ask(
            messagebox.askyesno,
            "Kalıcı silinsin mi?",
            f"{len(chosen)} dosya kasadan kalıcı olarak silinecek. Bu işlem geri alınamaz.\n\n"
            f"{names}\n\nDevam edilsin mi?",
            parent=self.app,
        ):
            return

        vault = self.app.vault

        def job(progress):
            removed, failed = 0, []
            for i, entry in enumerate(chosen, start=1):
                progress(f"Siliniyor ({i}/{len(chosen)}): {entry.name}")
                try:
                    vault.remove_file(entry.id)
                    removed += 1
                except Exception as exc:  # noqa: BLE001
                    failed.append((entry.name, describe_error(exc)))
            return removed, failed

        def finished(ok: bool, value) -> None:
            if not ok:
                self.app.ask(messagebox.showerror, "Hata", describe_error(value), parent=self.app)
                return
            removed, failed = value
            self.load()
            self.app.set_status(f"{removed} dosya kasadan silindi.")
            if failed:
                self._report_failures("Bazı dosyalar silinemedi", failed)

        self.app.run_task(job, finished, "Dosyalar siliniyor...")

    # --- yeniden adlandır
    def rename_selected(self) -> None:
        if self.app.is_busy:
            return
        chosen = self._need_selection("yeniden adlandırılacak", exactly_one=True)
        if not chosen:
            return
        entry = chosen[0]
        new_name = self.app.ask(
            lambda: ctk.CTkInputDialog(
                text=f'"{shorten(entry.name, 40)}" için yeni ad:', title="Yeniden adlandır"
            ).get_input()
        )
        if new_name is None:
            return  # vazgeçildi
        try:
            self.app.vault.rename_file(entry.id, new_name)
        except Exception as exc:  # noqa: BLE001
            self.app.ask(messagebox.showerror, "Yeniden adlandırılamadı", describe_error(exc), parent=self.app)
            return
        self.load()
        self.app.set_status("Dosya yeniden adlandırıldı.")

    # --- doğrula
    def verify_all(self) -> None:
        if self.app.is_busy:
            return
        vault = self.app.vault

        def job(progress):
            return vault.verify_all(
                lambda i, n, name: progress(f"Doğrulanıyor ({i}/{n}): {name}")
            )

        def finished(ok: bool, value) -> None:
            if not ok:
                self.app.ask(messagebox.showerror, "Hata", describe_error(value), parent=self.app)
                return
            total, problems = value
            if problems:
                self._report_failures(
                    f"{total} dosyadan {len(problems)} tanesi sorunlu",
                    [(entry.name, why) for entry, why in problems],
                )
            else:
                self.app.ask(
                    messagebox.showinfo,
                    "Kasa sağlam",
                    f"{total} dosyanın hepsi çözülebiliyor ve bozulmamış.",
                    parent=self.app,
                )

        self.app.run_task(job, finished, "Kasa doğrulanıyor...")

    # --- yedek
    def backup(self) -> None:
        if self.app.is_busy:
            return
        path = self.app.ask(
            filedialog.asksaveasfilename,
            parent=self.app,
            title="Yedek nereye kaydedilsin?",
            defaultextension=".zip",
            initialfile=f"mahzen-yedek-{date.today():%Y-%m-%d}.zip",
            filetypes=[("Zip dosyası", "*.zip")],
        )
        if not path:
            return
        vault = self.app.vault

        def job(_progress):
            return vault.backup_to(path)

        def finished(ok: bool, value) -> None:
            if not ok:
                self.app.ask(messagebox.showerror, "Yedek alınamadı", describe_error(value), parent=self.app)
                return
            self.app.ask(
                messagebox.showinfo,
                "Yedek alındı",
                f"{value}\n\nYedek de şifrelidir; aynı ana parolayla açılır. Geri yüklemek için zip'i "
                "bir klasöre çıkarıp o klasörü Mahzen'de \"Klasörü değiştir\" ile seç.",
                parent=self.app,
            )

        self.app.run_task(job, finished, "Yedek alınıyor...")

    def _report_failures(self, title: str, failed: list[tuple[str, str]]) -> None:
        lines = "\n".join(f"• {name}: {why}" for name, why in failed[:10])
        if len(failed) > 10:
            lines += f"\n… ve {len(failed) - 10} dosya daha"
        self.app.ask(messagebox.showwarning, title, lines, parent=self.app)


# ======================================================================
# Parola değiştirme ekranı
# ======================================================================
class ChangePasswordScreen(ctk.CTkFrame):
    def __init__(self, app: App) -> None:
        super().__init__(app, fg_color="transparent")
        self.app = app
        self._alive = True

        card = ctk.CTkFrame(self, corner_radius=16)
        card.place(relx=0.5, rely=0.5, anchor="center")
        ctk.CTkLabel(card, text="Ana parolayı değiştir", font=ctk.CTkFont(size=22, weight="bold")).pack(
            padx=40, pady=(30, 4)
        )
        ctk.CTkLabel(
            card,
            text="Dosyaların yeniden şifrelenmez; yalnızca kasa anahtarı yeni parolayla korunur.",
            text_color=MUTED_COLOR,
            wraplength=CARD_TEXT_WIDTH,
        ).pack(padx=40, pady=(0, 14))

        ctk.CTkLabel(card, text="Mevcut parola", anchor="w").pack(padx=40, fill="x")
        self.current_entry = ctk.CTkEntry(card, show="•", width=330)
        self.current_entry.pack(padx=40, pady=(0, 10))

        self.fields = NewPasswordFields(
            card, app, "Yeni parola", "Yeni parola (tekrar)", on_submit=self.submit
        )
        self.fields.pack(padx=40, fill="x")

        self.error_label = ctk.CTkLabel(
            card, text="", text_color=ERROR_COLOR, wraplength=CARD_TEXT_WIDTH
        )
        self.error_label.pack(padx=40, pady=(6, 0))

        buttons = ctk.CTkFrame(card, fg_color="transparent")
        buttons.pack(padx=40, pady=(8, 30))
        self.save_button = ctk.CTkButton(buttons, text="Kaydet", width=160, height=40, command=self.submit)
        self.save_button.pack(side="left", padx=(0, 10))
        self.cancel_button = ctk.CTkButton(
            buttons,
            text="Vazgeç",
            width=160,
            height=40,
            fg_color="transparent",
            border_width=1,
            command=self.app.show_vault,
        )
        self.cancel_button.pack(side="left")
        self.after(150, self._focus_first)

    def destroy(self) -> None:
        self._alive = False
        super().destroy()

    def _focus_first(self) -> None:
        try:
            self.current_entry.focus_set()
        except Exception:  # noqa: BLE001
            pass

    def fail(self, message: str) -> None:
        self.error_label.configure(text=message)

    def submit(self) -> None:
        if self.app.is_busy:
            return
        wait = self.app.throttle.remaining()
        if wait > 0:
            return self.fail(f"Çok fazla yanlış deneme. {int(wait) + 1} saniye sonra tekrar dene.")
        current = self.current_entry.get()
        new = self.fields.password()
        if not current:
            return self.fail("Mevcut parolayı yaz.")
        error = validate_new_password(new, self.fields.confirmation())
        if error:
            return self.fail(error.replace("Parola", "Yeni parola", 1))
        if new == current:
            return self.fail("Yeni parola mevcut parolayla aynı olamaz.")

        vault = self.app.vault
        path = self.app.vault_path

        def job(_progress):
            Vault.open(path, current).close()  # mevcut parolayı yeniden doğrula
            vault.change_password(new)  # varsayılan (güncel) scrypt ayarına da geçer

        self.fail("")
        self.app.run_task(job, self.on_result, "Parola değiştiriliyor...")

    def on_result(self, ok: bool, value) -> None:
        if not self._alive:
            return
        if not ok:
            if isinstance(value, WrongPasswordError):
                self.app.throttle.record_failure()
                self.app.save_throttle()
            self.fail(describe_error(value))
            return
        if self.app.throttle.failures:
            self.app.throttle.record_success()
            self.app.save_throttle()
        self.current_entry.delete(0, "end")
        self.fields.clear()
        self.app.ask(messagebox.showinfo, "Tamam", "Ana parola değiştirildi.", parent=self.app)
        self.app.show_vault()

    def on_busy_changed(self, busy: bool) -> None:
        state = "disabled" if busy else "normal"
        self.save_button.configure(state=state)
        self.cancel_button.configure(state=state)


def run() -> None:
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")
    App().mainloop()

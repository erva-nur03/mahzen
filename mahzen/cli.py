"""Komut satırı arayüzü: çekirdeği arayüz (GUI) yazmadan denemek için.

Kullanım:
    python -m mahzen init
    python -m mahzen add belge.pdf foto.jpg
    python -m mahzen list
    python -m mahzen get 1 -o cikti
    python -m mahzen rm 1
    python -m mahzen passwd
"""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

from .errors import MahzenError
from .passwords import MIN_PASSWORD_LENGTH
from .utils import format_size as _human_size
from .vault import Vault

DEFAULT_VAULT_DIR = "mahzen_kasa"


def _ask_new_password() -> str:
    pw = getpass.getpass("Yeni ana parola: ")
    if len(pw) < MIN_PASSWORD_LENGTH:
        raise MahzenError(f"Parola en az {MIN_PASSWORD_LENGTH} karakter olmalı")
    if getpass.getpass("Parolayı tekrar yaz: ") != pw:
        raise MahzenError("Parolalar eşleşmiyor")
    return pw


def _cmd_gui(args: argparse.Namespace) -> None:
    try:
        from .gui.app import run
    except ImportError as exc:
        raise MahzenError(
            f"Arayüz açılamadı ({exc}). 'pip install -r requirements.txt' çalıştırdın mı?"
        ) from None
    run()


def _cmd_init(args: argparse.Namespace) -> None:
    Vault.create(args.vault, _ask_new_password()).close()
    print(f"Kasa oluşturuldu: {args.vault}")
    print("UYARI: Ana parolayı unutursan dosyalarını geri getirmenin yolu yoktur.")


def _cmd_add(args: argparse.Namespace) -> None:
    with Vault.open(args.vault, getpass.getpass("Ana parola: ")) as vault:
        for f in args.files:
            entry = vault.add_file(f, delete_original=args.delete_original)
            print(f"[{entry.id}] {entry.name} eklendi ({_human_size(entry.size)})")


def _cmd_list(args: argparse.Namespace) -> None:
    with Vault.open(args.vault, getpass.getpass("Ana parola: ")) as vault:
        entries = vault.list_files()
    if not entries:
        print("Kasa boş.")
        return
    for e in entries:
        print(f"{e.id:>4}  {_human_size(e.size):>10}  {e.added_at}  {e.name}")


def _cmd_get(args: argparse.Namespace) -> None:
    with Vault.open(args.vault, getpass.getpass("Ana parola: ")) as vault:
        out = vault.export_file(args.id, args.output)
    print(f"Çözüldü: {out}")


def _cmd_rm(args: argparse.Namespace) -> None:
    with Vault.open(args.vault, getpass.getpass("Ana parola: ")) as vault:
        if not args.yes and input(f"{args.id} numaralı kayıt kalıcı silinsin mi? [e/H] ").lower() != "e":
            print("İptal edildi.")
            return
        vault.remove_file(args.id)
    print("Silindi.")


def _cmd_rename(args: argparse.Namespace) -> None:
    with Vault.open(args.vault, getpass.getpass("Ana parola: ")) as vault:
        entry = vault.rename_file(args.id, args.name)
    print(f"[{entry.id}] yeni ad: {entry.name}")


def _cmd_verify(args: argparse.Namespace) -> None:
    with Vault.open(args.vault, getpass.getpass("Ana parola: ")) as vault:
        total, problems = vault.verify_all()
    for entry, why in problems:
        print(f"SORUNLU [{entry.id}] {entry.name}: {why}", file=sys.stderr)
    if problems:
        raise MahzenError(f"{total} dosyadan {len(problems)} tanesi sorunlu")
    print(f"{total} dosyanın hepsi sağlam.")


def _cmd_backup(args: argparse.Namespace) -> None:
    with Vault.open(args.vault, getpass.getpass("Ana parola: ")) as vault:
        out = vault.backup_to(args.output)
    print(f"Yedek alındı: {out}")


def _cmd_passwd(args: argparse.Namespace) -> None:
    with Vault.open(args.vault, getpass.getpass("Mevcut ana parola: ")) as vault:
        vault.change_password(_ask_new_password())
    print("Ana parola değiştirildi.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mahzen", description="Mahzen: yerel şifreli dosya kasası")
    parser.add_argument("--vault", default=DEFAULT_VAULT_DIR, help=f"kasa klasörü (varsayılan: {DEFAULT_VAULT_DIR})")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("gui", help="masaüstü arayüzünü aç").set_defaults(func=_cmd_gui)
    sub.add_parser("init", help="yeni kasa oluştur").set_defaults(func=_cmd_init)

    p_add = sub.add_parser("add", help="dosya ekle (şifrele)")
    p_add.add_argument("files", nargs="+", type=Path)
    p_add.add_argument("--delete-original", action="store_true", help="eklemeden sonra orijinali sil (güvenli imha DEĞİL)")
    p_add.set_defaults(func=_cmd_add)

    sub.add_parser("list", help="kasadaki dosyaları listele").set_defaults(func=_cmd_list)

    p_get = sub.add_parser("get", help="dosyayı çöz ve dışarı al")
    p_get.add_argument("id", type=int)
    p_get.add_argument("-o", "--output", default=".", type=Path, help="hedef klasör")
    p_get.set_defaults(func=_cmd_get)

    p_rm = sub.add_parser("rm", help="dosyayı kasadan sil")
    p_rm.add_argument("id", type=int)
    p_rm.add_argument("-y", "--yes", action="store_true", help="onay sorma")
    p_rm.set_defaults(func=_cmd_rm)

    p_rename = sub.add_parser("rename", help="dosyayı yeniden adlandır")
    p_rename.add_argument("id", type=int)
    p_rename.add_argument("name")
    p_rename.set_defaults(func=_cmd_rename)

    sub.add_parser("verify", help="tüm dosyaların bütünlüğünü doğrula").set_defaults(func=_cmd_verify)

    p_backup = sub.add_parser("backup", help="kasayı şifreli zip olarak yedekle")
    p_backup.add_argument("output", type=Path, help="yedek zip dosyası")
    p_backup.set_defaults(func=_cmd_backup)

    sub.add_parser("passwd", help="ana parolayı değiştir").set_defaults(func=_cmd_passwd)
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        argv = ["gui"]  # argümansız çalışınca (ör. `mahzen` ya da .exe) arayüzü aç
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except MahzenError as exc:
        print(f"Hata: {exc}", file=sys.stderr)
        return 1
    except FileNotFoundError as exc:
        print(f"Hata: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nİptal edildi.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())

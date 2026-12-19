"""Proje dosyalarındaki `KULLANICI_ADI` yer tutucusunu GitHub kullanıcı adınla değiştirir.

Kullanım (proje klasöründen):
    python tools/set_repo.py githubkullaniciadin

README, SECURITY.md, pyproject.toml, docs/ ve site/ içindeki bağlantılar güncellenir.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

PLACEHOLDER = "KULLANICI_ADI"
# Kaynak kod (.py) bilerek dışarıda: yer tutucu yalnızca belge/site/yapılandırma dosyalarında aranır.
TEXT_SUFFIXES = {".md", ".html", ".toml", ".yml", ".yaml", ".txt"}
SKIP_DIRS = {".git", ".venv", "__pycache__", "node_modules", "dist", "build", "tools", "tests"}
# GitHub kullanıcı adı: harf/rakam/tire, tireyle başlayıp bitemez, en çok 39 karakter.
_OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")


def replace_owner(root: Path, owner: str) -> list[Path]:
    """root altındaki metin dosyalarında yer tutucuyu değiştirir; değişen dosyaları döndürür."""
    if not _OWNER_RE.fullmatch(owner) or "--" in owner:
        raise ValueError(f"Geçersiz GitHub kullanıcı adı: {owner!r}")
    changed: list[Path] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts[:-1]):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if PLACEHOLDER in text:
            path.write_text(text.replace(PLACEHOLDER, owner), encoding="utf-8", newline="")
            changed.append(path)
    return changed


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print(__doc__)
        return 2
    root = Path(__file__).resolve().parent.parent
    try:
        changed = replace_owner(root, argv[0])
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    for path in changed:
        print("güncellendi:", path.relative_to(root))
    print(f"{len(changed)} dosya güncellendi.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

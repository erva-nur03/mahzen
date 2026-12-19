"""Bir klasördeki dosyaların SHA-256 özetlerini `sha256sum` biçiminde yazar.

Kullanım:
    python tools/checksums.py release                       # ekrana yazar
    python tools/checksums.py release --out SHA256SUMS.txt  # dosyaya yazar

Doğrulama (Windows PowerShell):
    Get-FileHash .\\Mahzen-v0.5.0-windows-x64-imzasiz.zip -Algorithm SHA256
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

SUMS_NAME = "SHA256SUMS.txt"


def sha256_of(path: Path, chunk: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while block := fh.read(chunk):
            digest.update(block)
    return digest.hexdigest()


def checksum_lines(directory: Path) -> list[str]:
    lines = []
    for path in sorted(p for p in directory.iterdir() if p.is_file() and p.name != SUMS_NAME):
        lines.append(f"{sha256_of(path)}  {path.name}")
    return lines


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--out", type=Path, help="özetleri bu dosyaya yaz")
    args = parser.parse_args(argv)

    if not args.directory.is_dir():
        print(f"Klasör bulunamadı: {args.directory}", file=sys.stderr)
        return 1
    lines = checksum_lines(args.directory)
    text = "\n".join(lines) + ("\n" if lines else "")
    if args.out:
        args.out.write_text(text, encoding="utf-8", newline="\n")
        print(f"{len(lines)} dosya için özet yazıldı: {args.out}")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""PyInstaller giriş noktası (Mahzen.exe bunu başlatır). Doğrudan da çalıştırılabilir."""

import sys


def main() -> int:
    try:
        from mahzen.gui.app import run
    except ImportError as exc:
        print(f"Arayüz açılamadı: {exc}", file=sys.stderr)
        return 1
    run()
    return 0


if __name__ == "__main__":
    sys.exit(main())

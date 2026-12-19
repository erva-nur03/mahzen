"""Proje düzeyi kontroller: sürüm, lisans, simgeler, yayın araçları, site."""

import hashlib
import importlib.util
import re
import struct
import tomllib
from pathlib import Path

import pytest

import mahzen
from mahzen import cli

ROOT = Path(__file__).resolve().parent.parent


def _load_tool(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_version_matches_pyproject():
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["version"] == mahzen.__version__


def test_license_is_mit():
    assert "MIT License" in (ROOT / "LICENSE").read_text(encoding="utf-8")


def test_icon_assets_valid():
    png = (ROOT / "mahzen" / "assets" / "mahzen.png").read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    ico = (ROOT / "mahzen" / "assets" / "mahzen.ico").read_bytes()
    reserved, kind, count = struct.unpack_from("<HHH", ico, 0)
    assert (reserved, kind, count) == (0, 1, 6)
    for i in range(count):
        size, offset = struct.unpack_from("<II", ico, 6 + i * 16 + 8)
        assert offset + size <= len(ico)


def test_set_repo_replaces_in_docs_only(tmp_path):
    tool = _load_tool("set_repo")
    (tmp_path / "a.md").write_text("x KULLANICI_ADI/mahzen", encoding="utf-8")
    (tmp_path / "b.py").write_text("KULLANICI_ADI", encoding="utf-8")
    changed = tool.replace_owner(tmp_path, "ali-veli")
    assert [p.name for p in changed] == ["a.md"]
    assert "ali-veli/mahzen" in (tmp_path / "a.md").read_text(encoding="utf-8")
    assert (tmp_path / "b.py").read_text(encoding="utf-8") == "KULLANICI_ADI"


@pytest.mark.parametrize("bad", ["", "-a", "a-", "a b", "a--b", "x" * 40, "a/b"])
def test_set_repo_rejects_invalid_owner(tmp_path, bad):
    tool = _load_tool("set_repo")
    with pytest.raises(ValueError):
        tool.replace_owner(tmp_path, bad)


def test_checksums(tmp_path):
    tool = _load_tool("checksums")
    (tmp_path / "f.bin").write_bytes(b"abc")
    (tmp_path / "SHA256SUMS.txt").write_text("eski", encoding="utf-8")
    lines = tool.checksum_lines(tmp_path)
    assert lines == [f"{hashlib.sha256(b'abc').hexdigest()}  f.bin"]


def test_cli_no_args_opens_gui(monkeypatch):
    called = []
    monkeypatch.setattr(cli, "_cmd_gui", lambda args: called.append(True))
    assert cli.main([]) == 0
    assert called == [True]


def test_site_local_references_exist_and_no_external():
    site = ROOT / "site"
    html = (site / "index.html").read_text(encoding="utf-8")
    html = re.sub(r"<!--.*?-->", "", html, flags=re.S)
    for ref in re.findall(r'(?:href|src)="([^"]+)"', html):
        if ref.startswith(("http://", "https://")):
            assert ref.startswith("https://github.com/"), ref  # yalnızca tıklanabilir bağlantı
            continue
        if ref.startswith(("#", "mailto:")):
            continue
        assert (site / ref.lstrip("/")).exists(), ref
    assert not re.search(r'<(?:script|link|img)[^>]+(?:src|href)="https?://', html)
    assert "default-src 'none'" in (site / "_headers").read_text(encoding="utf-8")

import re

from mahzen.utils import format_size, format_timestamp


def test_format_size():
    assert format_size(0) == "0 B"
    assert format_size(512) == "512 B"
    assert format_size(1024) == "1.0 KB"
    assert format_size(1536) == "1.5 KB"
    assert format_size(5 * 1024**2) == "5.0 MB"
    assert format_size(3 * 1024**3) == "3.0 GB"
    assert format_size(5000 * 1024**3) == "5000.0 GB"


def test_format_timestamp_valid():
    out = format_timestamp("2026-12-01T10:00:00+00:00")
    assert re.fullmatch(r"\d\d\.\d\d\.\d{4} \d\d:\d\d", out)


def test_format_timestamp_invalid_returns_input():
    assert format_timestamp("bozuk-tarih") == "bozuk-tarih"

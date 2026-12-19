import pytest

from mahzen.passwords import (
    LABELS,
    MIN_PASSWORD_LENGTH,
    estimate_strength,
    generate_password,
)

AMBIGUOUS = set("lIO01")


def test_min_length_is_12():
    assert MIN_PASSWORD_LENGTH == 12


def test_generated_password_properties():
    for _ in range(200):
        pw = generate_password()
        assert len(pw) == 20
        assert any(c.islower() for c in pw)
        assert any(c.isupper() for c in pw)
        assert any(c.isdigit() for c in pw)
        assert any(not c.isalnum() for c in pw)
        assert not (set(pw) & AMBIGUOUS)


def test_generated_passwords_are_unique():
    assert len({generate_password() for _ in range(500)}) == 500


def test_generate_custom_length_and_minimum():
    assert len(generate_password(32)) == 32
    with pytest.raises(ValueError):
        generate_password(8)


def test_generated_password_is_not_rated_weak_by_estimator():
    # Tahmin edici elle yazılanlar için temkinli; üretilen parolalar arayüzde ayrıca
    # "çok güçlü (rastgele)" diye işaretlenir. Yine de "iyi"nin altına düşmemeli.
    scores = [estimate_strength(generate_password()).score for _ in range(300)]
    assert min(scores) >= 2
    assert sum(s >= 3 for s in scores) >= 0.9 * len(scores)
    assert all(estimate_strength(generate_password(32)).score == 4 for _ in range(100))


@pytest.mark.parametrize("pw", ["password", "12345678", "QWERTY", "şifre", "mahzen"])
def test_common_passwords_are_very_weak(pw):
    assert estimate_strength(pw).score == 0


def test_repeats_and_sequences_are_penalised():
    assert estimate_strength("aaaaaaaaaaaa").score <= 1
    assert estimate_strength("abcdefghijkl").score <= 1
    assert estimate_strength("123456789012").score <= 1


def test_strength_grows_with_length_and_variety():
    weak = estimate_strength("kedi")
    medium = estimate_strength("Kedi-Seven-1")
    strong = estimate_strength("Mavi#Kedi-Sever-Sabah-2026!")
    assert weak.score < medium.score <= strong.score
    assert weak.bits < medium.bits < strong.bits


def test_empty_and_labels():
    s = estimate_strength("")
    assert (s.score, s.label, s.bits) == (0, "", 0.0)
    for pw in ("a", "Merhaba1", "Merhaba-Dunya-1234"):
        s = estimate_strength(pw)
        assert 0 <= s.score <= 4
        assert s.label == LABELS[s.score]


def test_turkish_characters_counted():
    assert estimate_strength("şğüöçıİŞĞÜÖÇ").bits > estimate_strength("aaaaaaaaaaaa").bits

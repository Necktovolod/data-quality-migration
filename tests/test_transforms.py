"""Тесты чистых функций нормализации (src/transforms.py)."""
from __future__ import annotations

import datetime as dt

import pytest

from src import transforms as t


@pytest.mark.parametrize("raw,expected", [
    ("1990-05-01", dt.date(1990, 5, 1)),
    ("01.05.1990", dt.date(1990, 5, 1)),
    ("01/05/1990", dt.date(1990, 5, 1)),
    ("1990/12/09", dt.date(1990, 12, 9)),
    ("2020-01-01 10:00:00", dt.date(2020, 1, 1)),  # временная часть отбрасывается
])
def test_parse_date_known_formats(raw, expected):
    assert t.parse_date(raw) == expected


@pytest.mark.parametrize("raw", ["", None, "неизвестно", "01-13-1990", "32.01.2000"])
def test_parse_date_invalid(raw):
    assert t.parse_date(raw) is None


def test_clean_str_collapses_and_trims():
    assert t.clean_str("  a   b ") == "a b"
    assert t.clean_str("   ") is None
    assert t.clean_str(None) is None


@pytest.mark.parametrize("raw,valid", [
    ("user@example.com", True),
    ("  USER@Example.COM ", True),
    ("bad@", False),
    ("no-at-sign", False),
    ("has space@example.com", False),
    ("", False),
])
def test_email_validity(raw, valid):
    assert t.is_valid_email(raw) is valid


def test_normalize_email_lowercases_and_trims():
    assert t.normalize_email("  USER@Example.COM ") == "user@example.com"


@pytest.mark.parametrize("raw,expected", [
    ("+7 (999) 123-45-67", "+79991234567"),
    ("89991234567", "+79991234567"),
    ("9991234567", "+79991234567"),
    ("7-999-123-45-67", "+79991234567"),
])
def test_normalize_phone_ok(raw, expected):
    assert t.normalize_phone(raw) == expected


@pytest.mark.parametrize("raw", ["999", "12345", "", None, "abc"])
def test_normalize_phone_invalid(raw):
    assert t.normalize_phone(raw) is None


@pytest.mark.parametrize("raw,expected", [
    ("RUB", "RUB"), ("rub", "RUB"), ("$", "USD"), ("eur", "EUR"),
    ("", None), (None, None), ("XXX", None),
])
def test_normalize_currency(raw, expected):
    assert t.normalize_currency(raw) == expected


@pytest.mark.parametrize("raw,expected", [
    ("M", "male"), ("муж", "male"), ("F", "female"), ("woman", "female"),
    ("", "unknown"), (None, "unknown"), ("xz", "unknown"),
])
def test_normalize_gender(raw, expected):
    assert t.normalize_gender(raw) == expected


@pytest.mark.parametrize("raw,expected", [
    ("active", "active"), ("ACTIVE", "active"), ("заблокирован", "blocked"),
    ("closed", "closed"), ("мусор", None), ("", None),
])
def test_normalize_client_status(raw, expected):
    assert t.normalize_client_status(raw) == expected


def test_split_full_name_drops_numeric_tokens():
    assert t.split_full_name("Иванов Иван Иванович") == ("Иванов", "Иван", "Иванович")
    assert t.split_full_name("  Петров  Пётр  123 ") == ("Петров", "Пётр", None)
    assert t.split_full_name("12345") == (None, None, None)
    assert t.split_full_name("") == (None, None, None)


def test_age_on():
    born = dt.date(2000, 6, 1)
    assert t.age_on(born, dt.date(2020, 6, 1)) == 20
    assert t.age_on(born, dt.date(2020, 5, 31)) == 19  # день рождения ещё не наступил

"""Чистые функции нормализации/парсинга значений.

Общий слой для двух потребителей:
- quality_rules — используют парсеры, чтобы понять «валидно ли значение»;
- field_mapping/migrate — используют те же функции, чтобы привести значение к
  целевому виду.

Функции не бросают исключений на «грязном» входе, а возвращают None/дефолт —
решение о severity принимает вызывающая сторона.
"""
from __future__ import annotations

import re
from datetime import date, datetime

from src import config


def clean_str(value) -> str | None:
    """Trim + схлопывание пробелов; пустая строка -> None."""
    if value is None:
        return None
    s = re.sub(r"\s+", " ", str(value)).strip()
    return s or None


def parse_date(value) -> date | None:
    """Парсит дату из любого известного формата (config.KNOWN_DATE_FORMATS)."""
    s = clean_str(value)
    if not s:
        return None
    # отбросим возможную временную часть "YYYY-MM-DD HH:MM:SS"
    s = s.split(" ")[0]
    for fmt in config.KNOWN_DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def normalize_email(value) -> str | None:
    """lower + trim. Валидность проверяется отдельно (is_valid_email)."""
    s = clean_str(value)
    return s.lower() if s else None


def is_valid_email(value) -> bool:
    s = normalize_email(value)
    return bool(s) and re.match(config.EMAIL_REGEX, s) is not None


def normalize_phone(value) -> str | None:
    """Приводит номер к E.164 (+7XXXXXXXXXX). None, если привести нельзя."""
    s = clean_str(value)
    if not s:
        return None
    digits = re.sub(r"\D", "", s)
    if len(digits) == 11 and digits[0] == "8":
        digits = "7" + digits[1:]
    elif len(digits) == 10 and digits[0] == "9":
        digits = "7" + digits
    candidate = "+" + digits
    return candidate if re.match(config.PHONE_E164_REGEX, candidate) else None


def normalize_currency(value) -> str | None:
    """Приводит валюту к ISO 4217 из ALLOWED_CURRENCIES. None, если неизвестна."""
    s = clean_str(value)
    if not s:
        return None
    up = s.upper()
    if up in config.ALLOWED_CURRENCIES:
        return up
    mapped = config.CURRENCY_MAP.get(s.lower())
    return mapped if mapped in config.ALLOWED_CURRENCIES else None


def normalize_gender(value) -> str:
    """Всегда возвращает валидный gender; неизвестное -> 'unknown'."""
    s = clean_str(value)
    if not s:
        return "unknown"
    return config.GENDER_MAP.get(s.lower(), "unknown")


def normalize_client_status(value) -> str | None:
    """Нормализует статус клиента; None, если сопоставить нельзя."""
    s = clean_str(value)
    if not s:
        return None
    return config.CLIENT_STATUS_MAP.get(s.lower())


def normalize_enum(value, allowed: set[str]) -> str | None:
    """Общая нормализация «строкового enum» по регистру (product_type, direction...)."""
    s = clean_str(value)
    if not s:
        return None
    low = s.lower()
    return low if low in allowed else None


def split_full_name(value):
    """('Фамилия Имя Отчество' одной строкой) -> (last, first, middle).

    Токены из одних цифр/мусора отбрасываются. Отсутствующие части -> None.
    """
    s = clean_str(value)
    if not s:
        return (None, None, None)
    tokens = [t for t in s.split(" ") if re.search(r"[A-Za-zА-Яа-яЁё]", t)]
    last = tokens[0] if len(tokens) >= 1 else None
    first = tokens[1] if len(tokens) >= 2 else None
    middle = tokens[2] if len(tokens) >= 3 else None
    return (last, first, middle)


def age_on(birth: date, ref: date | None = None) -> int:
    """Полных лет на дату ref (по умолчанию — сегодня)."""
    ref = ref or date.today()
    return ref.year - birth.year - ((ref.month, ref.day) < (birth.month, birth.day))

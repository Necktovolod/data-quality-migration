"""Пути проекта и доменные константы (справочники, пороги качества).

Всё, что описывает «как должны выглядеть правильные данные», собрано здесь,
чтобы правила качества (quality_rules) и трансформации (field_mapping)
опирались на единый источник истины.
"""
from __future__ import annotations

from pathlib import Path

# --- Пути -------------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
SCHEMAS_DIR = Path(__file__).resolve().parent / "schemas"
DOCS_DIR = ROOT_DIR / "docs"

OLD_DB_PATH = DATA_DIR / "old.db"
NEW_DB_PATH = DATA_DIR / "new.db"

OLD_SCHEMA_SQL = SCHEMAS_DIR / "old_schema.sql"
NEW_SCHEMA_SQL = SCHEMAS_DIR / "new_schema.sql"

# --- Справочники (эталонные множества значений) -----------------------------
# ISO 4217 — валюты, которые поддерживает целевая система.
ALLOWED_CURRENCIES = {"RUB", "USD", "EUR", "GBP", "CNY"}

# Нормализованные статусы клиента в новой схеме.
CLIENT_STATUSES = {"active", "blocked", "closed"}
PRODUCT_STATUSES = {"active", "closed", "overdue"}
PRODUCT_TYPES = {"deposit", "card", "loan", "account"}
TX_DIRECTIONS = {"debit", "credit", "fee"}
GENDERS = {"male", "female", "unknown"}

# Отображение «грязных» значений из legacy в нормализованные.
GENDER_MAP = {
    "m": "male", "male": "male", "м": "male", "муж": "male", "man": "male",
    "f": "female", "female": "female", "ж": "female", "жен": "female", "woman": "female",
}
CLIENT_STATUS_MAP = {
    "active": "active", "активен": "active", "act": "active", "1": "active",
    "blocked": "blocked", "block": "blocked", "заблокирован": "blocked",
    "closed": "closed", "close": "closed", "закрыт": "closed", "0": "closed",
}
CURRENCY_MAP = {
    "rub": "RUB", "руб": "RUB", "р": "RUB", "₽": "RUB", "643": "RUB",
    "usd": "USD", "$": "USD", "840": "USD",
    "eur": "EUR", "€": "EUR", "978": "EUR",
    "gbp": "GBP", "cny": "CNY",
}

# --- Пороги качества --------------------------------------------------------
MIN_AGE = 18            # финпродукты доступны с 18
MAX_AGE = 120           # разумный верхний предел возраста
MAX_INTEREST_RATE = 100.0
MIN_INTEREST_RATE = 0.0

# Простой, но практичный e-mail regex (не RFC 5322, но ловит большинство ошибок).
EMAIL_REGEX = r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$"

# Телефон в формате E.164 после нормализации: +7XXXXXXXXXX (11 цифр для РФ).
PHONE_E164_REGEX = r"^\+7\d{10}$"

# Форматы дат, которые встречаются в legacy и которые парсер обязан понимать.
KNOWN_DATE_FORMATS = (
    "%Y-%m-%d",
    "%d.%m.%Y",
    "%d/%m/%Y",
    "%Y/%m/%d",
    "%m/%d/%Y",
    "%d-%m-%Y",
)

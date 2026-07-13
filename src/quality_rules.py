"""Движок правил качества данных над СТАРОЙ схемой.

Правила сгруппированы по измерениям качества (DAMA):
- completeness  — заполненность обязательных полей;
- validity      — соответствие формату/справочнику;
- range         — попадание в допустимый диапазон;
- consistency   — согласованность полей между собой;
- uniqueness    — уникальность;
- integrity     — ссылочная целостность.

Каждое правило возвращает список Violation. Функции check_* принимают list[dict]
(строки таблицы) — это делает их тривиально тестируемыми без БД.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import date

from src import config, transforms


@dataclass
class Violation:
    rule_id: str
    dimension: str
    severity: str          # 'error' (блокирует миграцию) | 'warning'
    table: str
    field: str | None
    row_id: int | None
    message: str
    value: object = None

    def as_dict(self) -> dict:
        return {
            "rule_id": self.rule_id,
            "dimension": self.dimension,
            "severity": self.severity,
            "table": self.table,
            "field": self.field,
            "row_id": self.row_id,
            "message": self.message,
            "value": None if self.value is None else str(self.value),
        }


# Каталог правил: единый источник истины для отчётов и документации.
RULE_CATALOG: dict[str, dict] = {
    "C001": {"dim": "completeness", "sev": "error", "desc": "ФИО клиента заполнено и разбирается на фамилию и имя"},
    "C002": {"dim": "completeness", "sev": "warning", "desc": "E-mail клиента заполнен"},
    "C003": {"dim": "validity", "sev": "error", "desc": "E-mail соответствует формату"},
    "C004": {"dim": "validity", "sev": "warning", "desc": "Телефон приводится к формату E.164 (+7XXXXXXXXXX)"},
    "C005": {"dim": "validity", "sev": "error", "desc": "Дата рождения разбирается хотя бы одним известным форматом"},
    "C006": {"dim": "range", "sev": "error", "desc": "Дата рождения не в будущем и возраст в диапазоне [0..120]"},
    "C007": {"dim": "range", "sev": "warning", "desc": "Возраст клиента не меньше 18 лет"},
    "C008": {"dim": "validity", "sev": "warning", "desc": "Пол приводится к справочнику (male/female/unknown)"},
    "C009": {"dim": "validity", "sev": "error", "desc": "Статус клиента приводится к справочнику"},
    "C010": {"dim": "validity", "sev": "error", "desc": "Валюта счёта входит в ISO 4217 (ALLOWED_CURRENCIES)"},
    "C011": {"dim": "range", "sev": "warning", "desc": "Баланс задан и неотрицателен"},
    "C020": {"dim": "uniqueness", "sev": "error", "desc": "E-mail уникален среди клиентов"},
    "C021": {"dim": "uniqueness", "sev": "warning", "desc": "Нет дублей клиентов по (ФИО + дата рождения)"},
    "P001": {"dim": "integrity", "sev": "error", "desc": "product.client_id ссылается на существующего клиента"},
    "P002": {"dim": "validity", "sev": "warning", "desc": "Тип продукта входит в справочник"},
    "P003": {"dim": "range", "sev": "error", "desc": "Ставка в диапазоне [0..100] либо не задана"},
    "P004": {"dim": "range", "sev": "error", "desc": "Тело продукта (amount) строго положительно"},
    "P005": {"dim": "validity", "sev": "error", "desc": "Валюта продукта входит в ISO 4217"},
    "P006": {"dim": "consistency", "sev": "error", "desc": "closed_at не раньше opened_at"},
    "O001": {"dim": "integrity", "sev": "error", "desc": "operation.product_id ссылается на существующий продукт"},
    "O002": {"dim": "range", "sev": "error", "desc": "Сумма операции строго положительна"},
    "O003": {"dim": "validity", "sev": "error", "desc": "Валюта операции входит в ISO 4217"},
    "O004": {"dim": "validity", "sev": "warning", "desc": "Дата операции разбирается известным форматом"},
}


def _v(rule_id: str, table: str, row_id, field_name, message, value=None) -> Violation:
    meta = RULE_CATALOG[rule_id]
    return Violation(
        rule_id=rule_id,
        dimension=meta["dim"],
        severity=meta["sev"],
        table=table,
        field=field_name,
        row_id=row_id,
        message=message,
        value=value,
    )


# --- Клиенты ----------------------------------------------------------------
def check_clients(rows: list[dict]) -> list[Violation]:
    out: list[Violation] = []
    seen_emails: dict[str, int] = {}
    seen_identity: dict[tuple, int] = {}

    for r in rows:
        rid = r.get("id")

        last, first, _ = transforms.split_full_name(r.get("full_name"))
        if not last or not first:
            out.append(_v("C001", "clients_old", rid, "full_name",
                          "ФИО пустое или не разбирается на фамилию+имя", r.get("full_name")))

        email_raw = r.get("email")
        if not transforms.clean_str(email_raw):
            out.append(_v("C002", "clients_old", rid, "email", "E-mail не заполнен", email_raw))
        elif not transforms.is_valid_email(email_raw):
            out.append(_v("C003", "clients_old", rid, "email", "E-mail не соответствует формату", email_raw))
        else:
            norm = transforms.normalize_email(email_raw)
            if norm in seen_emails:
                out.append(_v("C020", "clients_old", rid, "email",
                              f"Дубль e-mail (впервые в строке {seen_emails[norm]})", norm))
            else:
                seen_emails[norm] = rid

        if transforms.clean_str(r.get("phone")) and not transforms.normalize_phone(r.get("phone")):
            out.append(_v("C004", "clients_old", rid, "phone",
                          "Телефон не приводится к E.164", r.get("phone")))

        bdate = transforms.parse_date(r.get("birth_date"))
        if not bdate:
            out.append(_v("C005", "clients_old", rid, "birth_date",
                          "Дата рождения не разбирается", r.get("birth_date")))
        else:
            age = transforms.age_on(bdate)
            if bdate > date.today() or age > config.MAX_AGE or age < 0:
                out.append(_v("C006", "clients_old", rid, "birth_date",
                              f"Недопустимая дата рождения (возраст={age})", bdate.isoformat()))
            elif age < config.MIN_AGE:
                out.append(_v("C007", "clients_old", rid, "birth_date",
                              f"Клиент моложе {config.MIN_AGE} ({age})", bdate.isoformat()))

        if transforms.clean_str(r.get("gender")) and \
                transforms.normalize_gender(r.get("gender")) == "unknown":
            out.append(_v("C008", "clients_old", rid, "gender",
                          "Пол не сопоставлен со справочником", r.get("gender")))

        if transforms.normalize_client_status(r.get("status")) is None:
            out.append(_v("C009", "clients_old", rid, "status",
                          "Статус не сопоставлен со справочником", r.get("status")))

        cur = r.get("currency")
        if transforms.normalize_currency(cur) is None:
            out.append(_v("C010", "clients_old", rid, "currency",
                          "Валюта вне ISO 4217 / не заполнена", cur))

        bal = r.get("balance")
        if bal is None:
            out.append(_v("C011", "clients_old", rid, "balance", "Баланс не задан", bal))
        elif bal < 0:
            out.append(_v("C011", "clients_old", rid, "balance", "Баланс отрицательный", bal))

        # Дубли по личности (ФИО + дата рождения).
        identity = (transforms.clean_str(r.get("full_name")),
                    bdate.isoformat() if bdate else None)
        if identity[0] and identity[1]:
            if identity in seen_identity:
                out.append(_v("C021", "clients_old", rid, None,
                              f"Возможный дубль клиента из строки {seen_identity[identity]}", identity))
            else:
                seen_identity[identity] = rid

    return out


# --- Продукты ---------------------------------------------------------------
def check_products(rows: list[dict], client_ids: set[int]) -> list[Violation]:
    out: list[Violation] = []
    for r in rows:
        rid = r.get("id")

        if r.get("client_id") not in client_ids:
            out.append(_v("P001", "products_old", rid, "client_id",
                          "Продукт ссылается на несуществующего клиента (сирота)", r.get("client_id")))

        if transforms.normalize_enum(r.get("product_type"), config.PRODUCT_TYPES) is None:
            out.append(_v("P002", "products_old", rid, "product_type",
                          "Тип продукта вне справочника", r.get("product_type")))

        rate = r.get("interest_rate")
        if rate is not None and not (config.MIN_INTEREST_RATE <= rate <= config.MAX_INTEREST_RATE):
            out.append(_v("P003", "products_old", rid, "interest_rate",
                          "Ставка вне диапазона [0..100]", rate))

        amount = r.get("amount")
        if amount is None or amount <= 0:
            out.append(_v("P004", "products_old", rid, "amount",
                          "Тело продукта не положительно", amount))

        if transforms.normalize_currency(r.get("currency")) is None:
            out.append(_v("P005", "products_old", rid, "currency",
                          "Валюта продукта вне ISO 4217", r.get("currency")))

        opened = transforms.parse_date(r.get("opened_at"))
        closed = transforms.parse_date(r.get("closed_at"))
        if opened and closed and closed < opened:
            out.append(_v("P006", "products_old", rid, "closed_at",
                          "Дата закрытия раньше даты открытия", r.get("closed_at")))

    return out


# --- Операции ---------------------------------------------------------------
def check_operations(rows: list[dict], product_ids: set[int]) -> list[Violation]:
    out: list[Violation] = []
    for r in rows:
        rid = r.get("id")

        if r.get("product_id") not in product_ids:
            out.append(_v("O001", "operations_old", rid, "product_id",
                          "Операция ссылается на несуществующий продукт", r.get("product_id")))

        amount = r.get("amount")
        if amount is None or amount <= 0:
            out.append(_v("O002", "operations_old", rid, "amount",
                          "Сумма операции не положительна", amount))

        if transforms.normalize_currency(r.get("currency")) is None:
            out.append(_v("O003", "operations_old", rid, "currency",
                          "Валюта операции вне ISO 4217", r.get("currency")))

        if not transforms.parse_date(r.get("op_date")):
            out.append(_v("O004", "operations_old", rid, "op_date",
                          "Дата операции не разбирается", r.get("op_date")))

    return out


def run_all(conn: sqlite3.Connection) -> list[Violation]:
    """Прогоняет все правила над старой БД, соблюдая зависимости по ключам."""
    clients = [dict(r) for r in conn.execute("SELECT * FROM clients_old")]
    products = [dict(r) for r in conn.execute("SELECT * FROM products_old")]
    operations = [dict(r) for r in conn.execute("SELECT * FROM operations_old")]

    client_ids = {c["id"] for c in clients}
    product_ids = {p["id"] for p in products}

    violations: list[Violation] = []
    violations += check_clients(clients)
    violations += check_products(products, client_ids)
    violations += check_operations(operations, product_ids)
    return violations

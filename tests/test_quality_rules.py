"""Тесты движка правил качества (src/quality_rules.py)."""
from __future__ import annotations

import datetime as dt

from src import quality_rules as qr


def _ids(violations):
    return {v.rule_id for v in violations}


def _client(**over):
    base = {
        "id": 1, "full_name": "Иванов Иван Иванович", "email": "ok@example.com",
        "phone": "+79991234567", "birth_date": "1990-05-01", "gender": "male",
        "country": "РФ", "city": "Москва", "address": "ул. 1",
        "status": "active", "balance": 100.0, "currency": "RUB",
        "created_at": "2020-01-01 00:00:00",
    }
    base.update(over)
    return base


def test_clean_client_has_no_violations():
    assert qr.check_clients([_client()]) == []


def test_missing_name_and_bad_email():
    rows = [_client(id=1, full_name="12345"), _client(id=2, email="bad@")]
    ids = _ids(qr.check_clients(rows))
    assert "C001" in ids   # ФИО не разбирается
    assert "C003" in ids   # e-mail невалиден


def test_duplicate_email_detected():
    rows = [_client(id=1, email="dup@example.com"),
            _client(id=2, email="DUP@example.com ")]
    ids = _ids(qr.check_clients(rows))
    assert "C020" in ids


def test_birth_date_rules():
    future = (dt.date.today() + dt.timedelta(days=365)).isoformat()
    minor = (dt.date.today() - dt.timedelta(days=365 * 10)).isoformat()
    rows = [
        _client(id=1, birth_date="неизвестно"),   # C005
        _client(id=2, birth_date=future),          # C006
        _client(id=3, birth_date=minor),           # C007
    ]
    ids = _ids(qr.check_clients(rows))
    assert {"C005", "C006", "C007"} <= ids


def test_status_currency_balance_rules():
    rows = [
        _client(id=1, status="мусор"),     # C009
        _client(id=2, currency="XXX"),     # C010
        _client(id=3, balance=None),       # C011 (null)
        _client(id=4, balance=-5.0),       # C011 (отрицательный)
    ]
    ids = _ids(qr.check_clients(rows))
    assert {"C009", "C010", "C011"} <= ids


def test_product_rules():
    products = [
        {"id": 1, "client_id": 999, "product_name": "p", "product_type": "deposit",
         "amount": 100.0, "currency": "RUB", "interest_rate": 5.0,
         "opened_at": "2021-01-01", "closed_at": None, "status": "active"},   # P001 сирота
        {"id": 2, "client_id": 1, "product_name": "p", "product_type": "loan",
         "amount": -5.0, "currency": "RUB", "interest_rate": 150.0,
         "opened_at": "2021-01-01", "closed_at": "2020-01-01", "status": "active"},  # P003,P004,P006
        {"id": 3, "client_id": 1, "product_name": "p", "product_type": "card",
         "amount": 10.0, "currency": "XXX", "interest_rate": 1.0,
         "opened_at": "2021-01-01", "closed_at": None, "status": "active"},   # P005
    ]
    ids = _ids(qr.check_products(products, client_ids={1}))
    assert {"P001", "P003", "P004", "P005", "P006"} <= ids


def test_operation_rules():
    ops = [
        {"id": 1, "product_id": 999, "client_id": 1, "op_type": "debit",
         "amount": 10.0, "currency": "RUB", "op_date": "2022-01-01"},   # O001
        {"id": 2, "product_id": 1, "client_id": 1, "op_type": "fee",
         "amount": -5.0, "currency": "XXX", "op_date": "плохо"},         # O002,O003,O004
    ]
    ids = _ids(qr.check_operations(ops, product_ids={1}))
    assert {"O001", "O002", "O003", "O004"} <= ids


def test_severity_from_catalog():
    v = qr.check_clients([_client(full_name="123")])[0]
    assert v.severity == qr.RULE_CATALOG[v.rule_id]["sev"]
    assert v.dimension == qr.RULE_CATALOG[v.rule_id]["dim"]

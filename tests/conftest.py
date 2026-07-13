"""Общие фикстуры для тестов."""
from __future__ import annotations

import sqlite3

import pytest

from src import config, db

# Колонки старых таблиц в порядке DDL — чтобы тесты вставляли данные явно.
CLIENT_COLS = (
    "id, full_name, email, phone, birth_date, gender, country, city, "
    "address, status, balance, currency, created_at"
)
PRODUCT_COLS = (
    "id, client_id, product_name, product_type, amount, currency, "
    "interest_rate, opened_at, closed_at, status"
)
OP_COLS = "id, product_id, client_id, op_type, amount, currency, op_date, description"


@pytest.fixture
def old_conn():
    """In-memory старая БД со схемой, но без данных."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    db.apply_schema(conn, config.OLD_SCHEMA_SQL)
    yield conn
    conn.close()


def insert_clients(conn: sqlite3.Connection, rows: list[tuple]) -> None:
    ph = ",".join("?" for _ in range(13))
    conn.executemany(f"INSERT INTO clients_old ({CLIENT_COLS}) VALUES ({ph})", rows)
    conn.commit()


def insert_products(conn: sqlite3.Connection, rows: list[tuple]) -> None:
    ph = ",".join("?" for _ in range(10))
    conn.executemany(f"INSERT INTO products_old ({PRODUCT_COLS}) VALUES ({ph})", rows)
    conn.commit()


def insert_operations(conn: sqlite3.Connection, rows: list[tuple]) -> None:
    ph = ",".join("?" for _ in range(8))
    conn.executemany(f"INSERT INTO operations_old ({OP_COLS}) VALUES ({ph})", rows)
    conn.commit()

"""Тонкий слой работы с SQLite: подключение и применение SQL-схем."""
from __future__ import annotations

import sqlite3
from pathlib import Path


def connect(db_path: Path | str) -> sqlite3.Connection:
    """Открывает соединение с включёнными внешними ключами и row_factory=Row."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def apply_schema(conn: sqlite3.Connection, schema_sql_path: Path | str) -> None:
    """Выполняет .sql-файл со схемой (DROP + CREATE) в одной транзакции."""
    sql = Path(schema_sql_path).read_text(encoding="utf-8")
    with conn:
        conn.executescript(sql)


def table_count(conn: sqlite3.Connection, table: str) -> int:
    """Число строк в таблице (для отчётов миграции)."""
    row = conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()
    return int(row["n"])


def rows_as_dicts(conn: sqlite3.Connection, query: str, params: tuple = ()) -> list[dict]:
    """Возвращает результат запроса как список обычных dict (удобно для правил)."""
    cur = conn.execute(query, params)
    return [dict(r) for r in cur.fetchall()]

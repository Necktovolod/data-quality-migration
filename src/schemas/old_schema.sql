-- ============================================================================
-- LEGACY (СТАРАЯ) СХЕМА
-- Денормализованная, слабо типизированная: всё в TEXT/REAL, без ограничений,
-- без внешних ключей. Отражает реальный «унаследованный» источник, в котором
-- копятся проблемы качества данных.
-- ============================================================================
PRAGMA foreign_keys = OFF;

DROP TABLE IF EXISTS operations_old;
DROP TABLE IF EXISTS products_old;
DROP TABLE IF EXISTS clients_old;

-- Клиенты: ФИО одной строкой, даты/телефоны/статусы как есть.
CREATE TABLE clients_old (
    id          INTEGER PRIMARY KEY,
    full_name   TEXT,   -- "Фамилия Имя Отчество" одной строкой, бывает с мусором
    email       TEXT,   -- регистр/пробелы/битые адреса
    phone       TEXT,   -- разные форматы: +7(999)..., 8999..., 999...
    birth_date  TEXT,   -- разные форматы дат, бывает пусто/будущее
    gender      TEXT,   -- M/F/male/муж/...
    country     TEXT,
    city        TEXT,
    address     TEXT,
    status      TEXT,   -- active/ACTIVE/заблокирован/...
    balance     REAL,   -- бывает NULL/отрицательный
    currency    TEXT,   -- rub/RUB/$/пусто
    created_at  TEXT
);

-- Продукты клиента (вклады/карты/кредиты). client_id без FK — бывают «сироты».
CREATE TABLE products_old (
    id            INTEGER PRIMARY KEY,
    client_id     INTEGER,
    product_name  TEXT,
    product_type  TEXT,   -- deposit/card/loan (разный регистр)
    amount        REAL,   -- тело продукта; бывает отрицательным
    currency      TEXT,
    interest_rate REAL,   -- бывает NULL / вне диапазона 0..100
    opened_at     TEXT,
    closed_at     TEXT,   -- бывает раньше opened_at
    status        TEXT
);

-- Финансовые операции по продуктам.
CREATE TABLE operations_old (
    id          INTEGER PRIMARY KEY,
    product_id  INTEGER,
    client_id   INTEGER,
    op_type     TEXT,   -- debit/credit/fee (разный регистр)
    amount      REAL,   -- бывает <= 0
    currency    TEXT,
    op_date     TEXT,
    description TEXT
);

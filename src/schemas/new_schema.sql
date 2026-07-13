-- ============================================================================
-- НОВАЯ (ЦЕЛЕВАЯ) СХЕМА
-- Нормализованная, типизированная, с ограничениями (NOT NULL, CHECK, UNIQUE)
-- и внешними ключами. ФИО разбито на части, адрес и счёт вынесены в отдельные
-- таблицы, справочные значения ограничены CHECK-ами.
-- ============================================================================
PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS transactions;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS accounts;
DROP TABLE IF EXISTS addresses;
DROP TABLE IF EXISTS clients;

CREATE TABLE clients (
    id          INTEGER PRIMARY KEY,
    first_name  TEXT NOT NULL,
    last_name   TEXT NOT NULL,
    middle_name TEXT,
    email       TEXT UNIQUE,                 -- нормализован (lower/trim), уникален
    phone       TEXT,                        -- E.164: +7XXXXXXXXXX
    birth_date  TEXT,                        -- ISO 8601: YYYY-MM-DD
    gender      TEXT CHECK (gender IN ('male','female','unknown')),
    status      TEXT NOT NULL CHECK (status IN ('active','blocked','closed')),
    created_at  TEXT NOT NULL
);

-- Адрес вынесен из клиента (нормализация 1:1, задел под несколько адресов).
CREATE TABLE addresses (
    id         INTEGER PRIMARY KEY,
    client_id  INTEGER NOT NULL REFERENCES clients(id),
    country    TEXT,
    city       TEXT,
    address    TEXT
);

-- Денежный остаток клиента вынесен в счёт (legacy balance -> accounts).
CREATE TABLE accounts (
    id         INTEGER PRIMARY KEY,
    client_id  INTEGER NOT NULL REFERENCES clients(id),
    currency   TEXT NOT NULL CHECK (length(currency) = 3),
    balance    REAL NOT NULL DEFAULT 0,
    opened_at  TEXT,
    status     TEXT NOT NULL CHECK (status IN ('active','blocked','closed'))
);

CREATE TABLE products (
    id             INTEGER PRIMARY KEY,
    client_id      INTEGER NOT NULL REFERENCES clients(id),
    product_type   TEXT NOT NULL CHECK (product_type IN ('deposit','card','loan','account')),
    name           TEXT,
    principal      REAL CHECK (principal >= 0),
    currency       TEXT NOT NULL CHECK (length(currency) = 3),
    interest_rate  REAL CHECK (interest_rate >= 0 AND interest_rate <= 100),
    opened_at      TEXT,
    closed_at      TEXT,                     -- если задан, то >= opened_at (проверяется миграцией)
    status         TEXT NOT NULL CHECK (status IN ('active','closed','overdue'))
);

CREATE TABLE transactions (
    id           INTEGER PRIMARY KEY,
    product_id   INTEGER REFERENCES products(id),
    client_id    INTEGER NOT NULL REFERENCES clients(id),
    direction    TEXT NOT NULL CHECK (direction IN ('debit','credit','fee')),
    amount       REAL NOT NULL CHECK (amount > 0),
    currency     TEXT NOT NULL CHECK (length(currency) = 3),
    occurred_at  TEXT NOT NULL,
    description  TEXT
);

CREATE INDEX idx_addresses_client ON addresses(client_id);
CREATE INDEX idx_accounts_client  ON accounts(client_id);
CREATE INDEX idx_products_client  ON products(client_id);
CREATE INDEX idx_tx_client        ON transactions(client_id);
CREATE INDEX idx_tx_product       ON transactions(product_id);

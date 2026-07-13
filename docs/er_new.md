# ER-диаграмма — НОВАЯ (целевая) схема

Нормализованная и типизированная. ФИО разбито на части, адрес и денежный
остаток вынесены в отдельные таблицы, справочные значения ограничены `CHECK`,
связи — настоящими внешними ключами.

```mermaid
erDiagram
    CLIENTS {
        INTEGER id PK
        TEXT    first_name   "NOT NULL"
        TEXT    last_name    "NOT NULL"
        TEXT    middle_name
        TEXT    email        "UNIQUE, lower/trim"
        TEXT    phone        "E.164 +7XXXXXXXXXX"
        TEXT    birth_date   "ISO 8601"
        TEXT    gender       "CHECK male/female/unknown"
        TEXT    status       "CHECK active/blocked/closed"
        TEXT    created_at   "NOT NULL"
    }
    ADDRESSES {
        INTEGER id PK
        INTEGER client_id FK
        TEXT    country
        TEXT    city
        TEXT    address
    }
    ACCOUNTS {
        INTEGER id PK
        INTEGER client_id FK
        TEXT    currency     "CHECK len=3"
        REAL    balance      "DEFAULT 0"
        TEXT    opened_at
        TEXT    status       "CHECK active/blocked/closed"
    }
    PRODUCTS {
        INTEGER id PK
        INTEGER client_id FK
        TEXT    product_type "CHECK deposit/card/loan/account"
        TEXT    name
        REAL    principal    "CHECK >= 0"
        TEXT    currency     "CHECK len=3"
        REAL    interest_rate "CHECK 0..100"
        TEXT    opened_at
        TEXT    closed_at
        TEXT    status       "CHECK active/closed/overdue"
    }
    TRANSACTIONS {
        INTEGER id PK
        INTEGER product_id FK "nullable"
        INTEGER client_id FK
        TEXT    direction    "CHECK debit/credit/fee"
        REAL    amount       "CHECK > 0"
        TEXT    currency     "CHECK len=3"
        TEXT    occurred_at  "NOT NULL"
        TEXT    description
    }

    CLIENTS ||--o{ ADDRESSES : has
    CLIENTS ||--o{ ACCOUNTS : has
    CLIENTS ||--o{ PRODUCTS : owns
    CLIENTS ||--o{ TRANSACTIONS : makes
    PRODUCTS ||--o{ TRANSACTIONS : "product_id (nullable)"
```

## Что улучшено относительно старой схемы

| Область | Решение |
|---------|---------|
| Типизация | `CHECK`, `NOT NULL`, единый формат дат ISO 8601 |
| Идентичность | `first_name` / `last_name` / `middle_name` — раздельно |
| Справочники | `gender`, `status`, `product_type`, `direction`, валюта — под `CHECK` |
| Целостность | Внешние ключи + `PRAGMA foreign_keys = ON` |
| Нормализация | `addresses` и `accounts` вынесены из клиента (1:N) |
| Уникальность | `email UNIQUE` |

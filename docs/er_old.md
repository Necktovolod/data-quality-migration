# ER-диаграмма — СТАРАЯ (legacy) схема

Денормализованная, слабо типизированная. Всё в `TEXT`/`REAL`, без ограничений
и без внешних ключей. Связи существуют только логически (по `client_id` /
`product_id`), поэтому возможны «сироты».

```mermaid
erDiagram
    CLIENTS_OLD {
        INTEGER id PK
        TEXT    full_name    "ФИО одной строкой"
        TEXT    email        "регистр/пробелы/битые"
        TEXT    phone        "разные форматы"
        TEXT    birth_date   "разные форматы дат"
        TEXT    gender       "M/F/муж/..."
        TEXT    country
        TEXT    city
        TEXT    address
        TEXT    status       "active/ACTIVE/..."
        REAL    balance      "может быть NULL/<0"
        TEXT    currency     "rub/RUB/$/пусто"
        TEXT    created_at
    }
    PRODUCTS_OLD {
        INTEGER id PK
        INTEGER client_id    "без FK -> бывают сироты"
        TEXT    product_name
        TEXT    product_type "deposit/card/loan"
        REAL    amount       "бывает <= 0"
        TEXT    currency
        REAL    interest_rate "бывает вне 0..100"
        TEXT    opened_at
        TEXT    closed_at    "бывает < opened_at"
        TEXT    status
    }
    OPERATIONS_OLD {
        INTEGER id PK
        INTEGER product_id
        INTEGER client_id
        TEXT    op_type      "debit/credit/fee"
        REAL    amount
        TEXT    currency
        TEXT    op_date
        TEXT    description
    }

    CLIENTS_OLD ||..o{ PRODUCTS_OLD : "client_id (логически, без FK)"
    PRODUCTS_OLD ||..o{ OPERATIONS_OLD : "product_id (логически, без FK)"
    CLIENTS_OLD ||..o{ OPERATIONS_OLD : "client_id (логически, без FK)"
```

## Проблемы схемы (источник дефектов качества)

| Область | Проблема |
|---------|----------|
| Типизация | Даты, суммы и флаги хранятся как текст; нет `CHECK`/`NOT NULL` |
| Идентичность | ФИО одной строкой — нельзя обращаться к фамилии/имени отдельно |
| Справочники | `gender`, `status`, `currency` в произвольном регистре и написании |
| Целостность | Нет внешних ключей — продукты/операции ссылаются на несуществующих |
| Нормализация | Адрес и денежный остаток «вшиты» в карточку клиента |

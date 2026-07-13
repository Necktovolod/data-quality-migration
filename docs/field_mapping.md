# Мэппинг полей: СТАРАЯ → НОВАЯ схема

Правила трансформации реализованы в [`src/field_mapping.py`](../src/field_mapping.py)
и опираются на чистые функции из [`src/transforms.py`](../src/transforms.py).

Легенда преобразований:
- **split** — разбор строки на части;
- **normalize** — приведение к справочнику/формату;
- **route** — перенос в другую таблицу;
- **drop→NULL** — обнуление невалидного значения (неблокирующее);
- **block** — строка не мигрирует, уходит в карантин.

## Клиент: `clients_old` → `clients` + `addresses` + `accounts`

| Старое поле | Новое поле | Таблица | Преобразование |
|-------------|-----------|---------|----------------|
| `full_name` | `last_name`, `first_name`, `middle_name` | clients | split; нет фамилии+имени → **block** |
| `email` | `email` | clients | normalize (lower/trim); невалид или дубль → drop→NULL |
| `phone` | `phone` | clients | normalize → E.164; не приводится → drop→NULL |
| `birth_date` | `birth_date` | clients | parse → ISO 8601; непарсимо/в будущем → drop→NULL |
| `gender` | `gender` | clients | normalize → male/female/**unknown** |
| `status` | `status` | clients | normalize; не сопоставлен → **block** |
| `created_at` | `created_at` | clients | trim; пусто → текущее время |
| `country`, `city`, `address` | `country`, `city`, `address` | addresses | route (trim) |
| `balance` + `currency` | `balance`, `currency` | accounts | route; валюта normalize; `balance<0` → 0; нет валюты/баланса → счёт не создаётся |

## Продукт: `products_old` → `products`

| Старое поле | Новое поле | Преобразование |
|-------------|-----------|----------------|
| `client_id` | `client_id` | FK; клиента нет среди мигрированных → **block** |
| `product_type` | `product_type` | normalize (deposit/card/loan/account); иначе → **block** |
| `product_name` | `name` | trim |
| `amount` | `principal` | `amount<0` → **block** (иначе значение/NULL) |
| `currency` | `currency` | normalize; иначе → **block** |
| `interest_rate` | `interest_rate` | вне [0..100] → **block** (NULL допустим) |
| `opened_at` | `opened_at` | parse → ISO 8601 |
| `closed_at` | `closed_at` | parse → ISO 8601; `closed<opened` → drop→NULL |
| `status` | `status` | normalize (active/closed/overdue); иначе → **block** |

## Операция: `operations_old` → `transactions`

| Старое поле | Новое поле | Преобразование |
|-------------|-----------|----------------|
| `client_id` | `client_id` | FK; клиента нет среди мигрированных → **block** |
| `product_id` | `product_id` | если продукт не мигрировал → drop→NULL (связь теряется, операция сохраняется) |
| `op_type` | `direction` | normalize (debit/credit/fee); иначе → **block** |
| `amount` | `amount` | `amount<=0`/NULL → **block** |
| `currency` | `currency` | normalize; иначе → **block** |
| `op_date` | `occurred_at` | parse → ISO 8601; иначе исходная строка/текущее время |
| `description` | `description` | trim |

## Принцип «блокировать только нарушения новой схемы»

Строка уходит в **карантин** тогда и только тогда, когда её нельзя вставить в
новую схему без нарушения `NOT NULL` / `CHECK` / `FK` / `UNIQUE`. Всё, что можно
безопасно починить (нормализация, обнуление одного поля), чинится с записью
warning. Так миграция максимизирует объём перенесённых данных, не жертвуя
целостностью. Правила качества (см. [data_quality_rules.md](data_quality_rules.md))
шире: они дополнительно отмечают предупреждения и бизнес-предпочтения.

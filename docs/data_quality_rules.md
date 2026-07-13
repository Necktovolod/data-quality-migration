# Правила качества данных

Каталог правил реализован в [`src/quality_rules.py`](../src/quality_rules.py)
(`RULE_CATALOG`) и применяется прогоном [`src/validate.py`](../src/validate.py).
Каждое правило относится к измерению качества (DAMA DMBOK) и имеет severity:

- **error** — блокирует перенос строки в новую схему (нарушит её ограничения);
- **warning** — не блокирует, но требует внимания/правки.

## Клиенты (`clients_old`)

| ID | Измерение | Severity | Поле | Условие / обоснование |
|----|-----------|----------|------|-----------------------|
| C001 | completeness | error | full_name | ФИО заполнено и разбирается на фамилию + имя (иначе `first_name/last_name NOT NULL` нарушены) |
| C002 | completeness | warning | email | E-mail заполнен (канал связи с клиентом) |
| C003 | validity | error | email | Соответствует формату (иначе не годится как контакт/идентификатор) |
| C004 | validity | warning | phone | Приводится к E.164 `+7XXXXXXXXXX` |
| C005 | validity | error | birth_date | Разбирается известным форматом даты |
| C006 | range | error | birth_date | Не в будущем; возраст в [0..120] |
| C007 | range | warning | birth_date | Возраст ≥ 18 (доступность финпродуктов) |
| C008 | validity | warning | gender | Сопоставим со справочником (male/female/unknown) |
| C009 | validity | error | status | Сопоставим со справочником статусов |
| C010 | validity | error | currency | Валюта из ISO 4217 (обслуживаемые валюты) |
| C011 | range | warning | balance | Задан и неотрицателен |
| C020 | uniqueness | error | email | Уникален среди клиентов (иначе нарушение `UNIQUE`) |
| C021 | uniqueness | warning | — | Нет дублей по (ФИО + дата рождения) |

## Продукты (`products_old`)

| ID | Измерение | Severity | Поле | Условие / обоснование |
|----|-----------|----------|------|-----------------------|
| P001 | integrity | error | client_id | Ссылается на существующего клиента |
| P002 | validity | warning | product_type | Тип из справочника |
| P003 | range | error | interest_rate | В [0..100] либо не задана |
| P004 | range | error | amount | Тело продукта строго положительно |
| P005 | validity | error | currency | Валюта из ISO 4217 |
| P006 | consistency | error | closed_at | Не раньше `opened_at` |

## Операции (`operations_old`)

| ID | Измерение | Severity | Поле | Условие / обоснование |
|----|-----------|----------|------|-----------------------|
| O001 | integrity | error | product_id | Ссылается на существующий продукт |
| O002 | range | error | amount | Сумма операции строго положительна |
| O003 | validity | error | currency | Валюта из ISO 4217 |
| O004 | validity | warning | op_date | Дата разбирается известным форматом |

## Измерения качества (сводка)

| Измерение | Что проверяет |
|-----------|---------------|
| completeness | заполненность обязательных полей |
| validity | соответствие формату/справочнику |
| range | попадание в допустимый диапазон |
| consistency | согласованность полей между собой |
| uniqueness | отсутствие дублей |
| integrity | ссылочная целостность |

> Автоматическое описание правил, сгенерированное по DDL через Claude API
> (с офлайн-fallback), лежит в [data_quality_rules_ai.md](data_quality_rules_ai.md).
> Артефакты прогона: `data/quality_report.json`, `data/quality_errors.csv`.

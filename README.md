# Data Quality + миграция клиентских данных

Учебно-практический проект: синтетический датасет «клиенты + продукты +
финансовые операции» (генерация через **Faker**) в двух схемах — **старой**
(денормализованной, «грязной») и **новой** (нормализованной, типизированной).
Проект закрывает: данные фин. операций, требования к качеству данных, работу с
БД, миграцию клиентов и продуктов, ИИ-инструменты.

## Что внутри

| Роль | Что сделано | Где |
|------|-------------|-----|
| **Аналитик** | Правила качества, ER-диаграммы обеих схем, мэппинг полей, документ миграции | [`docs/`](docs/) |
| **Разработчик** | Python: валидация + миграция (dry-run, лог ошибок, карантин), тесты на pytest | [`src/`](src/), [`tests/`](tests/) |
| **ИИ** | Генерация описания правил качества по DDL через **Claude API** (с офлайн-fallback) | [`src/ai_rules.py`](src/ai_rules.py) |

## Структура

```
data-quality-migration/
├── src/
│   ├── config.py          # пути + доменные константы (справочники, пороги)
│   ├── db.py              # helper'ы SQLite
│   ├── schemas/           # old_schema.sql, new_schema.sql
│   ├── generate_data.py   # генерация синтетики в старую схему (Faker)
│   ├── transforms.py      # чистые функции нормализации/парсинга
│   ├── quality_rules.py   # движок и каталог правил качества (22 правила)
│   ├── validate.py        # прогон правил -> отчёт + CSV-лог
│   ├── field_mapping.py   # маппинг и трансформации old -> new
│   ├── migrate.py         # миграция (dry-run, карантин, отчёт)
│   └── ai_rules.py        # генерация правил по схеме через Claude API
├── tests/                 # pytest: transforms / quality_rules / migrate
├── docs/                  # ER-диаграммы, мэппинг, правила, план миграции
├── data/                  # артефакты: old.db, new.db, отчёты, логи (gitignored)
├── requirements.txt
├── Makefile
└── pytest.ini
```

## Быстрый старт

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python -m src.generate_data --clients 500 --seed 42   # -> data/old.db
python -m src.validate                                # правила качества -> отчёт + лог
python -m src.migrate --dry-run                        # план миграции без записи
python -m src.migrate                                 # -> data/new.db + отчёт + карантин
python -m pytest                                      # тесты
```

Или одной командой через Makefile:

```bash
make pipeline   # generate -> validate -> dry-run -> migrate
make test
```

## ИИ-инструмент (Claude API)

`src/ai_rules.py` читает DDL схемы и просит Claude (`claude-opus-4-8`,
адаптивное мышление, стриминг) сформулировать правила качества в виде
Markdown-документа. Ключ берётся из `ANTHROPIC_API_KEY`; при его отсутствии или
сбое запроса используется **детерминированный офлайн-fallback** из локального
каталога правил — модуль формирует артефакт в любом окружении.

```bash
export ANTHROPIC_API_KEY=sk-ant-...
python -m src.ai_rules --schema old --out docs/data_quality_rules_ai.md
```

## Артефакты (в `data/`)

| Файл | Содержимое |
|------|------------|
| `old.db` / `new.db` | исходная и целевая БД (SQLite) |
| `quality_report.json` | сводка нарушений качества по правилам/измерениям |
| `quality_errors.csv` | построчный лог нарушений |
| `migration_report.json` | счётчики миграции (read/migrated/fixed/quarantined) |
| `migration_quarantine.csv` | отбракованные строки с причинами |

## Ключевой принцип миграции

Правила качества — широкий надзор (включая warnings). Миграция блокирует строку
в карантин **только если** она нарушила бы ограничения новой схемы
(`NOT NULL`/`CHECK`/`FK`/`UNIQUE`); всё безопасно-исправимое чинится на лету
(нормализация, дедуп e-mail, обнуление битого поля). Подробности —
[docs/migration_plan.md](docs/migration_plan.md).

## Требования

Python 3.9+, пакеты: `faker`, `pytest`, `anthropic` (см. `requirements.txt`).

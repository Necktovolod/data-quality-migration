"""Генерация описания правил качества данных по SQL-схеме через Claude API.

Модуль читает DDL одной из схем и просит Claude сформулировать правила качества
(по измерениям DAMA) в виде готового Markdown-документа. Если ключ
ANTHROPIC_API_KEY недоступен или запрос не удался, используется офлайн-fallback,
который строит документ из локального каталога правил (quality_rules.RULE_CATALOG),
чтобы артефакт формировался в любом окружении.

Запуск:
    export ANTHROPIC_API_KEY=sk-ant-...
    python -m src.ai_rules --schema old --out docs/data_quality_rules_ai.md
    python -m src.ai_rules --schema new            # печать в stdout
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

from src import config, quality_rules

MODEL = "claude-opus-4-8"

SYSTEM_PROMPT = (
    "Ты — аналитик данных и эксперт по Data Quality (DAMA DMBOK). "
    "Тебе дают DDL таблиц. Ты формулируешь практичные правила качества данных."
)

USER_TEMPLATE = """Ниже — DDL {schema_name} схемы клиентских финансовых данных.

Сформулируй правила качества данных в виде Markdown-документа на русском языке.
Требования к ответу:
- сгруппируй правила по измерениям качества: полнота (completeness), валидность
  (validity), диапазоны (range), согласованность (consistency), уникальность
  (uniqueness), ссылочная целостность (integrity);
- для каждого правила укажи: идентификатор (вида Q001), таблицу и поле, severity
  (error/warning), проверяемое условие и краткое обоснование с точки зрения
  финансовых операций;
- оформи каждое измерение отдельной таблицей Markdown;
- не добавляй вступлений и заключений — только заголовок H1 и таблицы.

DDL:
```sql
{schema_sql}
```"""


def build_messages(schema_sql: str, schema_name: str) -> list[dict]:
    return [{"role": "user", "content": USER_TEMPLATE.format(
        schema_name=schema_name, schema_sql=schema_sql)}]


def generate_via_api(schema_sql: str, schema_name: str) -> str:
    """Запрос к Claude API. Бросает исключение, если ключ/сеть недоступны."""
    import anthropic  # локальный импорт: fallback работает и без пакета

    client = anthropic.Anthropic()
    # Стримим ответ и собираем финальное сообщение (безопасно для длинного вывода).
    with client.messages.stream(
        model=MODEL,
        max_tokens=8000,
        thinking={"type": "adaptive"},
        system=SYSTEM_PROMPT,
        messages=build_messages(schema_sql, schema_name),
    ) as stream:
        message = stream.get_final_message()

    parts = [b.text for b in message.content if b.type == "text"]
    return "\n".join(parts).strip()


def generate_offline(schema_name: str) -> str:
    """Детерминированный fallback: документ из локального каталога правил."""
    by_dim: dict[str, list[tuple[str, dict]]] = defaultdict(list)
    for rid, meta in quality_rules.RULE_CATALOG.items():
        by_dim[meta["dim"]].append((rid, meta))

    dim_titles = {
        "completeness": "Полнота (completeness)",
        "validity": "Валидность (validity)",
        "range": "Диапазоны (range)",
        "consistency": "Согласованность (consistency)",
        "uniqueness": "Уникальность (uniqueness)",
        "integrity": "Ссылочная целостность (integrity)",
    }

    lines = [f"# Правила качества данных ({schema_name} схема)", ""]
    lines.append("> Сгенерировано офлайн-fallback из `quality_rules.RULE_CATALOG` "
                 "(ANTHROPIC_API_KEY не задан или запрос не удался).")
    lines.append("")
    for dim, title in dim_titles.items():
        rules = by_dim.get(dim)
        if not rules:
            continue
        lines.append(f"## {title}")
        lines.append("")
        lines.append("| ID | Severity | Правило |")
        lines.append("|----|----------|---------|")
        for rid, meta in sorted(rules):
            lines.append(f"| {rid} | {meta['sev']} | {meta['desc']} |")
        lines.append("")
    return "\n".join(lines).strip()


def generate(schema_name: str) -> tuple[str, str]:
    """Возвращает (markdown, source), где source = 'claude' | 'offline'."""
    schema_path = config.OLD_SCHEMA_SQL if schema_name == "old" else config.NEW_SCHEMA_SQL
    schema_sql = Path(schema_path).read_text(encoding="utf-8")

    try:
        text = generate_via_api(schema_sql, schema_name)
        if text:
            return text, "claude"
    except Exception as exc:  # noqa: BLE001 — любой сбой -> детерминированный fallback
        print(f"[ai_rules] Claude API недоступен ({exc.__class__.__name__}: {exc}); "
              f"использую офлайн-fallback.")
    return generate_offline(schema_name), "offline"


def main() -> None:
    parser = argparse.ArgumentParser(description="Генерация правил качества по схеме через Claude")
    parser.add_argument("--schema", choices=["old", "new"], default="old")
    parser.add_argument("--out", default=None, help="куда сохранить .md (по умолчанию — stdout)")
    args = parser.parse_args()

    text, source = generate(args.schema)
    print(f"[ai_rules] источник: {source}")
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text + "\n", encoding="utf-8")
        print(f"[ai_rules] записано в {out_path}")
    else:
        print()
        print(text)


if __name__ == "__main__":
    main()

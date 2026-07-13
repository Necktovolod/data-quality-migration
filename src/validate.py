"""Прогон правил качества над старой БД и формирование отчёта/лога ошибок.

Артефакты (в data/):
- quality_report.json  — сводка (счётчики по severity/правилу/измерению);
- quality_errors.csv   — построчный лог всех нарушений.

Запуск:
    python -m src.validate
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from src import config, db, quality_rules
from src.quality_rules import Violation


def summarize(violations: list[Violation]) -> dict:
    by_sev = Counter(v.severity for v in violations)
    by_rule = Counter(v.rule_id for v in violations)
    by_dim = Counter(v.dimension for v in violations)
    return {
        "total": len(violations),
        "by_severity": dict(by_sev),
        "by_dimension": dict(by_dim),
        "by_rule": {
            rid: {
                "count": cnt,
                "dimension": quality_rules.RULE_CATALOG[rid]["dim"],
                "severity": quality_rules.RULE_CATALOG[rid]["sev"],
                "description": quality_rules.RULE_CATALOG[rid]["desc"],
            }
            for rid, cnt in sorted(by_rule.items())
        },
    }


def write_reports(violations: list[Violation], out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path = out_dir / "quality_report.json"
    errors_path = out_dir / "quality_errors.csv"

    report_path.write_text(
        json.dumps(summarize(violations), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    with errors_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=["rule_id", "dimension", "severity", "table", "field", "row_id", "message", "value"],
        )
        writer.writeheader()
        for v in violations:
            writer.writerow(v.as_dict())

    return report_path, errors_path


def print_summary(summary: dict) -> None:
    print(f"Всего нарушений: {summary['total']}")
    print("  по severity:", summary["by_severity"])
    print("  по измерениям:", summary["by_dimension"])
    print("  по правилам:")
    for rid, info in summary["by_rule"].items():
        print(f"    {rid} [{info['severity']:<7}] {info['count']:>5}  {info['description']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Валидация качества старой БД")
    parser.add_argument("--db", default=str(config.OLD_DB_PATH))
    parser.add_argument("--out", default=str(config.DATA_DIR))
    args = parser.parse_args()

    conn = db.connect(args.db)
    violations = quality_rules.run_all(conn)
    conn.close()

    summary = summarize(violations)
    report_path, errors_path = write_reports(violations, Path(args.out))
    print_summary(summary)
    print(f"\nОтчёт:  {report_path}")
    print(f"Лог:    {errors_path}")


if __name__ == "__main__":
    main()

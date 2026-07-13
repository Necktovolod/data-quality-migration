"""Миграция данных old -> new с поддержкой dry-run и карантина.

Логика:
1. Строим ПЛАН в памяти: по каждой строке решаем «мигрировать» или «в карантин»,
   попутно накапливая warnings (починенные поля). FK-зависимости учитываются
   через множества уже мигрированных id (клиент -> продукт -> операция).
2. dry-run: план строится и логируется, но новая БД не пишется.
3. Боевой прогон: применяем схему new и вставляем «хорошие» строки в одной
   транзакции.

Артефакты (в data/):
- migration_report.json        — счётчики read/migrated/quarantined + warnings;
- migration_quarantine.csv     — строки, не прошедшие миграцию, с причинами.

Запуск:
    python -m src.migrate --dry-run
    python -m src.migrate
"""
from __future__ import annotations

import argparse
import csv
import json
import logging
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from src import config, db, field_mapping

logger = logging.getLogger("migrate")


@dataclass
class TablePlan:
    """Собранные строки для одной целевой таблицы + учёт по источнику."""
    rows: list = field(default_factory=list)


@dataclass
class MigrationPlan:
    inserts: dict = field(default_factory=lambda: {
        "clients": [], "addresses": [], "accounts": [],
        "products": [], "transactions": [],
    })
    quarantine: list = field(default_factory=list)   # {entity, source_id, reasons}
    warnings: list = field(default_factory=list)     # {entity, source_id, warnings}
    counters: Counter = field(default_factory=Counter)


def build_plan(old_conn) -> MigrationPlan:
    plan = MigrationPlan()

    clients = [dict(r) for r in old_conn.execute("SELECT * FROM clients_old ORDER BY id")]
    products = [dict(r) for r in old_conn.execute("SELECT * FROM products_old ORDER BY id")]
    operations = [dict(r) for r in old_conn.execute("SELECT * FROM operations_old ORDER BY id")]

    used_emails: set[str] = set()
    migrated_client_ids: set[int] = set()
    migrated_product_ids: set[int] = set()

    # 1. Клиенты (+ адрес + счёт).
    plan.counters["clients_read"] = len(clients)
    for row in clients:
        res = field_mapping.map_client(row, used_emails)
        if res.ok:
            migrated_client_ids.add(res.source_id)
            for table, rec in res.records.items():
                plan.inserts[table].append(rec)
            plan.counters["clients_migrated"] += 1
            if res.warnings:
                plan.warnings.append({"entity": "client", "source_id": res.source_id, "warnings": res.warnings})
                plan.counters["clients_fixed"] += 1
        else:
            plan.quarantine.append({"entity": "client", "source_id": res.source_id, "reasons": res.errors})
            plan.counters["clients_quarantined"] += 1

    # 2. Продукты (зависят от мигрированных клиентов).
    plan.counters["products_read"] = len(products)
    for row in products:
        res = field_mapping.map_product(row, migrated_client_ids)
        if res.ok:
            migrated_product_ids.add(res.source_id)
            plan.inserts["products"].append(res.records["products"])
            plan.counters["products_migrated"] += 1
            if res.warnings:
                plan.warnings.append({"entity": "product", "source_id": res.source_id, "warnings": res.warnings})
                plan.counters["products_fixed"] += 1
        else:
            plan.quarantine.append({"entity": "product", "source_id": res.source_id, "reasons": res.errors})
            plan.counters["products_quarantined"] += 1

    # 3. Операции (зависят от клиентов и продуктов).
    plan.counters["operations_read"] = len(operations)
    for row in operations:
        res = field_mapping.map_operation(row, migrated_client_ids, migrated_product_ids)
        if res.ok:
            plan.inserts["transactions"].append(res.records["transactions"])
            plan.counters["operations_migrated"] += 1
            if res.warnings:
                plan.warnings.append({"entity": "operation", "source_id": res.source_id, "warnings": res.warnings})
                plan.counters["operations_fixed"] += 1
        else:
            plan.quarantine.append({"entity": "operation", "source_id": res.source_id, "reasons": res.errors})
            plan.counters["operations_quarantined"] += 1

    return plan


# Порядок вставки учитывает внешние ключи.
_INSERT_ORDER = ["clients", "addresses", "accounts", "products", "transactions"]


def _insert_rows(new_conn, table: str, rows: list[dict]) -> None:
    if not rows:
        return
    cols = list(rows[0].keys())
    placeholders = ",".join("?" for _ in cols)
    sql = f"INSERT INTO {table} ({','.join(cols)}) VALUES ({placeholders})"
    new_conn.executemany(sql, [tuple(r[c] for c in cols) for r in rows])


def apply_plan(plan: MigrationPlan) -> None:
    """Боевой прогон: пересоздаёт новую БД и вставляет запланированные строки."""
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    new_conn = db.connect(config.NEW_DB_PATH)
    db.apply_schema(new_conn, config.NEW_SCHEMA_SQL)
    with new_conn:
        for table in _INSERT_ORDER:
            _insert_rows(new_conn, table, plan.inserts[table])
    new_conn.close()


def write_reports(plan: MigrationPlan, dry_run: bool, out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path = out_dir / "migration_report.json"
    quarantine_path = out_dir / "migration_quarantine.csv"

    report = {
        "mode": "dry-run" if dry_run else "applied",
        "counters": dict(plan.counters),
        "planned_inserts": {t: len(rows) for t, rows in plan.inserts.items()},
        "quarantine_total": len(plan.quarantine),
        "fixed_total": len(plan.warnings),
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    with quarantine_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["entity", "source_id", "reasons"])
        for q in plan.quarantine:
            writer.writerow([q["entity"], q["source_id"], "; ".join(q["reasons"])])

    return report_path, quarantine_path


def run(dry_run: bool = True, out_dir: Path | None = None) -> MigrationPlan:
    out_dir = out_dir or config.DATA_DIR
    old_conn = db.connect(config.OLD_DB_PATH)
    plan = build_plan(old_conn)
    old_conn.close()

    if not dry_run:
        apply_plan(plan)

    write_reports(plan, dry_run, out_dir)
    return plan


def _print_summary(plan: MigrationPlan, dry_run: bool) -> None:
    print("РЕЖИМ:", "DRY-RUN (запись не выполнялась)" if dry_run else "APPLIED (данные записаны)")
    c = plan.counters
    for entity in ("clients", "products", "operations"):
        print(
            f"  {entity:<11} read={c[entity + '_read']:>5} "
            f"migrated={c[entity + '_migrated']:>5} "
            f"fixed={c[entity + '_fixed']:>5} "
            f"quarantined={c[entity + '_quarantined']:>5}"
        )
    print(f"  Итого в карантине: {len(plan.quarantine)}; строк с правками: {len(plan.warnings)}")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Миграция old -> new")
    parser.add_argument("--dry-run", action="store_true", help="только план, без записи в new.db")
    parser.add_argument("--out", default=str(config.DATA_DIR))
    args = parser.parse_args()

    plan = run(dry_run=args.dry_run, out_dir=Path(args.out))
    _print_summary(plan, args.dry_run)
    report_path = Path(args.out) / "migration_report.json"
    quarantine_path = Path(args.out) / "migration_quarantine.csv"
    print(f"\nОтчёт:   {report_path}")
    print(f"Карантин:{quarantine_path}")
    if not args.dry_run:
        print(f"NEW DB:  {config.NEW_DB_PATH}")


if __name__ == "__main__":
    main()

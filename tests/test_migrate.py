"""Тесты миграции: маппинг полей, план, карантин, применение (src/migrate.py)."""
from __future__ import annotations

from src import config, db, field_mapping, migrate

from tests.conftest import insert_clients, insert_operations, insert_products


def _seed(conn):
    insert_clients(conn, [
        # 1: чистый клиент -> мигрирует, счёт создаётся
        (1, "Иванов Иван Иванович", "ivan@example.com", "+79991234567",
         "1990-05-01", "male", "РФ", "Москва", "ул. 1", "active", 1000.0, "RUB",
         "2020-01-01 10:00:00"),
        # 2: дубль e-mail (обнуляется), ACTIVE->active, -50->0, rub->RUB
        (2, "Петров Пётр Петрович", "IVAN@EXAMPLE.COM ", "89991234567",
         "01.05.1985", "муж", "РФ", "Казань", "ул. 2", "ACTIVE", -50.0, "rub",
         "2020-02-02 10:00:00"),
        # 3: имя не разбирается + статус не сопоставлен -> карантин
        (3, "12345", "bad@", "999", "нет", "xz", "РФ", "Москва", "ул. 3",
         "неизвестно", None, "", "2020-03-03 10:00:00"),
        # 4: заблокированный клиент с USD-счётом -> мигрирует
        (4, "Сидоров Сидор Сидорович", "sid@example.com", "+79990000000",
         "1970-01-01", "female", "РФ", "Уфа", "ул. 4", "blocked", 2000.0, "USD",
         "2020-04-04 10:00:00"),
    ])
    insert_products(conn, [
        (1, 1, "Вклад", "deposit", 100000.0, "RUB", 5.0, "2021-01-01", None, "active"),
        (2, 999, "Карта", "card", 5000.0, "RUB", None, "2021-02-01", None, "active"),   # сирота
        (3, 4, "Кредит", "loan", 50000.0, "USD", 150.0, "2021-03-01", None, "active"),  # ставка вне диапазона
        (4, 1, "Счёт", "account", 0.0, "RUB", 0.0, "2021-04-01", "2020-01-01", "closed"),  # closed<opened
    ])
    insert_operations(conn, [
        (1, 1, 1, "debit", 500.0, "RUB", "2022-01-01 10:00:00", "покупка"),
        (2, 2, 1, "credit", 100.0, "RUB", "2022-02-01 10:00:00", "продукт не мигрировал"),
        (3, 1, 3, "debit", 100.0, "RUB", "2022-03-01 10:00:00", "клиент в карантине"),
        (4, 1, 1, "fee", -10.0, "RUB", "2022-04-01 10:00:00", "неположительная сумма"),
    ])


def test_map_client_dedup_and_fixes():
    used = set()
    r1 = field_mapping.map_client(
        {"id": 1, "full_name": "Иванов Иван", "email": "a@example.com",
         "phone": "89991234567", "birth_date": "1990-05-01", "gender": "муж",
         "country": "РФ", "city": "М", "address": "ул", "status": "ACTIVE",
         "balance": -10.0, "currency": "rub", "created_at": "2020-01-01"}, used)
    assert r1.ok
    assert r1.records["clients"]["status"] == "active"
    assert r1.records["clients"]["phone"] == "+79991234567"
    assert r1.records["accounts"]["balance"] == 0.0        # отрицательный -> 0
    assert r1.records["accounts"]["currency"] == "RUB"

    # второй клиент с тем же e-mail -> обнулён
    r2 = field_mapping.map_client(
        {"id": 2, "full_name": "Петров Пётр", "email": "A@EXAMPLE.COM",
         "phone": "", "birth_date": "", "gender": "", "country": "", "city": "",
         "address": "", "status": "active", "balance": 5.0, "currency": "USD",
         "created_at": "2020-01-01"}, used)
    assert r2.ok
    assert r2.records["clients"]["email"] is None


def test_map_client_quarantine_on_bad_name_and_status():
    res = field_mapping.map_client(
        {"id": 3, "full_name": "12345", "status": "мусор", "email": None,
         "phone": None, "birth_date": None, "gender": None, "country": None,
         "city": None, "address": None, "balance": None, "currency": None,
         "created_at": None}, set())
    assert not res.ok
    assert len(res.errors) >= 1


def test_build_plan_counts(old_conn):
    _seed(old_conn)
    plan = migrate.build_plan(old_conn)
    c = plan.counters

    assert c["clients_migrated"] == 3 and c["clients_quarantined"] == 1
    assert c["products_migrated"] == 2 and c["products_quarantined"] == 2
    assert c["operations_migrated"] == 2 and c["operations_quarantined"] == 2

    # e-mail клиента 2 обнулён из-за дубля
    client2 = next(r for r in plan.inserts["clients"] if r["id"] == 2)
    assert client2["email"] is None

    # счёт создаётся у 1, 2, 4 (у 2 баланс -50 -> 0)
    assert len(plan.inserts["accounts"]) == 3


def test_apply_plan_produces_valid_new_db(old_conn, tmp_path, monkeypatch):
    _seed(old_conn)
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "NEW_DB_PATH", tmp_path / "new.db")

    plan = migrate.build_plan(old_conn)
    migrate.apply_plan(plan)

    conn = db.connect(config.NEW_DB_PATH)
    try:
        assert db.table_count(conn, "clients") == 3
        assert db.table_count(conn, "products") == 2
        assert db.table_count(conn, "transactions") == 2
        # ссылочная целостность соблюдена
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        # e-mail уникальны среди непустых
        dups = conn.execute(
            "SELECT COUNT(*) FROM (SELECT email FROM clients "
            "WHERE email IS NOT NULL GROUP BY email HAVING COUNT(*)>1)"
        ).fetchone()[0]
        assert dups == 0
        # операция без мигрировавшего продукта сохранена со связью NULL
        null_links = conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE product_id IS NULL"
        ).fetchone()[0]
        assert null_links == 1
    finally:
        conn.close()


def test_dry_run_writes_no_db(old_conn, tmp_path, monkeypatch):
    _seed(old_conn)
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "NEW_DB_PATH", tmp_path / "new.db")
    monkeypatch.setattr(config, "OLD_DB_PATH", tmp_path / "old.db")

    # Подменяем источник плана на наш in-memory conn.
    monkeypatch.setattr(migrate.db, "connect", lambda _p: old_conn)
    plan = migrate.run(dry_run=True, out_dir=tmp_path)

    assert not (tmp_path / "new.db").exists()          # запись не выполнялась
    assert (tmp_path / "migration_report.json").exists()
    assert (tmp_path / "migration_quarantine.csv").exists()
    assert plan.counters["clients_migrated"] == 3

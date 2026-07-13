"""Генерация синтетического датасета «клиенты + продукты + операции» через Faker.

Данные пишутся в СТАРУЮ (legacy) схему и намеренно содержат типовые дефекты
качества с контролируемой вероятностью (см. блок ISSUE_RATES). Это даёт
предсказуемый, воспроизводимый материал для правил качества и миграции.

Запуск:
    python -m src.generate_data --clients 500 --seed 42
"""
from __future__ import annotations

import argparse
import random
from datetime import date, datetime, timedelta

from faker import Faker

from src import config, db

# Вероятности внесения конкретного дефекта (0..1). Меняются под нужный «шум».
ISSUE_RATES = {
    "email_invalid": 0.08,      # адрес без @ / с пробелом
    "email_duplicate": 0.05,    # переиспользовать чужой email (нарушение уникальности)
    "email_empty": 0.03,
    "name_dirty": 0.06,         # цифры/лишние пробелы в ФИО
    "name_empty": 0.02,
    "phone_invalid": 0.07,      # слишком короткий/битый номер
    "birth_bad": 0.08,          # непарсимый формат / пусто
    "birth_future": 0.02,       # дата рождения в будущем
    "birth_minor": 0.03,        # возраст < 18
    "gender_dirty": 0.10,       # M/муж/woman вместо нормализованного
    "status_dirty": 0.12,
    "currency_dirty": 0.12,     # rub/$/пусто
    "balance_null": 0.05,
    "balance_negative": 0.04,
    "product_orphan": 0.05,     # client_id указывает на несуществующего клиента
    "rate_out_of_range": 0.06,  # ставка < 0 или > 100
    "amount_nonpositive": 0.05,
    "closed_before_open": 0.04,
}

CITIES = ["Москва", "Санкт-Петербург", "Казань", "Новосибирск", "Екатеринбург"]


def _maybe(rate_key: str) -> bool:
    return random.random() < ISSUE_RATES[rate_key]


def _patronymic(fake: Faker) -> str:
    """Отчество (ru_RU): пытаемся через middle_name, иначе пусто."""
    try:
        return fake.middle_name()
    except Exception:  # noqa: BLE001 — провайдер может отсутствовать
        return ""


def _make_phone() -> str:
    """Валидный РФ-номер в одном из «грязных» форматов, иногда битый."""
    ten = "9" + "".join(random.choice("0123456789") for _ in range(9))
    if _maybe("phone_invalid"):
        return ten[: random.choice([5, 6, 7])]  # слишком короткий
    fmt = random.choice(
        [
            "+7{a}",           # +79991234567
            "8{a}",            # 89991234567
            "+7 ({p}) {b}-{c}-{d}",
            "7-{p}-{b}-{c}-{d}",
            "{a}",             # без кода страны
        ]
    )
    p, b, c, d = ten[0:3], ten[3:6], ten[6:8], ten[8:10]
    return fmt.format(a=ten, p=p, b=b, c=c, d=d)


def _make_birth(fake: Faker) -> str | None:
    if _maybe("birth_bad"):
        return random.choice(["", "неизвестно", "01-13-1990", None])
    if _maybe("birth_future"):
        d = date.today() + timedelta(days=random.randint(30, 900))
    elif _maybe("birth_minor"):
        d = date.today() - timedelta(days=365 * random.randint(1, 17))
    else:
        d = fake.date_of_birth(minimum_age=18, maximum_age=85)
    fmt = random.choice(config.KNOWN_DATE_FORMATS)
    return d.strftime(fmt)


def _make_email(fake: Faker, pool: list[str]) -> str | None:
    if _maybe("email_empty"):
        return random.choice(["", None])
    if _maybe("email_duplicate") and pool:
        return random.choice(pool)
    email = fake.email()
    if _maybe("email_invalid"):
        email = random.choice([email.replace("@", " "), email.replace("@", ""), " " + email])
    else:
        # даже валидные адреса иногда приходят в верхнем регистре / с пробелами
        if random.random() < 0.2:
            email = "  " + email.upper() + " "
    return email


def _make_name(fake: Faker) -> str | None:
    if _maybe("name_empty"):
        return random.choice(["", None])
    parts = [fake.last_name(), fake.first_name(), _patronymic(fake)]
    full = " ".join(p for p in parts if p)
    if _maybe("name_dirty"):
        full = random.choice([f"  {full} ", full + " 123", full.replace(" ", "  ")])
    return full


def _dirty_gender(fake: Faker) -> str | None:
    if _maybe("gender_dirty"):
        return random.choice(["M", "F", "муж", "жен", "male", "woman", "", None])
    return random.choice(["male", "female"])


def _dirty_status() -> str:
    if _maybe("status_dirty"):
        return random.choice(["ACTIVE", "Active", "заблокирован", "block", "1", ""])
    return random.choice(["active", "blocked", "closed"])


def _dirty_currency() -> str | None:
    if _maybe("currency_dirty"):
        return random.choice(["rub", "$", "руб", "", None, "XXX"])
    return random.choice(sorted(config.ALLOWED_CURRENCIES))


def _make_balance() -> float | None:
    if _maybe("balance_null"):
        return None
    if _maybe("balance_negative"):
        return -round(random.uniform(1, 5000), 2)
    return round(random.uniform(0, 500000), 2)


def _dt_str(days_back_max: int = 2000) -> str:
    d = datetime.now() - timedelta(days=random.randint(0, days_back_max), minutes=random.randint(0, 1440))
    return d.strftime("%Y-%m-%d %H:%M:%S")


def generate(n_clients: int, seed: int = 42) -> dict:
    """Генерирует и записывает датасет в OLD_DB_PATH. Возвращает счётчики."""
    random.seed(seed)
    Faker.seed(seed)
    fake = Faker("ru_RU")

    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = db.connect(config.OLD_DB_PATH)
    db.apply_schema(conn, config.OLD_SCHEMA_SQL)

    email_pool: list[str] = []
    clients: list[tuple] = []
    for cid in range(1, n_clients + 1):
        email = _make_email(fake, email_pool)
        if isinstance(email, str) and "@" in email:
            email_pool.append(email.strip())
        clients.append(
            (
                cid,
                _make_name(fake),
                email,
                _make_phone(),
                _make_birth(fake),
                _dirty_gender(fake),
                fake.country(),
                random.choice(CITIES),
                fake.street_address(),
                _dirty_status(),
                _make_balance(),
                _dirty_currency(),
                _dt_str(),
            )
        )

    products: list[tuple] = []
    operations: list[tuple] = []
    pid = 0
    oid = 0
    ptypes = ["deposit", "card", "loan", "DEPOSIT", "Card"]
    for cid in range(1, n_clients + 1):
        for _ in range(random.randint(0, 3)):
            pid += 1
            client_ref = cid
            if _maybe("product_orphan"):
                client_ref = n_clients + random.randint(1, 500)  # несуществующий клиент

            amount = round(random.uniform(1000, 1_000_000), 2)
            if _maybe("amount_nonpositive"):
                amount = random.choice([0.0, -amount])

            if _maybe("rate_out_of_range"):
                rate = random.choice([-3.5, 150.0, 999.0])
            elif random.random() < 0.1:
                rate = None
            else:
                rate = round(random.uniform(0.5, 25.0), 2)

            opened = date.today() - timedelta(days=random.randint(30, 3000))
            closed = None
            if random.random() < 0.4:
                delta = random.randint(30, 1500)
                closed_d = opened + timedelta(days=delta)
                if _maybe("closed_before_open"):
                    closed_d = opened - timedelta(days=random.randint(10, 300))
                closed = closed_d.strftime("%Y-%m-%d")

            products.append(
                (
                    pid,
                    client_ref,
                    fake.bs().title(),
                    random.choice(ptypes),
                    amount,
                    _dirty_currency(),
                    rate,
                    opened.strftime("%Y-%m-%d"),
                    closed,
                    random.choice(["active", "closed", "overdue", "ACTIVE"]),
                )
            )

            for _ in range(random.randint(0, 5)):
                oid += 1
                op_amount = round(random.uniform(10, 100000), 2)
                if _maybe("amount_nonpositive"):
                    op_amount = random.choice([0.0, -op_amount])
                operations.append(
                    (
                        oid,
                        pid,
                        client_ref,
                        random.choice(["debit", "credit", "fee", "DEBIT", "Credit"]),
                        op_amount,
                        _dirty_currency(),
                        _dt_str(1200),
                        fake.sentence(nb_words=4),
                    )
                )

    with conn:
        conn.executemany(
            "INSERT INTO clients_old VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", clients
        )
        conn.executemany(
            "INSERT INTO products_old VALUES (?,?,?,?,?,?,?,?,?,?)", products
        )
        conn.executemany(
            "INSERT INTO operations_old VALUES (?,?,?,?,?,?,?,?)", operations
        )

    counts = {
        "clients": len(clients),
        "products": len(products),
        "operations": len(operations),
    }
    conn.close()
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Генерация синтетики в старую схему")
    parser.add_argument("--clients", type=int, default=500)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    counts = generate(args.clients, args.seed)
    print(f"OLD DB: {config.OLD_DB_PATH}")
    for k, v in counts.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()

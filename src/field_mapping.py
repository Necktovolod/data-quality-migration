"""Маппинг и трансформация полей old -> new (по одной строке за раз).

Каждая функция map_* принимает строку старой таблицы (dict) и возвращает
MapResult:
- ok=True  -> records содержит готовые строки целевых таблиц;
- ok=False -> errors содержит блокирующие причины (строка уйдёт в карантин);
- warnings -> неблокирующие правки (поле нормализовано/обнулено/связь потеряна).

Строка блокируется ТОЛЬКО если её нельзя вставить в новую схему без нарушения
её ограничений (NOT NULL / CHECK / FK / UNIQUE). Всё, что можно безопасно
починить, чинится с записью warning.

Соответствие полей задокументировано в docs/field_mapping.md.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from src import config, transforms


@dataclass
class MapResult:
    source_id: int
    ok: bool = True
    records: dict = field(default_factory=dict)   # имя целевой таблицы -> строка
    errors: list = field(default_factory=list)    # блокирующие причины
    warnings: list = field(default_factory=list)  # неблокирующие правки

    def fail(self, reason: str) -> "MapResult":
        self.ok = False
        self.errors.append(reason)
        return self

    def warn(self, reason: str) -> "MapResult":
        self.warnings.append(reason)
        return self


# --- Клиент -> clients + addresses + accounts -------------------------------
def map_client(row: dict, used_emails: set[str]) -> MapResult:
    res = MapResult(source_id=row.get("id"))
    cid = row.get("id")

    last, first, middle = transforms.split_full_name(row.get("full_name"))
    if not last or not first:
        res.fail("ФИО не разбирается на фамилию и имя (clients.first_name/last_name NOT NULL)")

    status = transforms.normalize_client_status(row.get("status"))
    if status is None:
        res.fail(f"Статус '{row.get('status')}' не сопоставлен (clients.status NOT NULL/CHECK)")

    if not res.ok:
        return res

    # E-mail: нормализуем; невалидный/дублирующийся -> None (поле nullable, но UNIQUE).
    email = None
    if transforms.is_valid_email(row.get("email")):
        norm = transforms.normalize_email(row.get("email"))
        if norm in used_emails:
            res.warn(f"E-mail '{norm}' дублируется -> обнулён (UNIQUE)")
        else:
            email = norm
            used_emails.add(norm)
    elif transforms.clean_str(row.get("email")):
        res.warn("E-mail невалиден -> обнулён")

    phone = transforms.normalize_phone(row.get("phone"))
    if row.get("phone") and phone is None:
        res.warn("Телефон не приведён к E.164 -> обнулён")

    bdate = transforms.parse_date(row.get("birth_date"))
    birth_iso = None
    if bdate is None and transforms.clean_str(row.get("birth_date")):
        res.warn("Дата рождения не разобрана -> обнулена")
    elif bdate is not None:
        import datetime as _dt
        if bdate > _dt.date.today() or transforms.age_on(bdate) > config.MAX_AGE:
            res.warn("Недопустимая дата рождения -> обнулена")
        else:
            birth_iso = bdate.isoformat()

    gender = transforms.normalize_gender(row.get("gender"))

    res.records["clients"] = {
        "id": cid,
        "first_name": first,
        "last_name": last,
        "middle_name": middle,
        "email": email,
        "phone": phone,
        "birth_date": birth_iso,
        "gender": gender,
        "status": status,
        "created_at": transforms.clean_str(row.get("created_at")) or _now(),
    }

    # Адрес: 1:1, вынесен в отдельную таблицу.
    res.records["addresses"] = {
        "client_id": cid,
        "country": transforms.clean_str(row.get("country")),
        "city": transforms.clean_str(row.get("city")),
        "address": transforms.clean_str(row.get("address")),
    }

    # Счёт создаём только при валидной валюте и заданном балансе.
    currency = transforms.normalize_currency(row.get("currency"))
    balance = row.get("balance")
    if currency and balance is not None:
        if balance < 0:
            res.warn("Отрицательный баланс -> 0")
            balance = 0.0
        res.records["accounts"] = {
            "client_id": cid,
            "currency": currency,
            "balance": balance,
            "opened_at": transforms.clean_str(row.get("created_at")),
            "status": status,
        }
    else:
        res.warn("Счёт не создан (нет валюты или баланса)")

    return res


# --- Продукт -> products ----------------------------------------------------
def map_product(row: dict, migrated_client_ids: set[int]) -> MapResult:
    res = MapResult(source_id=row.get("id"))
    pid = row.get("id")

    client_id = row.get("client_id")
    if client_id not in migrated_client_ids:
        res.fail(f"client_id={client_id} отсутствует среди мигрированных клиентов (FK)")

    ptype = transforms.normalize_enum(row.get("product_type"), config.PRODUCT_TYPES)
    if ptype is None:
        res.fail(f"product_type '{row.get('product_type')}' вне справочника (CHECK)")

    currency = transforms.normalize_currency(row.get("currency"))
    if currency is None:
        res.fail(f"Валюта '{row.get('currency')}' вне ISO 4217 (CHECK)")

    status = transforms.normalize_enum(row.get("status"), config.PRODUCT_STATUSES)
    if status is None:
        res.fail(f"status '{row.get('status')}' вне справочника (CHECK)")

    amount = row.get("amount")
    if amount is not None and amount < 0:
        res.fail("Тело продукта отрицательно (CHECK principal >= 0)")

    rate = row.get("interest_rate")
    if rate is not None and not (config.MIN_INTEREST_RATE <= rate <= config.MAX_INTEREST_RATE):
        res.fail(f"Ставка {rate} вне [0..100] (CHECK)")

    if not res.ok:
        return res

    opened = transforms.parse_date(row.get("opened_at"))
    closed = transforms.parse_date(row.get("closed_at"))
    closed_iso = closed.isoformat() if closed else None
    if opened and closed and closed < opened:
        res.warn("closed_at раньше opened_at -> обнулён")
        closed_iso = None

    res.records["products"] = {
        "id": pid,
        "client_id": client_id,
        "product_type": ptype,
        "name": transforms.clean_str(row.get("product_name")),
        "principal": amount,
        "currency": currency,
        "interest_rate": rate,
        "opened_at": opened.isoformat() if opened else None,
        "closed_at": closed_iso,
        "status": status,
    }
    return res


# --- Операция -> transactions -----------------------------------------------
def map_operation(row: dict, migrated_client_ids: set[int],
                  migrated_product_ids: set[int]) -> MapResult:
    res = MapResult(source_id=row.get("id"))
    oid = row.get("id")

    client_id = row.get("client_id")
    if client_id not in migrated_client_ids:
        res.fail(f"client_id={client_id} отсутствует среди мигрированных клиентов (FK)")

    direction = transforms.normalize_enum(row.get("op_type"), config.TX_DIRECTIONS)
    if direction is None:
        res.fail(f"op_type '{row.get('op_type')}' вне справочника (CHECK)")

    amount = row.get("amount")
    if amount is None or amount <= 0:
        res.fail("Сумма операции не положительна (CHECK amount > 0)")

    currency = transforms.normalize_currency(row.get("currency"))
    if currency is None:
        res.fail(f"Валюта '{row.get('currency')}' вне ISO 4217 (CHECK)")

    if not res.ok:
        return res

    # product_id nullable: если продукт не мигрировал — теряем связь, но операцию храним.
    product_id = row.get("product_id")
    if product_id not in migrated_product_ids:
        res.warn(f"product_id={product_id} не мигрировал -> связь обнулена")
        product_id = None

    occurred = transforms.parse_date(row.get("op_date"))
    res.records["transactions"] = {
        "id": oid,
        "product_id": product_id,
        "client_id": client_id,
        "direction": direction,
        "amount": amount,
        "currency": currency,
        "occurred_at": (occurred.isoformat() if occurred else transforms.clean_str(row.get("op_date")) or _now()),
        "description": transforms.clean_str(row.get("description")),
    }
    return res


def _now() -> str:
    import datetime as _dt
    return _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

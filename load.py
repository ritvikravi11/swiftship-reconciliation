"""Validate input before writing it to PostgreSQL."""

import argparse
import csv
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from seed import DATA

ROOT = Path(__file__).resolve().parent
CENT = Decimal("0.01")
FX = {"USD": Decimal("1.00"), "EUR": Decimal("1.10")}

SOURCES = {
    "orders.csv": ("orders", (
        "order_id", "carrier", "tier", "promised_at", "status",
        "order_value_usd", "contracted_usd", "sla_penalty_usd",
    )),
    "tracking_events.json": ("tracking_events", ("event_id", "order_id", "carrier", "status", "event_at")),
    "invoices.json": ("invoices", (
        "invoice_id", "order_id", "carrier", "invoiced_at", "original_amount", "currency", "amount_usd",
    )),
}


def required(record, field):
    value = record.get(field)
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise ValueError(f"{field}: expected non-empty text")
    return value.strip()


def choice(record, field, choices):
    value = required(record, field)
    if value not in choices:
        raise ValueError(f"{field}: unsupported value {value!r}")
    return value


def date(record, field):
    value = required(record, field)
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        try:
            parsed = datetime.strptime(value, "%d/%m/%Y %H:%M")
        except ValueError as error:
            raise ValueError(f"{field}: invalid timestamp {value!r}") from error
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def money(value, field, currency="USD"):
    raw = str(value).strip()
    symbol = {"USD": "$", "EUR": "€"}[currency]
    raw = raw.removeprefix(symbol).strip()
    pattern = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?" if currency == "USD" else r"\d+(?:[.,]\d+)?"
    if not re.fullmatch(pattern, raw):
        raise ValueError(f"{field}: invalid {currency} amount {value!r}")
    normalized = raw.replace(",", "" if currency == "USD" else ".")
    try:
        rounded = Decimal(normalized).quantize(CENT, rounding=ROUND_HALF_UP)
    except InvalidOperation as error:
        raise ValueError(f"{field}: amount is out of range") from error
    if rounded >= Decimal("1000000000000"):
        raise ValueError(f"{field}: amount is out of range")
    return rounded


def parse_record(table, record):
    if not isinstance(record, dict):
        raise ValueError("expected a record object")
    if None in record:
        raise ValueError("CSV row has more fields than the header")
    order_id = required(record, "order_id")
    if table == "orders":
        carrier = required(record, "carrier") if record.get("carrier") else None
        return (
            order_id, carrier, choice(record, "tier", {"Standard", "Enterprise"}),
            date(record, "promised_at"), choice(record, "status", {"Active", "Cancelled", "Duplicate"}),
            *(money(record.get(field), field) for field in ("order_value_usd", "contracted_usd", "sla_penalty_usd")),
        )
    carrier = required(record, "carrier")
    if table == "tracking_events":
        status = choice(record, "status", {"PickedUp", "InTransit", "Delayed", "OutForDelivery", "Delivered"})
        return required(record, "event_id"), order_id, carrier, status, date(record, "event_at")
    currency = choice(record, "currency", FX)
    amount = money(record.get("amount"), "amount", currency)
    amount_usd = (amount * FX[currency]).quantize(CENT, rounding=ROUND_HALF_UP)
    if amount_usd >= Decimal("1000000000000"):
        raise ValueError("amount: converted USD amount is out of range")
    return required(record, "invoice_id"), order_id, carrier, date(record, "invoiced_at"), amount, currency, amount_usd


def read_records(path):
    if path.suffix == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            yield from csv.DictReader(stream, strict=True)
    else:
        records = json.loads(path.read_text(encoding="utf-8-sig"), parse_float=Decimal, parse_constant=str)
        if not isinstance(records, list):
            raise ValueError("expected a JSON array")
        yield from records


def quarantine(connection, source, record, reason):
    # JSONB rejects NUL characters. Store their escaped text representation.
    payload = json.dumps(record, default=str, allow_nan=False).replace("\\u0000", "\\\\u0000")
    normalized = json.loads(payload)
    fingerprint = hashlib.sha256(json.dumps([normalized, reason], sort_keys=True).encode()).hexdigest()
    connection.execute(
        "INSERT INTO quarantine VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING",
        (source, Jsonb(normalized), reason, fingerprint),
    )


def load_source(connection, path, table, columns):
    identifiers = sql.SQL(", ").join(map(sql.Identifier, columns))
    insert = sql.SQL("INSERT INTO {} ({}) VALUES ({}) ON CONFLICT DO NOTHING RETURNING {}").format(
        sql.Identifier(table), identifiers, sql.SQL(", ").join(sql.Placeholder() for _ in columns),
        sql.Identifier(columns[0]),
    )
    lookup = sql.SQL("SELECT {} FROM {} WHERE {} = %s").format(
        identifiers, sql.Identifier(table), sql.Identifier(columns[0]),
    )
    try:
        for record in read_records(path):
            try:
                values = parse_record(table, record)
            except ValueError as error:
                quarantine(connection, path.name, record, str(error))
                continue
            if connection.execute(insert, values).fetchone() is None:
                existing = connection.execute(lookup, (values[0],)).fetchone()
                if existing != values:
                    quarantine(connection, path.name, record, f"{columns[0]}: conflicting reuse of {values[0]!r}")
    except (UnicodeError, csv.Error, ValueError) as error:
        quarantine(connection, path.name, {"raw_file_hex": path.read_bytes().hex()}, str(error))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA)
    args = parser.parse_args()
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        # Keep schema creation and overlapping batch loads serialized.
        connection.execute("SELECT pg_advisory_xact_lock(420017)")
        connection.execute((ROOT / "schema.sql").read_text(encoding="utf-8"))
        for filename, (table, columns) in SOURCES.items():
            load_source(connection, args.data_dir / filename, table, columns)
        print(connection.execute("""
            SELECT (SELECT count(*) FROM orders) AS orders,
                   (SELECT count(*) FROM tracking_events) AS events,
                   (SELECT count(*) FROM invoices) AS invoices,
                   (SELECT count(*) FROM quarantine) AS quarantined,
                   (SELECT count(*) FROM exceptions) AS exceptions
        """).fetchone())


if __name__ == "__main__":
    main()

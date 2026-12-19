"""Canonical types and release-pinned Bronze contracts, shared by Glue and Lambda."""

import csv
import hashlib
import io
import json
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

DAYS = ("DAY1", "DAY2", "DAY3")
# production, sales, net, gross and discount are independently checked during replay
EXPECTED = {
    "DAY1": (18, 13, 18478500),
    "DAY2": (20, 14, 20376000),
    "DAY3": (19, 15, 22059000),
}
OPS = {
    "DAY1": [[20, 0, 0], [13, 0, 0]],
    "DAY2": [[2, 1, 0], [2, 1, 1]],
    "DAY3": [[0, 2, 1], [2, 1, 1]],
}
KEYS = dict(
    calendar="date_key",
    model="model_code",
    vehicle="vin",
    plant="plant_code",
    dealer="dealer_code",
    production="production_order_id vin",
    sales="invoice_id invoice_line_no",
)
ALIASES = dict(
    quantity="units_sold",
    gross_sales_amount="gross_amount",
    daily_capacity_units="daily_capacity",
)
TYPES = {}
for kind, names in {
    "int": "date_key day month quarter year week daily_capacity model_year units_produced first_pass_flag defect_count invoice_line_no units_sold schema_version",
    "decimal(18,2)": "standard_hours actual_hours rework_hours gross_amount discount_amount net_sales_amount",
    "date": "full_date invoice_date completion_date",
    "timestamp": "planned_start planned_completion actual_start actual_completion change_timestamp processed_at",
    "boolean": "is_deleted",
}.items():
    TYPES.update(dict.fromkeys(names.split(), kind))


def utc():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def digest(body):
    return hashlib.sha256(body).hexdigest()


@lru_cache(maxsize=1)
def contracts():
    import pkgutil

    return json.loads(
        pkgutil.get_data("etl", "sources.json")
        if not Path("config/sources.json").exists()
        else Path("config/sources.json").read_bytes()
    )


def schema(table):
    fields = {}
    for spec in contracts().values():
        if spec["table"] == table:
            for name in spec["headers"]:
                n = ALIASES.get(name, name)
                fields[n] = TYPES.get(n, "string")
    for n in "batch_id operation source_file change_timestamp processed_at is_deleted schema_version event_id".split():
        fields[n] = TYPES.get(n, "string")
    return fields


def key(table, record):
    return tuple(record[k] for k in KEYS[table].split())


def parse(body, spec, additions=()):
    reader = csv.DictReader(
        io.StringIO(body.decode("utf-8-sig"), newline=""), strict=True
    )
    if reader.fieldnames not in [spec["headers"], spec["headers"] + list(additions)]:
        raise ValueError("INCOMPATIBLE_SCHEMA")
    rows = list(reader)
    if any(None in r or None in r.values() for r in rows):
        raise ValueError("RAGGED_ROW")
    return rows


def batch_files(day):
    if day not in DAYS:
        raise ValueError("UNKNOWN_BATCH")
    return {n: s for n, s in contracts().items() if s["batch"] == day}


def verify(name, data, spec):
    records = parse(data, spec)
    if digest(data) != spec["sha256"] or len(records) != spec["rows"]:
        raise ValueError(f"Source drift in {name}")
    return records

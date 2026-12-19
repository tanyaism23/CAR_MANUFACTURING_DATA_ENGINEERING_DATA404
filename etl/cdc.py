"""Reference reducer for the bounded, immutable hackathon batches."""

import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

from etl.contracts import ALIASES, KEYS, TYPES, batch_files, digest, key, schema, utc


def require(value, reason):
    if not value:
        raise ValueError(reason)


def convert(name, value):
    v = value.strip()
    if not v:
        return None
    kind = TYPES.get(name)
    if kind == "int":
        number = int(v)
        require(-(2**31) <= number < 2**31, "INT_RANGE")
        return number
    if kind == "date":
        return date.fromisoformat(v)
    if kind == "timestamp":
        require("T" in v or " " in v, "MISSING_TIME")
        t = datetime.fromisoformat(v.replace("Z", "+00:00"))
        return t.astimezone(timezone.utc).replace(tzinfo=None) if t.tzinfo else t
    if kind == "decimal(18,2)":
        d = Decimal(v)
        require(
            d.is_finite() and abs(d) < 10**16 and d == d.quantize(Decimal(".01")),
            "BAD_DECIMAL",
        )
        return d.quantize(Decimal(".01"))
    return (
        v.upper()
        if name.endswith(("_code", "_id"))
        or name in ("vin", "operation", "currency", "status")
        else v
    )


def normalize(table, raw, day, name, stamp):
    r = {ALIASES.get(k, k): convert(ALIASES.get(k, k), v) for k, v in raw.items()}
    for k, v in r.items():
        if k not in ("actual_completion", "actual_hours"):
            require(v is not None, "NULL_" + k)
    if "vin" in r:
        require(re.fullmatch("[A-HJ-NPR-Z0-9]{17}", r["vin"]), "BAD_VIN")
    require(r.get("batch_id", day) == day, "BAD_BATCH")
    op = r.get("operation", "INSERT")
    require(op in ("INSERT", "UPDATE", "DELETE"), "BAD_OPERATION")
    if table == "sales":
        require(r["currency"] == "INR", "FX_REQUIRED")
        units, g, d, n = (
            r[k]
            for k in (
                "units_sold",
                "gross_amount",
                "discount_amount",
                "net_sales_amount",
            )
        )
        require(
            r["invoice_line_no"] > 0
            and units in (-1, 1)
            and g * units > 0
            and 0 <= d * units <= g * units
            and g - d == n,
            "BAD_AMOUNT",
        )
    elif table == "production":
        if "completion_date" in r:
            r["status"] = "COMPLETED"
            c, h, f = (
                r[k] for k in ("defect_count", "rework_hours", "first_pass_flag")
            )
            require(
                c >= 0
                and h >= 0
                and f in (0, 1)
                and (not f or c == h == 0)
                and (r["primary_defect_code"] == "NONE") == (c == 0),
                "BAD_INSPECTION",
            )
        else:
            r["completion_date"] = (
                r["actual_completion"].date() if r["actual_completion"] else None
            )
            require(
                r["planned_start"] <= r["planned_completion"]
                and r["standard_hours"] >= 0,
                "BAD_PLAN",
            )
        require(r["status"] in ("COMPLETED", "IN PROGRESS"), "BAD_STATUS")
        if r["status"] == "COMPLETED":
            require(
                r["units_produced"] == 1
                and r["completion_date"]
                and r["actual_hours"] is not None
                and r["actual_hours"] >= 0,
                "BAD_COMPLETION",
            )
        else:
            require(r["units_produced"] == 0 and not r["completion_date"], "BAD_WIP")
    elif table == "calendar":
        d = r["full_date"]
        require(
            (r["date_key"], r["day"], r["month"], r["quarter"], r["year"], r["week"])
            == (
                int(d.strftime("%Y%m%d")),
                d.day,
                d.month,
                (d.month - 1) // 3 + 1,
                d.year,
                d.isocalendar()[1],
            ),
            "BAD_CALENDAR",
        )
    elif table == "plant":
        require(r["daily_capacity"] > 0, "BAD_CAPACITY")
    event = digest(json.dumps(r, sort_keys=True, default=str).encode())
    r.update(
        batch_id=day,
        source_file=name,
        operation=op,
        is_deleted=op == "DELETE",
        processed_at=stamp,
        schema_version=1 if day == "DAY1" else 2,
        event_id=event,
    )
    # Snapshot has no source change time. A low watermark sorts it before CDC.
    r.setdefault("change_timestamp", datetime(1970, 1, 1))
    return r


def apply_event(state, table, r):
    k = key(table, r)
    prev = state[table].get(k)
    if prev:
        if r["event_id"] == prev["event_id"]:
            return "replayed"
        if r["change_timestamp"] < prev["change_timestamp"]:
            return "late"
        require(
            r["change_timestamp"] != prev["change_timestamp"], "CONFLICTING_VERSION"
        )
        if r["operation"] == "INSERT":
            require(
                prev["is_deleted"] or prev.get("status") == "IN PROGRESS",
                "DUPLICATE_KEY",
            )
        else:
            require(not prev["is_deleted"], "INACTIVE_KEY")
    else:
        require(r["operation"] == "INSERT", "MISSING_BASE")
    merged = {**dict.fromkeys(schema(table)), **(prev or {}), **r}
    if table == "production" and merged["completion_date"]:
        end = merged["actual_completion"]
        start = merged["actual_start"]
        if end and end.date() != merged["completion_date"]:
            merged["actual_completion"] = end = None
        require(
            not start
            or (
                start.date() <= merged["completion_date"] and (not end or start <= end)
            ),
            "REVERSED_TIME",
        )
    # Replace state only after replay, ordering, operation, and field checks pass.
    state[table][k] = merged
    return "applied"


def reduce_batch(state, day, files):
    stamp = utc()
    rejects = []
    counts = Counter()
    ops = defaultdict(Counter)
    missing = Counter()

    def reject(raw, name, why):
        rejects.append(
            dict(
                original=raw,
                source_file=name,
                batch_id=day,
                reason=str(why),
                processed_at=stamp,
            )
        )

    for name, s in sorted(
        batch_files(day).items(), key=lambda x: list(KEYS).index(x[1]["table"])
    ):
        table = s["table"]
        pending = []
        seen = set()
        for raw in files[name]:
            counts["source"] += 1
            try:
                r = normalize(table, raw, day, name, stamp)
                require(r["event_id"] not in seen, "DUPLICATE_EVENT")
                seen.add(r["event_id"])
                pending.append((r, raw))
            except (ValueError, InvalidOperation, OverflowError) as e:
                reject(raw, name, e)
        for r, raw in sorted(
            pending, key=lambda pair: (pair[0]["change_timestamp"], pair[0]["event_id"])
        ):
            try:
                result = apply_event(state, table, r)
                counts[result] += 1
                ops[table][r["operation"]] += 1
                for dim, col in [
                    ("vehicle", "vin"),
                    ("dealer", "dealer_code"),
                    ("plant", "plant_code"),
                    ("model", "model_code"),
                ]:
                    if dim != table and col in r and (r[col],) not in state[dim]:
                        missing[dim] += 1
                for col in ("actual_start", "completion_date", "invoice_date"):
                    if (
                        r.get(col)
                        and (int(r[col].strftime("%Y%m%d")),) not in state["calendar"]
                    ):
                        missing["calendar"] += 1
            except ValueError as e:
                reject(raw, name, e)
    return dict(
        batch=day,
        **counts,
        accepted=counts["source"] - len(rejects),
        rejected=len(rejects),
        duplicates=sum(x["reason"] == "DUPLICATE_EVENT" for x in rejects),
        operations={k: dict(v) for k, v in ops.items()},
        unknown_references=dict(missing),
        processed_at=stamp,
    ), rejects


def inspections(details):
    """One aggregate per order/VIN. Keep details separate for any future feed."""
    groups = defaultdict(Counter)
    for r in details:
        groups[key("production", r)][r["defect_code"]] += r["defect_count"]
    return {
        k: (
            sum(c.values()),
            min(c, key=lambda x: (-c[x], x)) if sum(c.values()) else "NONE",
        )
        for k, c in groups.items()
    }

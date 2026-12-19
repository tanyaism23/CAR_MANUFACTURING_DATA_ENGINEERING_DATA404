"""Offline release verification. DuckDB executes the portable subset of the Gold SQL."""

import argparse
import json
import time
from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb

from etl.cdc import reduce_batch, require
from etl.checks import empty, reconcile
from etl.contracts import ALIASES, DAYS, KEYS, TYPES, batch_files, verify
from etl.gold import local_star, sql


def read(day):
    return {
        n: verify(n, (Path("data") / day.lower() / n).read_bytes(), s)
        for n, s in batch_files(day).items()
    }


def profile(day, files):
    result = {}
    for n, rows in files.items():
        t = batch_files(day)[n]["table"]
        fields = {}
        for col in rows[0]:
            values = [r[col] for r in rows if r[col]]
            typ = TYPES.get(ALIASES.get(col, col), "string")
            summary = dict(
                type=typ,
                nulls=len(rows) - len(values),
                distinct=len(set(values)),
                values=sorted(set(values)),
            )
            if typ.startswith(("int", "decimal")) and values:
                nums = list(map(Decimal, values))
                summary.update(
                    min=min(nums),
                    max=max(nums),
                    mean=sum(nums) / len(nums),
                    total=sum(nums),
                )
            fields[col] = summary
        keys = KEYS[t].split()
        result[n] = dict(
            batch=day,
            table=t,
            rows=len(rows),
            keys=keys,
            duplicate_rows=len(rows) - len(set(tuple(r.values()) for r in rows)),
            repeated_keys=len(rows) - len(set(tuple(r[k] for k in keys) for r in rows)),
            columns=fields,
        )
    return result


def save(name, obj):
    Path("reports", name + ".json").write_text(
        json.dumps(obj, default=str, indent=2) + "\n"
    )


def demo(asof):
    Path("reports").mkdir(exist_ok=True)
    state = empty()
    reports = []
    profiles = {}
    db = duckdb.connect()
    for i, day in enumerate((*DAYS, "DAY3")):
        start = time.monotonic()
        files = read(day)
        profiles.update(profile(day, files))
        dq, rejects = reduce_batch(state, day, files)
        for name in files:
            profiles[name]["invalid"] = sum(r["source_file"] == name for r in rejects)
        report = reconcile(state, dq)
        report.update(mode="local", replay=i == 3)
        if report["status"] != "PASS":
            save("failed", dict(report=report, rejects=rejects))
            raise ValueError("Reconciliation failed")
        tables = local_star(state, db)
        data = db.execute(sql("kpi").format(asof=asof.isoformat()))
        kpi = dict(zip([c[0] for c in data.description], data.fetchone()))
        report.update(
            counts={t: len(r) for t, r in tables.items()},
            as_of=asof,
            kpi=kpi,
            duration_seconds=round(time.monotonic() - start, 4),
        )
        if i == 3:
            require(
                kpi == reports[-1]["kpi"] and not dq.get("applied"), "Replay failed"
            )
        print(
            day,
            "replay" if i == 3 else "load",
            report["status"],
            report["counts"],
            report["actual"]["revenue"],
        )
        reports.append(report)
    save("profile", profiles)
    save("reconciliation", reports)
    print(json.dumps(kpi, default=str, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--as-of", type=date.fromisoformat, default=date(2026, 12, 17))
    demo(p.parse_args().as_of)

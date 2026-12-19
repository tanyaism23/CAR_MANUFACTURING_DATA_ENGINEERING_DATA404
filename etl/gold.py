"""Single set of star transformations used in Spark and the local SQL regression harness."""

import pkgutil
import re

from etl.cdc import require
from etl.checks import active, money
from etl.contracts import schema

GRAIN = dict(
    dim_date="date_key",
    dim_vehicle="vehicle_key",
    dim_plant="plant_key",
    dim_dealer="dealer_key",
    dim_defect="defect_key",
    fact_production="production_order_id vin",
    fact_sales="invoice_id invoice_line_no",
)
FK = dict(
    vehicle_key="dim_vehicle",
    dealer_key="dim_dealer",
    plant_key="dim_plant",
    defect_key="dim_defect",
    start_date_key="dim_date",
    completion_date_key="dim_date",
    invoice_date_key="dim_date",
)


def sql(name):
    return pkgutil.get_data("warehouse", name + ".sql").decode("utf-8")


def star_queries():
    return dict(re.findall(r"^-- (\w+)\n(.*?)(?=^-- |\Z)", sql("star"), re.M | re.S))


def check_gold(state, tables):
    require(set(tables) == set(GRAIN), "STAR_CONTRACT")
    members = {}
    for name, grain in GRAIN.items():
        rows = tables[name]
        keys = [tuple(r[c] for c in grain.split()) for r in rows]
        require(
            len(keys) == len(set(keys)) and all(None not in k for k in keys),
            "DUPLICATE_" + name,
        )
        if name.startswith("dim_"):
            members[name] = {k[0] for k in keys}
            require((0 if name == "dim_date" else "0") in members[name], "NO_UNKNOWN")
        else:
            source = active(state, name[5:])
            require(
                {r["event_id"] for r in rows} == {r["event_id"] for r in source},
                "LINEAGE",
            )
            for row in rows:
                for k, dim in FK.items():
                    if k in row:
                        require(row[k] in members[dim], "BROKEN_" + k)
    require(
        money(tables["fact_sales"]) == money(active(state, "sales")),
        "FINANCIAL_MISMATCH",
    )


def local_star(state, db):
    for t, records in state.items():
        types = schema(t)
        ddl = ",".join(f'"{n}" {v}' for n, v in types.items())
        db.execute(f"CREATE OR REPLACE TABLE src_{t} ({ddl})")
        db.executemany(
            f"INSERT INTO src_{t} VALUES ({','.join('?' for _ in types)})",
            [[row[k] for k in types] for row in records.values()],
        )
    tables = {}
    for t, query in star_queries().items():
        query = re.sub(r"sha2\(([^,]+),256\)", r"sha256(\1)", query).replace(
            "unix_timestamp(", "epoch("
        )
        db.execute(f"CREATE OR REPLACE TABLE {t} AS {query}")
        cur = db.execute(f"SELECT * FROM {t}")
        tables[t] = [
            dict(zip([c[0] for c in cur.description], row)) for row in cur.fetchall()
        ]
    check_gold(state, tables)
    return tables


def spark_star(spark):
    from etl.bronze_to_silver import collect_utc

    result = {}
    for name, query in star_queries().items():
        df = spark.sql(query).cache()
        df.createOrReplaceTempView(name)
        result[name] = collect_utc(df)
    return result

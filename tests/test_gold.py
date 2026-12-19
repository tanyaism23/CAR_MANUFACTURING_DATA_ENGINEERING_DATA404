from decimal import Decimal

import duckdb
import pytest

from etl.bronze_to_silver import spark_records
from etl.contracts import DAYS, EXPECTED, schema
from etl.gold import GRAIN, check_gold, local_star, spark_star, sql
from etl.redshift import transaction
from tests.test_pipeline import load, operations


def metrics(db):
    cursor = db.execute(sql("kpi").format(asof="2026-12-17"))
    return dict(zip([c[0] for c in cursor.description], cursor.fetchone()))


@pytest.mark.parametrize("number", [1, 2, 3])
def test_star(number):
    db = duckdb.connect()
    state = load(number)
    tables = local_star(state, db)
    values = metrics(db)
    assert (values["volume"], values["units_sold"], values["revenue"]) == EXPECTED[
        DAYS[number - 1]
    ]
    assert set(tables) == set(GRAIN)
    assert values["timed_orders"] == [18, 18, 17][number - 1]
    assert values["inspected"] == [0, 3, 4][number - 1]
    if number == 1:
        assert values["inspected_fpy_pct"] is None
    if number == 3:
        assert (
            values["inspected_fpy_pct"] == 25
            and values["inspected_defects_per_100"] == 125
        )
        assert (
            values["inspected_rework_hours"] == 1.875
            and values["aging_proxy_days"] == 61.25
        )
        assert values["asp"] == 1470600 and values["lead_days"] == pytest.approx(
            145 / 15
        )
        assert values["discount"] == 691000 and values["gross"] == 22750000
        assert values["manufacturing_hours"] == pytest.approx(325.4 / 19)
        assert values["discount_pct"] == pytest.approx(100 * 691000 / 22750000)
    assert len(transaction(tables, DAYS[number - 1], operations(DAYS[number - 1]))) < 40
    tables["fact_sales"][0]["net_sales_amount"] += Decimal(".01")
    with pytest.raises(ValueError, match="FINANCIAL"):
        check_gold(state, tables)


def test_backfill():
    state = load()
    db = duckdb.connect()
    original = local_star(state, db)
    dealer = state["dealer"].pop(("DL02",))
    late = local_star(state, db)
    assert any(r["dealer_key"] == "0" for r in late["fact_sales"])
    state["dealer"][("DL02",)] = dealer
    assert sorted(local_star(state, db)["fact_sales"], key=str) == sorted(
        original["fact_sales"], key=str
    )
    original["fact_production"].append(original["fact_production"][0])
    with pytest.raises(ValueError, match="DUPLICATE"):
        check_gold(state, original)


def test_returns():
    state = load()
    db = duckdb.connect()
    local_star(state, db)
    db.execute("""INSERT INTO fact_sales SELECT * REPLACE ('REV' AS invoice_id,
        -units_sold AS units_sold,-gross_amount AS gross_amount,-discount_amount AS discount_amount,
        -net_sales_amount AS net_sales_amount,DATE '2026-12-01' AS invoice_date)
        FROM fact_sales WHERE invoice_id='INV00001'""")
    values = metrics(db)
    assert (
        values["unsold_proxy"] == 5
        and values["asp"] == 1470600
        and values["units_sold"] == 14
    )


def test_spark():
    from pyspark.sql import SparkSession

    spark = (
        SparkSession.builder.master("local[2]")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", "2")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )
    try:
        state = load()
        for t, records in state.items():
            ddl = ",".join(f"`{k}` {v}" for k, v in schema(t).items())
            spark_records(spark, list(records.values()), ddl).createOrReplaceTempView(
                "src_" + t
            )
        tables = spark_star(spark)
        check_gold(state, tables)
        local = local_star(state, duckdb.connect())
        for name, rows in tables.items():

            def normalize(rows):
                return sorted([tuple(str(v) for k, v in r.items()) for r in rows])

            assert normalize(rows) == normalize(local[name])
    finally:
        spark.stop()

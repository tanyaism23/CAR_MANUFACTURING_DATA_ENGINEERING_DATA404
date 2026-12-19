"""Standalone, offline demo evidence. No AWS credentials or dependencies in the HTML."""

import json
from pathlib import Path

import duckdb

from etl.cdc import reduce_batch
from etl.checks import empty
from etl.gold import local_star
from scripts.demo import read


def render():
    reports = json.loads(Path("reports/reconciliation.json").read_text())
    state = empty()
    db = duckdb.connect()
    for r in reports:
        reduce_batch(state, r["batch"], read(r["batch"]))
        local_star(state, db)
        r["plants"] = (
            db.execute("""SELECT plant_name,sum(units_produced) FROM fact_production
           JOIN dim_plant USING (plant_key) GROUP BY 1 ORDER BY 2 DESC,1""").fetchall()
        )
        r["dealers"] = (
            db.execute("""SELECT dealer_name,sum(net_sales_amount) FROM fact_sales
           JOIN dim_dealer USING (dealer_key) GROUP BY 1 ORDER BY 2 DESC,1""").fetchall()
        )
    html = Path("analytics/scorecard.html").read_text(encoding="utf-8")
    Path("reports/AutoPulse360.html").write_text(
        html.replace(
            "__RELEASE__", json.dumps(reports, default=str).replace("<", "\\u003c")
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    render()

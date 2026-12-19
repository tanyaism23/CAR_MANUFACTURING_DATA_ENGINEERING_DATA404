"""Redshift Data API. Small batch fits one atomic transaction with session-local staging."""

import time
from decimal import Decimal

import boto3

from etl.cdc import require
from etl.contracts import EXPECTED, OPS
from etl.gold import GRAIN, sql


def literal(x):
    if x is None:
        return "NULL"
    if isinstance(x, (int, Decimal)):
        return str(x)
    return "'" + str(x).replace("'", "''") + "'"


def transaction(tables, day, operations):
    statements = []
    failures = []
    for table, grain in GRAIN.items():
        target = "gold." + table
        stage = "stage_" + table
        rows = tables[table]
        cols = list(rows[0])
        values = ",".join(
            "(" + ",".join(literal(r[c]) for c in cols) + ")" for r in rows
        )
        fields = ",".join('"' + c + '"' for c in cols)
        keys = grain.split()
        join = " AND ".join(f"{table}.{k}=changed.{k}" for k in keys)
        statements.extend(
            [
                f"CREATE TEMP TABLE {stage} (LIKE {target})",
                f"INSERT INTO {stage} ({fields}) VALUES {values}",
                f"DELETE FROM {target} USING (SELECT * FROM {target} EXCEPT SELECT * FROM {stage}) changed WHERE {join}",
                f"INSERT INTO {target} SELECT * FROM {stage} EXCEPT SELECT * FROM {target}",
            ]
        )
        failures.extend(
            [
                f"(SELECT count(*) FROM {target})<>{len(rows)}",
                f"EXISTS(SELECT * FROM {stage} EXCEPT SELECT * FROM {target})",
            ]
        )
    p, s, net = EXPECTED[day]
    failures.extend(
        [
            f"(SELECT count(*) FROM gold.fact_production)<>{p}",
            f"(SELECT count(*) FROM gold.fact_sales)<>{s}",
            f"(SELECT sum(net_sales_amount) FROM gold.fact_sales)<>{net}",
        ]
    )
    # Division by zero aborts the Redshift transaction before commit if any assertion fails.
    statements.append(
        "SELECT 1 / CASE WHEN "
        + " OR ".join(failures)
        + " THEN 0 ELSE 1 END AS reconciled"
    )
    statements.append(f"DELETE FROM ops.batch_audit WHERE batch_id='{day}'")
    for i, source in enumerate(("production", "sales")):
        counts = [
            operations[source].get(op, 0) for op in ("INSERT", "UPDATE", "DELETE")
        ]
        require(counts == OPS[day][i], "CDC mismatch")
        statements.append(
            f"INSERT INTO ops.batch_audit SELECT '{day}','{source}',{','.join(map(str, counts))},0,'PASS',(SELECT count(*) FROM gold.fact_production),count(*),sum(net_sales_amount),GETDATE() FROM gold.fact_sales"
        )
    require(
        len(statements) <= 40 and sum(len(x.encode()) for x in statements) < 95000,
        "Use COPY for larger batches",
    )
    return statements


def execute(warehouse, secret, queries):
    api = boto3.client("redshift-data")
    args = dict(WorkgroupName=warehouse, SecretArn=secret, Database="autopulse")
    batch = isinstance(queries, list)
    result = (
        api.batch_execute_statement(**args, Sqls=queries)
        if batch
        else api.execute_statement(**args, Sql=queries)
    )
    q = result["Id"]
    for _ in range(80):
        response = api.describe_statement(Id=q)
        if response["Status"] == "FINISHED":
            return q if batch else api.get_statement_result(Id=q)["Records"]
        if response["Status"] in ("FAILED", "ABORTED"):
            raise ValueError("Redshift query failed: " + q)
        time.sleep(2)
    raise TimeoutError(q)


def publish(warehouse, secret, tables, day, operations):
    ddl = [x.strip() for x in sql("create").split(";") if x.strip()]
    execute(warehouse, secret, ddl)
    return execute(warehouse, secret, transaction(tables, day, operations))


def verify_live(warehouse, secret, day):
    rows = execute(
        warehouse,
        secret,
        """SELECT (SELECT COUNT(*) FROM gold.fact_production),COUNT(*),
                 SUM(net_sales_amount),(SELECT count(*) FROM information_schema.tables
                 WHERE table_schema='gold' AND table_type='BASE TABLE') FROM gold.fact_sales""",
    )
    numbers = [Decimal(str(next(iter(field.values())))) for field in rows[0]]
    require(tuple(numbers) == EXPECTED[day] + (7,), "ReconciliationFailure")
    return list(map(str, numbers))

import io
import json
from datetime import date
from pathlib import Path

import pytest
from botocore.exceptions import ClientError
from botocore.session import get_session
from botocore.validate import validate_parameters

from analytics.quicksight_setup import SHEETS, definition, physical
from ingestion.upload_to_s3 import upload, validate


class Storage:
    def __init__(self):
        self.objects = {}

    def put_object(self, Key, Body, IfNoneMatch, **kwargs):
        assert IfNoneMatch == "*"
        if Key in self.objects:
            raise ClientError(
                {
                    "ResponseMetadata": {"HTTPStatusCode": 412},
                    "Error": {"Code": "PreconditionFailed"},
                },
                "PutObject",
            )
        self.objects[Key] = Body

    def get_object(self, Key, **kwargs):
        return dict(Body=io.BytesIO(self.objects[Key]))


def test_immutable_retry():
    s3 = Storage()
    upload(s3, "lake", "DAY1")
    upload(s3, "lake", "DAY1")
    assert len(s3.objects) == 8
    key = next(iter(s3.objects))
    s3.objects[key] += b"x"
    with pytest.raises(ValueError):
        upload(s3, "lake", "DAY1")
    with pytest.raises(ValueError):
        validate(s3, "lake", "DAY1")


def test_quicksight():
    model = get_session().get_service_model("quicksight")
    body = definition({n: "${" + n + "}" for n in SHEETS})
    assert body == json.loads(Path("analytics/dashboard_definition.json").read_text())
    validate_parameters(body, model.shape_for("DashboardVersionDefinition"))
    for n in SHEETS:
        validate_parameters(
            physical(n, "source", date(2026, 12, 17))["data"],
            model.shape_for("PhysicalTable"),
        )


def test_gate():
    from scripts.workflow import definition

    states = definition()["States"]
    for name in ("Initialize", "Silver", "Gold", "VerifySilver", "Commit", "Publish"):
        assert states[name]["Catch"][0]["Next"] == "RecordFailure"
    assert (
        states["Commit"]["Next"] == "Publish"
        and states["RecordFailure"]["Next"] == "Failed"
    )
    assert states["Replay"]["Choices"][0]["Next"] == "VerifySilver"


def test_atomic_replacement():
    import duckdb

    from etl.gold import local_star, sql
    from etl.redshift import transaction
    from tests.test_pipeline import load, operations

    db = duckdb.connect()
    db.execute(sql("create"))
    db.execute("CREATE MACRO getdate() AS current_timestamp")
    for i in [1, 2, 3, 3]:
        tables = local_star(load(i), db)
        db.execute("BEGIN")
        try:
            for stmt in transaction(tables, "DAY" + str(i), operations("DAY" + str(i))):
                if stmt.startswith("CREATE TEMP TABLE"):
                    # DuckDB has no LIKE in CREATE TABLE.
                    stmt = stmt.replace("(LIKE ", "AS SELECT * FROM ").replace(
                        ")", " LIMIT 0"
                    )
                db.execute(stmt)
            for table in tables:
                assert db.execute(f"SELECT COUNT(*) FROM gold.{table}").fetchone() == (
                    len(tables[table]),
                )
                db.execute("DROP TABLE stage_" + table)
            db.execute("COMMIT")
        except Exception:
            db.execute("ROLLBACK")
            raise
    assert db.execute("SELECT COUNT(*) FROM ops.batch_audit").fetchone() == (6,)

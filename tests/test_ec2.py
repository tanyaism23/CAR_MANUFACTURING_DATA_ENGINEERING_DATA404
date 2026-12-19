from scripts.workflow import definition
from etl.gold import sql
from tests.test_pipeline import load
from etl.gold import local_star
import duckdb
import json
from pathlib import Path

def test_cloud_gate():
    graph=definition(True)
    assert graph==json.loads(Path("orchestration/ec2.asl.json").read_text())
    states=graph["States"]
    assert states["Initialize"]["Next"]=="RunSpark"
    assert states["Completed"]["Default"]=="WaitForSpark"
    assert states["CheckSpark"]["Catch"][0]["Next"]=="RecordFailure"
    assert states["VerifySilver"]["Next"]=="Commit"

def test_athena_kpi_equivalence():
    db=duckdb.connect()
    for day in (1,2,3):
        local_star(load(day),db)
        def result(file):
            return db.execute(sql(file).format(asof="2026-12-17")).fetchone()
        assert result("athena")==result("kpi")

import copy
import json
from pathlib import Path

import pytest

from etl.cdc import inspections, normalize, reduce_batch
from etl.checks import empty, reconcile, snapshot
from etl.contracts import DAYS, EXPECTED, batch_files, parse, utc, verify
from orchestration.batch_controller import authorize
from scripts.workflow import definition


def files(day):
    return {
        n: verify(n, (Path("data") / day.lower() / n).read_bytes(), s)
        for n, s in batch_files(day).items()
    }


def load(n=3):
    state = empty()
    for d in DAYS[:n]:
        dq, bad = reduce_batch(state, d, files(d))
        assert not bad and reconcile(state, dq)["status"] == "PASS"
    return state


def test_source():
    assert [len(files(d)) for d in DAYS] == [7, 2, 2]
    assert [sum(map(len, files(d).values())) for d in DAYS] == [137, 7, 7]


def test_cdc():
    state = empty()
    for day in DAYS:
        dq, bad = reduce_batch(state, day, files(day))
        assert not bad and reconcile(state, dq)["status"] == "PASS"
        snap = snapshot(state)
        assert (snap["production"], snap["sales"], snap["revenue"]) == EXPECTED[day]
        assert sum(
            x["status"] == "IN PROGRESS" for x in state["production"].values()
        ) == (2 if day == "DAY1" else 0)
    before = copy.deepcopy(state)
    dq, bad = reduce_batch(state, "DAY3", files("DAY3"))
    assert state == before and dq["replayed"] == 7 and not bad
    dq, bad = reduce_batch(state, "DAY2", files("DAY2"))
    assert state == before and dq["late"] == 2
    assert snap["deleted"]["sales"] == 2 and snap["deleted"]["production"] == 1


def test_inspections():
    state = load()
    assert (
        sum(
            r["defect_count"] is not None
            for r in state["production"].values()
            if not r["is_deleted"]
        )
        == 4
    )
    rows = [
        dict(production_order_id="X", vin="V", defect_code=c, defect_count=n)
        for c, n in [("B", 2), ("A", 2)]
    ]
    assert inspections(rows) == {("X", "V"): (4, "A")}


def test_quarantine():
    data = files("DAY1")
    data["dealer_sales.csv"].append(data["dealer_sales.csv"][0])
    data["production_orders_cdc.csv"][0]["actual_start"] = "2026-13-10"
    state = empty()
    dq, bad = reduce_batch(state, "DAY1", data)
    assert len(bad) == 2 and dq["duplicates"] == 1
    assert reconcile(state, dq)["status"] == "FAIL"


def test_validation():
    row = files("DAY1")["dealer_sales.csv"][0]

    def clean(**fields):
        return normalize("sales", {**row, **fields}, "DAY1", "sales.csv", utc())

    assert clean(vin=" " + row["vin"].lower())["vin"] == row["vin"]
    for fields in [
        dict(vin=""),
        dict(vin="I" * 17),
        dict(invoice_id=""),
        dict(quantity="0"),
        dict(currency="USD"),
        dict(discount_amount="-2"),
        dict(net_sales_amount="1"),
        dict(invoice_date="2026-02-30"),
    ]:
        with pytest.raises(ValueError):
            clean(**fields)
    assert (
        clean(
            quantity="-1",
            gross_sales_amount="-100",
            discount_amount="-10",
            net_sales_amount="-90",
        )["units_sold"]
        == -1
    )


def test_schema():
    spec = dict(headers=["id"])
    with pytest.raises(ValueError):
        parse(b"id,x\n1,b", spec)
    assert parse(b"id,x\n1,b", spec, ["x"]) == [dict(id="1", x="b")]


def test_lock():
    assert not authorize({"index": -1}, "DAY1", "a")
    assert authorize({"index": 2}, "DAY3", "a")
    with pytest.raises(ValueError):
        authorize({"index": -1}, "DAY2", "a")
    with pytest.raises(ValueError):
        authorize({"index": 1, "owner": "a"}, "DAY3", "b")
    assert definition() == json.loads(
        Path("orchestration/state_machine.asl.json").read_text()
    )


def operations(day):
    state = load(DAYS.index(day))
    dq, bad = reduce_batch(state, day, files(day))
    assert not bad
    return dq["operations"]

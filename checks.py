from collections import defaultdict

from etl.cdc import require
from etl.contracts import EXPECTED, KEYS, OPS


def empty():
    return {t: {} for t in KEYS}


def active(state, table):
    return [
        r
        for r in state[table].values()
        if not r["is_deleted"] and r.get("status") != "IN PROGRESS"
    ]


def money(rows):
    totals = defaultdict(lambda: [0, 0, 0, 0])
    for r in rows:
        g = totals[str(r["invoice_date"]) + "/" + r["currency"]]
        g[0] += 1
        for i, n in enumerate(
            ("gross_amount", "discount_amount", "net_sales_amount"), 1
        ):
            g[i] += int(r[n] * 100)
    return dict(sorted(totals.items()))


def snapshot(state):
    p, s = active(state, "production"), active(state, "sales")
    return dict(
        production=len(p),
        sales=len(s),
        revenue=sum(x["net_sales_amount"] for x in s),
        by_date_currency_cents=money(s),
        silver_counts={t: len(x) for t, x in state.items()},
        deleted={t: sum(x["is_deleted"] for x in v.values()) for t, v in state.items()},
    )


def reconcile(state, dq):
    day = dq["batch"]
    actual = snapshot(state)
    ops = [
        [dq["operations"][t].get(o, 0) for o in ("INSERT", "UPDATE", "DELETE")]
        for t in ("production", "sales")
    ]
    diff = []
    if tuple(actual[k] for k in ("production", "sales", "revenue")) != EXPECTED[day]:
        diff.append("active totals")
    if ops != OPS[day]:
        diff.append("operation counts")
    if (
        dq["source"] != (137 if day == "DAY1" else 7)
        or dq["accepted"] != dq["source"]
        or dq["rejected"]
    ):
        diff.append("source accounting")
    return dict(
        **dq,
        actual=actual,
        expected=EXPECTED[day],
        expected_operations=OPS[day],
        discrepancies=diff,
        status="FAIL" if diff else "PASS",
    )


def compare(left, right):
    for table in KEYS:
        require(len(left[table]) == len(right[table]), "COUNT_" + table)
        for k, v in left[table].items():
            other = right[table][k]
            require(
                all(other[n] == x for n, x in v.items() if n != "processed_at"),
                "CONTENT_" + table,
            )

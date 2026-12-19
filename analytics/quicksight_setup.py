"""Render and provision three SPICE datasets and a private dashboard for a registered owner."""

import argparse
import json
import time
from datetime import date
from pathlib import Path

import boto3

ROOT = Path(__file__).parent
SHEETS = {
    "manufacturing": (
        "Manufacturing and quality",
        ["plant", "model", "completed"],
        [
            ("units", "Completed vehicles", "SUM"),
            ("work_hours", "Work hours per vehicle", "AVERAGE"),
            ("cycle_hours", "Elapsed hours • timed only", "AVERAGE"),
            ("aging", "Unsold aging proxy • days", "AVERAGE"),
            ("coverage", "Inspection coverage %", "AVERAGE"),
            ("first_pass", "Inspected • first pass %", "AVERAGE"),
            ("defects", "Inspected • defects per 100", "AVERAGE"),
            ("rework_hours", "Inspected • rework hours per vehicle", "AVERAGE"),
        ],
        [("plant", "units"), ("model", "units")],
    ),
    "sales": (
        "Sales and revenue · INR",
        ["region", "dealer", "model", "invoiced"],
        [
            ("units", "Net vehicles sold", "SUM"),
            ("revenue", "Net revenue • INR", "SUM"),
            ("gross", "Gross • INR", "SUM"),
            ("discount", "Discounts • INR", "SUM"),
            ("positive_sale", "Average selling price • INR", "AVERAGE"),
            ("lead_days", "Completion to sale • days", "AVERAGE"),
            (
                "rate",
                "Discount rate %",
                "100 * sum({discount}) / nullIf(sum({gross}),0)",
            ),
        ],
        [("dealer", "units"), ("region", "revenue"), ("model", "units")],
    ),
    "audit": (
        "Pipeline audit · approved batches",
        ["batch_id", "source_name", "reconciliation", "approved", "freshness"],
        [
            (
                n,
                n.title(),
                "SUM" if n not in ["production", "sales", "revenue"] else "MAX",
            )
            for n in [
                "inserted",
                "updated",
                "deleted",
                "quarantined",
                "production",
                "sales",
                "revenue",
            ]
        ],
        [],
    ),
}


def physical(sheet, source, asof):
    _, dims, metrics, _ = SHEETS[sheet]
    cols = [dict(Name=n, Type="STRING") for n in dims] + [
        dict(Name=n, Type="DECIMAL") for n, _, _ in metrics if n != "rate"
    ]
    query = (ROOT / (sheet + ".sql")).read_text().format(asof=asof.isoformat())
    return {
        "data": {
            "CustomSql": dict(
                DataSourceArn=source, Name=sheet, SqlQuery=query, Columns=cols
            )
        }
    }


def definition(arns):
    sheets = []
    groups = []
    for sheet, (name, dims, metrics, bars) in SHEETS.items():
        visuals = []
        grid = []
        controls = []

        def col(n):
            return dict(DataSetIdentifier=sheet, ColumnName=n)

        def place(id, x, y, w, h, kind="VISUAL"):
            grid.append(
                dict(
                    ElementId=id,
                    ElementType=kind,
                    ColumnIndex=x,
                    RowIndex=y,
                    ColumnSpan=w,
                    RowSpan=h,
                )
            )

        def dimension(n):
            return {
                "CategoricalDimensionField": dict(
                    FieldId=sheet + "-" + n, Column=col(n)
                )
            }

        def measure(n, agg):
            if agg not in ["AVERAGE", "SUM", "MAX"]:
                return {
                    "CalculatedMeasureField": dict(
                        FieldId=sheet + "-" + n, Expression=agg
                    )
                }
            return {
                "NumericalMeasureField": dict(
                    FieldId=sheet + "-" + n,
                    Column=col(n),
                    AggregationFunction={"SimpleNumericalAggregation": agg},
                )
            }

        def add(id, kind, title, wells, **options):
            visuals.append(
                {
                    kind: dict(
                        VisualId=id,
                        Title={
                            "Visibility": "VISIBLE",
                            "FormatText": {"PlainText": title},
                        },
                        ChartConfiguration=dict(FieldWells=wells, **options),
                    )
                }
            )

        filters = dims[:2] if sheet == "audit" else dims
        for i, n in enumerate(filters):
            fid = sheet + "-filter-" + n
            groups.append(
                dict(
                    FilterGroupId="group-" + fid,
                    Status="ENABLED",
                    CrossDataset="SINGLE_DATASET",
                    ScopeConfiguration={
                        "SelectedSheets": {
                            "SheetVisualScopingConfigurations": [
                                dict(SheetId=sheet, Scope="ALL_VISUALS")
                            ]
                        }
                    },
                    Filters=[
                        {
                            "CategoryFilter": dict(
                                FilterId=fid,
                                Column=col(n),
                                Configuration={
                                    "FilterListConfiguration": dict(
                                        MatchOperator="CONTAINS",
                                        SelectAllOptions="FILTER_ALL_VALUES",
                                        NullOption="ALL_VALUES",
                                    )
                                },
                            )
                        }
                    ],
                )
            )
            controls.append(
                {
                    "Dropdown": dict(
                        FilterControlId="ctrl-" + fid,
                        SourceFilterId=fid,
                        Title=n.replace("_", " ").title(),
                        Type="MULTI_SELECT",
                    )
                }
            )
            w = 36 // len(filters)
            place("ctrl-" + fid, i * w, 0, w, 3, "FILTER_CONTROL")
        if sheet == "audit":
            add(
                "ledger",
                "TableVisual",
                "Approved results by batch and source",
                {
                    "TableAggregatedFieldWells": dict(
                        GroupBy=[dimension(n) for n in dims],
                        Values=[measure(n, a) for n, _, a in metrics],
                    )
                },
            )
            place("ledger", 0, 3, 36, 14)
        else:
            for i, (n, label, agg) in enumerate(metrics):
                id = sheet + "-card-" + n
                add(id, "KPIVisual", label, {"Values": [measure(n, agg)]})
                place(id, i % 4 * 9, 3 + i // 4 * 6, 9, 6)
            for i, (dim, n) in enumerate(bars):
                id = sheet + "-chart-" + dim
                add(
                    id,
                    "BarChartVisual",
                    n.title() + " by " + dim,
                    {
                        "BarChartAggregatedFieldWells": dict(
                            Category=[dimension(dim)], Values=[measure(n, "SUM")]
                        )
                    },
                    Orientation="HORIZONTAL",
                )
                w = 36 // len(bars)
                place(id, i * w, 15, w, 13)
        sheets.append(
            dict(
                SheetId=sheet,
                Name=name,
                Visuals=visuals,
                FilterControls=controls,
                Layouts=[{"Configuration": {"GridLayout": {"Elements": grid}}}],
            )
        )
    return dict(
        DataSetIdentifierDeclarations=[
            dict(Identifier=n, DataSetArn=arns[n]) for n in SHEETS
        ],
        Sheets=sheets,
        FilterGroups=groups,
    )


def deploy(args):
    account = boto3.client("sts").get_caller_identity()["Account"]
    qs = boto3.client("quicksight")
    qs.describe_account_subscription(AwsAccountId=account)
    arns = {}
    for sheet in SHEETS:
        id = args.name + "-" + sheet
        kwargs = dict(
            AwsAccountId=account,
            DataSetId=id,
            Name=id,
            ImportMode="SPICE",
            PhysicalTableMap=physical(sheet, args.source, args.as_of),
        )
        try:
            result = qs.create_data_set(**kwargs)
        except qs.exceptions.ResourceExistsException:
            result = qs.update_data_set(**kwargs)
        arns[sheet] = result["Arn"]
        for _ in range(120):
            status = qs.describe_ingestion(
                AwsAccountId=account, DataSetId=id, IngestionId=result["IngestionId"]
            )["Ingestion"]["IngestionStatus"]
            if status == "COMPLETED":
                break
            if status in ("FAILED", "CANCELLED"):
                raise RuntimeError(id + " " + status)
            time.sleep(5)
        else:
            raise TimeoutError(id)
    dashboard = dict(
        AwsAccountId=account,
        DashboardId=args.name,
        Name="ABC Motors | AutoPulse360",
        Definition=definition(arns),
    )
    try:
        result = qs.create_dashboard(
            **dashboard,
            Permissions=[
                dict(
                    Principal=args.owner,
                    Actions=[
                        "quicksight:DescribeDashboard",
                        "quicksight:ListDashboardVersions",
                        "quicksight:QueryDashboard",
                    ],
                )
            ],
        )
    except qs.exceptions.ResourceExistsException:
        result = qs.update_dashboard(**dashboard)
    version = int(result["VersionArn"].split("/")[-1])
    for _ in range(90):
        status = qs.describe_dashboard(
            AwsAccountId=account, DashboardId=args.name, VersionNumber=version
        )["Dashboard"]["Version"]["Status"]
        if status.endswith("SUCCESSFUL"):
            qs.update_dashboard_published_version(
                AwsAccountId=account, DashboardId=args.name, VersionNumber=version
            )
            print(result["Arn"], json.dumps([args.name + "-" + n for n in SHEETS]))
            return
        if status.endswith("FAILED"):
            raise RuntimeError(status)
        time.sleep(3)
    raise TimeoutError(args.name)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "--source", help="Existing read-only private Redshift data source ARN"
    )
    p.add_argument("--owner", help="Registered QuickSight user ARN")
    p.add_argument("--name", default="autopulse360-demo")
    p.add_argument("--as-of", type=date.fromisoformat, default=date(2026, 12, 17))
    p.add_argument("--publish", action="store_true")
    args = p.parse_args()
    if args.publish:
        if not (args.source and args.owner):
            p.error("Supply --source and --owner")
        deploy(args)
    else:
        (ROOT / "dashboard_definition.json").write_text(
            json.dumps(definition({n: "${" + n + "}" for n in SHEETS}), indent=2) + "\n"
        )

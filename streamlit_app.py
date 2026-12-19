"""Private Streamlit dashboard, direct Athena reads gated by the EC2 checkpoint."""
import json,os,time
from datetime import date
import boto3
import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="AutoPulse360 | ABC Motors",layout="wide")
st.markdown("""<style>.block-container{padding-top:2.4rem;max-width:1500px}
[data-testid=stMetric]{border:1px solid #d9e4ec;border-radius:14px;padding:15px;background:#f7fafc;color:#112f49}
[data-testid=stMetricValue]{font-size:1.65rem}h1,h2,h3{letter-spacing:-.03em}
</style>""",unsafe_allow_html=True)
st.caption("ABC MOTORS    /    TEAM DATA404                                      •    SYDNEY")
st.title("AutoPulse360")
s3=boto3.client("s3")
bucket=os.environ["BUCKET"]

def read(key):
    return json.loads(s3.get_object(Bucket=bucket,Key=key)["Body"].read())

@st.cache_data(ttl=90,show_spinner=False)
def fetch(run):
    api=boto3.client("athena")
    def query(q):
        id=api.start_query_execution(QueryString=q,QueryExecutionContext={"Database":os.environ["GOLD"]},WorkGroup=os.environ["WG"])["QueryExecutionId"]
        for _ in range(60):
            state=api.get_query_execution(QueryExecutionId=id)["QueryExecution"]["Status"]["State"]
            if state=="SUCCEEDED": break
            if state in ("FAILED","CANCELLED"): raise RuntimeError(id)
            time.sleep(1)
        else: raise TimeoutError(id)
        pages=api.get_paginator("get_query_results").paginate(QueryExecutionId=id)
        rows=[[v.get("VarCharValue") for v in row["Data"]] for page in pages for row in page["ResultSet"]["Rows"]]
        return pd.DataFrame(rows[1:],columns=rows[0])
    p=query("""SELECT p.*,v.model_name,l.plant_name,f.defect_code,d.full_date AS completed
    FROM fact_production p JOIN dim_vehicle v ON p.vehicle_key=v.vehicle_key
    JOIN dim_plant l ON p.plant_key=l.plant_key JOIN dim_defect f ON p.defect_key=f.defect_key
    JOIN dim_date d ON d.date_key=p.completion_date_key""")
    s=query("""SELECT s.*,v.model_name,r.dealer_name,r.region FROM fact_sales s
    JOIN dim_vehicle v ON s.vehicle_key=v.vehicle_key JOIN dim_dealer r ON s.dealer_key=r.dealer_key""")
    for frame,names in [(p,"units_produced actual_hours cycle_hours rework_hours defect_count first_pass_flag"),(s,"units_sold gross_amount discount_amount net_sales_amount")]:
        for n in names.split():
            frame[n]=pd.to_numeric(frame[n])
    p["completed"]=pd.to_datetime(p.completed)
    s["invoice_date"]=pd.to_datetime(s.invoice_date)
    return p,s,read(f"audit/{run}/pass.json")

if st.sidebar.button("Refresh from Athena"):
    fetch.clear()
try:
    checkpoint=read("checkpoints/ec2.json")
    if checkpoint.get("owner") or checkpoint.get("dirty") or not checkpoint.get("finished"):
        st.info("Batch verification in progress. Refresh once the batch passes.")
        st.stop()
    with st.spinner("Reading approved Iceberg tables from Athena…"):
        p,s,audit=fetch(checkpoint["finished"])
    if checkpoint!=read("checkpoints/ec2.json"):
        st.warning("The batch changed. Refresh to view the latest results.")
        st.stop()
except Exception as err:
    st.error("The approved batch is unavailable. Check the pipeline and Athena query history.")
    print(type(err).__name__,str(err)[:300],flush=True)
    st.stop()
st.caption(f"{audit['batch']}  ·  {audit['status']}  ·  Athena engine v3  ·  All amounts in INR")
asof=pd.Timestamp(st.sidebar.date_input("Report through",date(2026,12,17)))
p=p[p.completed<=asof]
s=s[s.invoice_date<=asof]
def select(label,series):
    return st.sidebar.multiselect(label,sorted(series.dropna().unique()))
model=select("Model",pd.concat([p.model_name,s.model_name]))
if model:
    p=p[p.model_name.isin(model)]
    s=s[s.model_name.isin(model)]
all_sales=s.copy()
all_production=p.copy()
plants=select("Plant · production",p.plant_name)
if plants: p=p[p.plant_name.isin(plants)]
for key,label in [("region","Region"),("dealer_name","Dealer")]:
    selected=select(label+" · sales",s[key])
    if selected:s=s[s[key].isin(selected)]
def fmt(x,suffix=""):
    return "—" if pd.isna(x) else f"{x:,.2f}"+suffix
def ratio(x,y):
    return x/y if y else None
def cards(items):
    for col,(label,value) in zip(st.columns(len(items)),items):
        col.metric(label,value)
def chart(frame,x,y,title):
    if frame.empty:
        st.info("No matching records.")
        return
    data=frame.groupby(x,as_index=False)[y].sum().sort_values(y)
    fig=px.bar(data,x=y,y=x,orientation="h",text_auto=",.0f",title=title,color_discrete_sequence=["#007f79" if y=="units_produced" else "#365fa8"])
    fig.update_layout(height=285,margin=dict(l=0,r=20,b=0,t=52),xaxis_title=None,yaxis_title=None)
    st.plotly_chart(fig,width="stretch")
inspected=p[p.first_pass_flag.notna()]
volume=p.units_produced.sum()
sold=s.units_sold.sum()
net=s.net_sales_amount.sum()
cards([("Completed vehicles",str(volume)),("Vehicles sold",str(sold)),("Net revenue",f"₹{net:,.0f}"),("Inspection coverage",f"{len(inspected)} / {len(p)}")])
factory,sales,quality,trace=st.tabs(["Manufacturing","Sales & revenue","Quality & inventory","Batch audit"])
with factory:
    cards([("Work hours / vehicle",fmt(ratio(p.actual_hours.sum(),volume))),("Mean elapsed cycle",fmt(p.cycle_hours.mean()," h")),("Timed orders",str(p.cycle_hours.count()))])
    left,right=st.columns(2)
    with left: chart(p,"plant_name","units_produced","Completions by plant")
    with right: chart(p,"model_name","units_produced","Completions by model")
    st.dataframe(p[["production_order_id","vin","model_name","plant_name","completed","actual_hours","cycle_hours"]],hide_index=True)
with sales:
    positive=s[s.units_sold>0]
    gross=s.gross_amount.sum()
    discount=s.discount_amount.sum()
    active=all_sales.groupby("vin").units_sold.sum()
    last=all_sales.sort_values(["invoice_date","change_timestamp","invoice_id","invoice_line_no"]).drop_duplicates("vin",keep="last")
    last=last[last.vin.isin(active[active>0].index)&(last.units_sold>0)]
    lead=s.merge(last[["invoice_id","invoice_line_no"]]).merge(all_production.groupby("vin",as_index=False).completed.max(),on="vin")
    days=(lead.invoice_date-lead.completed).dt.days
    cards([("Gross",f"₹{gross:,.0f}"),("Discount",f"₹{discount:,.0f}"),("Discount rate",fmt(ratio(100*discount,gross),"%")),("Average price",fmt(ratio(positive.net_sales_amount.sum(),positive.units_sold.sum()))),("Lead time",fmt(days[days>=0].mean()," days"))])
    left,right=st.columns(2)
    with left:chart(s,"dealer_name","net_sales_amount","Revenue by dealer")
    with right:chart(s,"model_name","net_sales_amount","Revenue by model")
    chart(s,"region","net_sales_amount","Revenue by region")
    st.dataframe(s[["invoice_id","vin","invoice_date","dealer_name","region","net_sales_amount","sale_status"]],hide_index=True)
with quality:
    st.caption("Quality measures cover inspected vehicles only. Missing inspections remain unknown.")
    units=inspected.units_produced.sum()
    cards([("First-pass yield",fmt(inspected.first_pass_flag.mean()*100,"%")),("Defects / 100 inspected",fmt(ratio(100*inspected.defect_count.sum(),units))),("Rework hours / inspected",fmt(ratio(inspected.rework_hours.sum(),units)))])
    unsold=p[~p.vin.isin(active[active>0].index)].copy()
    unsold["days_since_completion"]=(asof-unsold.completed).dt.days
    st.subheader("Inventory aging proxy")
    st.caption("Uses all dealers and regions. Physical stock movements are unavailable.")
    cards([("Unsold proxy",str(len(unsold))),("Average age",fmt(unsold.days_since_completion.mean()," days"))])
    st.dataframe(unsold[["vin","model_name","plant_name","days_since_completion"]],hide_index=True)
with trace:
    st.write("Latest approved execution",checkpoint["finished"])
    st.json(audit)

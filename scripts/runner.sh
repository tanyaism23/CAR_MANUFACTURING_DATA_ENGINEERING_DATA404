#!/bin/bash
set -euo pipefail
cd /opt/autopulse360/app
set -a
source /opt/autopulse360/runtime.env
set +a
export PYSPARK_SUBMIT_ARGS='--driver-memory 640m --conf spark.driver.extraJavaOptions=-XX:ActiveProcessorCount=2 pyspark-shell'
exec flock -w 15 /opt/autopulse360/etl.lock /opt/autopulse360/venv/bin/python -u -m etl.lakehouse "$1" "$2"

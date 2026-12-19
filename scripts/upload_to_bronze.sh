#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo "Usage: $0 <bucket> <load_date: YYYY-MM-DD> <DAY1|DAY2|DAY3>" >&2
  exit 2
}

[[ $# -eq 3 ]] || usage
bucket="$1"
load_date="$2"
batch="$3"
[[ "$load_date" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || usage
[[ "$batch" == "DAY1" || "$batch" == "DAY2" || "$batch" == "DAY3" ]] || usage
python -c 'from datetime import date; date.fromisoformat("'"$load_date"'")'

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
day="$(tr '[:upper:]' '[:lower:]' <<<"$batch")"

upload_one() {
  local source="$1" variant="$2" file="$3"
  local key checksum existing
  [[ -f "$file" ]] || {
    echo "Required source file not found: $file" >&2
    return 1
  }
  key="bronze/source=${source}/schema=${variant}/load_date=${load_date}/$(basename "$file")"
  checksum="$(sha256sum "$file" | awk '{print $1}')"

  if aws s3api put-object \
    --bucket "$bucket" \
    --key "$key" \
    --body "$file" \
    --if-none-match '*' \
    --metadata "source=${source},batch-id=${batch},sha256=${checksum}" \
    --query ETag \
    --output text >/dev/null 2>&1; then
    printf 'created s3://%s/%s\n' "$bucket" "$key"
    return
  fi

  existing="$(aws s3api head-object \
    --bucket "$bucket" \
    --key "$key" \
    --query 'Metadata.sha256' \
    --output text)" || {
    echo "Upload failed and no matching immutable object exists: s3://${bucket}/${key}" >&2
    return 1
  }
  [[ "$existing" == "$checksum" ]] || {
    echo "Immutable object differs from local input: s3://${bucket}/${key}" >&2
    return 1
  }
  printf 'exists  s3://%s/%s\n' "$bucket" "$key"
}

if [[ "$batch" == "DAY1" ]]; then
  for item in \
    "vehicle_master:default:vehicle_master.csv" \
    "model_catalog:default:model_catalog.csv" \
    "plant_master:default:plant_master.csv" \
    "dealer_master:default:dealer_master.csv" \
    "calendar:default:calendar.csv"; do
    IFS=: read -r source variant filename <<<"$item"
    upload_one "$source" "$variant" "$root/data/day1/$filename"
  done
  upload_one production_orders_cdc base "$root/data/day1/production_orders_cdc.csv"
  upload_one dealer_sales base "$root/data/day1/dealer_sales.csv"
else
  upload_one production_orders_cdc delta \
    "$root/data/$day/fact_production_${day}_incremental.csv"
  upload_one dealer_sales delta \
    "$root/data/$day/fact_sales_${day}_incremental.csv"
fi

inspection_file="$root/data/$day/quality_inspections.csv"
if [[ -f "$inspection_file" ]]; then
  upload_one quality_inspections default "$inspection_file"
else
  echo "No quality inspection extract exists for $batch; none was uploaded." >&2
fi

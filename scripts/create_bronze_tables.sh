#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo "Usage: $0 <bucket> [database] [workgroup]" >&2
  exit 2
}

[[ $# -ge 1 && $# -le 3 ]] || usage
bucket="$1"
database="${2:-autopulse_bronze}"
workgroup="${3:-primary}"
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

run_statement() {
  local statement="$1" context="${2:-$database}" query_id state attempt
  local args=(
    --query-string "$statement"
    --work-group "$workgroup"
    --query QueryExecutionId
    --output text
  )
  if [[ -n "$context" ]]; then
    args+=(--query-execution-context "Database=$context")
  fi
  query_id="$(aws athena start-query-execution "${args[@]}")"
  for attempt in $(seq 1 300); do
    state="$(aws athena get-query-execution \
      --query-execution-id "$query_id" \
      --query 'QueryExecution.Status.State' \
      --output text)"
    case "$state" in
      SUCCEEDED)
        printf 'SUCCEEDED %s\n' "$query_id"
        return 0
        ;;
      FAILED|CANCELLED)
        aws athena get-query-execution --query-execution-id "$query_id" \
          --query 'QueryExecution.Status.StateChangeReason' --output text >&2
        return 1
        ;;
      *) sleep 2 ;;
    esac
  done
  echo "Timed out waiting for Athena query $query_id" >&2
  return 1
}

run_file() {
  local file="$1" query statement context
  query="$(<"$file")"
  query="${query//__BRONZE_BUCKET__/$bucket}"
  query="${query//__BRONZE_DATABASE__/$database}"
  context="$database"
  [[ "$(basename "$file")" == "database.sql" ]] && context=""

  while IFS= read -r -d '' statement; do
    run_statement "$statement" "$context"
  done < <(
    python -c 'import sys; parts = [part.strip() for part in sys.stdin.read().split(";") if part.strip()]; sys.stdout.buffer.write(b"\0".join(part.encode() for part in parts) + (b"\0" if parts else b""))' <<<"$query"
  )
}

run_file "$root/sql/bronze/ddl/database.sql"
for file in "$root"/sql/bronze/ddl/*.sql; do
  [[ "$(basename "$file")" == "database.sql" ]] || run_file "$file"
done
for file in "$root"/sql/bronze/views/*.sql; do
  run_file "$file"
done

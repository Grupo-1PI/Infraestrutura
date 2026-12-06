#!/bin/bash
set -euo pipefail
umask 022

app_dir=/opt/datalake-grafana
set -a
. "$app_dir/.env"
set +a

data_dir="$app_dir/data"
clinic_dir="$data_dir/clinic"
object_key=clinic/appointments/aggregates.json
temporary_json="$data_dir/.clinic-aggregates.json.$$"
error_file="$data_dir/.clinic-aggregates-error.$$"
hash_path="$data_dir/.clinic-aggregates.sha256"
temporary_hash="$data_dir/.clinic-aggregates.sha256.$$"
staging_dir="$(mktemp -d "$data_dir/.clinic-sync.XXXXXX")"
trap 'rm -f "$temporary_json" "$error_file" "$temporary_hash"; rm -rf "$staging_dir"' EXIT

if ! aws s3api head-object \
  --bucket "$ANALISE_BUCKET" \
  --key "$object_key" \
  --expected-bucket-owner "$AWS_ACCOUNT_ID" \
  --region "$AWS_REGION" \
  >/dev/null 2>"$error_file"; then
  if grep -Eq 'Not Found|404|NoSuchKey' "$error_file"; then
    echo "Clinic aggregates are not available yet; waiting for the SQL dump upload."
    exit 0
  fi
  cat "$error_file" >&2
  exit 1
fi

aws s3api get-object \
  --bucket "$ANALISE_BUCKET" \
  --key "$object_key" \
  --expected-bucket-owner "$AWS_ACCOUNT_ID" \
  --region "$AWS_REGION" \
  "$temporary_json" >/dev/null

current_hash="$(sha256sum "$temporary_json" | cut -d' ' -f1)"
if [ -f "$hash_path" ] && [ "$(cat "$hash_path")" = "$current_hash" ]; then
  exit 0
fi

python3 - "$temporary_json" "$staging_dir" <<'PY'
import csv
import json
import sys
from pathlib import Path

source_path = Path(sys.argv[1])
output_path = Path(sys.argv[2]) / "clinic_booking_monthly.csv"
columns = (
    "period_month",
    "total_bookings",
    "completed_bookings",
    "cancelled_bookings",
    "other_bookings",
)

with source_path.open(encoding="utf-8") as source:
    document = json.load(source)
if set(document) != {"schema_version", "monthly"} or document["schema_version"] != 1:
    raise ValueError("Unsupported clinic aggregate schema.")
if not isinstance(document["monthly"], list):
    raise ValueError("Invalid clinic monthly aggregate.")

with output_path.open("w", encoding="utf-8", newline="") as output:
    writer = csv.writer(output)
    writer.writerow(columns)
    for row in document["monthly"]:
        if not isinstance(row, dict) or set(row) != set(columns):
            raise ValueError("Invalid fields in clinic monthly aggregate.")
        writer.writerow([row[column] for column in columns])
PY

mkdir -p "$clinic_dir"
mv -f "$staging_dir/clinic_booking_monthly.csv" "$clinic_dir/"
chmod 644 "$clinic_dir/clinic_booking_monthly.csv"

for attempt in $(seq 1 60); do
  if docker exec datalake-postgres pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB" >/dev/null 2>&1; then
    break
  fi
  if [ "$attempt" -eq 60 ]; then
    echo "PostgreSQL nao ficou pronto para importar os agregados da clinica." >&2
    exit 1
  fi
  sleep 2
done

docker exec -i datalake-postgres psql \
  --set=ON_ERROR_STOP=1 \
  --username="$POSTGRES_USER" \
  --dbname="$POSTGRES_DB" <<'SQL'
BEGIN;
DROP TABLE IF EXISTS
  public.clinic_services,
  public.clinic_peak_hours,
  public.clinic_statuses,
  public.clinic_dataset_status;
DROP TABLE IF EXISTS public.clinic_booking_monthly;
CREATE TABLE public.clinic_booking_monthly (
    period_month DATE PRIMARY KEY,
    total_bookings BIGINT NOT NULL CHECK (total_bookings >= 0),
    completed_bookings BIGINT NOT NULL CHECK (completed_bookings >= 0),
    cancelled_bookings BIGINT NOT NULL CHECK (cancelled_bookings >= 0),
    other_bookings BIGINT NOT NULL CHECK (other_bookings >= 0)
);
\copy public.clinic_booking_monthly (period_month, total_bookings, completed_bookings, cancelled_bookings, other_bookings) FROM '/data/clinic/clinic_booking_monthly.csv' WITH (FORMAT CSV, HEADER TRUE, ENCODING 'UTF8')
COMMIT;
SQL

rm -f \
  "$clinic_dir/clinic_services.csv" \
  "$clinic_dir/clinic_peak_hours.csv" \
  "$clinic_dir/clinic_statuses.csv" \
  "$clinic_dir/clinic_dataset_status.csv"
printf '%s\n' "$current_hash" > "$temporary_hash"
mv -f "$temporary_hash" "$hash_path"

echo "Clinic monthly booking counts synchronized from sanitized S3 aggregates."

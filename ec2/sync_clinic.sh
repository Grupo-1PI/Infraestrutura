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
output_dir = Path(sys.argv[2])
with source_path.open(encoding="utf-8") as source:
    document = json.load(source)

if document.get("schema_version") != 1:
    raise ValueError("Unsupported clinic aggregate schema version.")

tables = {
    "clinic_booking_monthly.csv": (
        "monthly",
        ("period_month", "total_bookings", "completed_bookings",
         "cancelled_bookings", "other_bookings", "service_revenue",
         "average_duration_minutes"),
    ),
    "clinic_services.csv": (
        "services",
        ("period_month", "service_name", "booking_count", "total_revenue", "average_revenue"),
    ),
    "clinic_peak_hours.csv": (
        "peak_hours",
        ("period_month", "weekday", "hour", "booking_count"),
    ),
    "clinic_statuses.csv": (
        "statuses",
        ("period_month", "status_name", "booking_count"),
    ),
}

for filename, (section, columns) in tables.items():
    rows = document.get(section)
    if not isinstance(rows, list):
        raise ValueError(f"Invalid clinic aggregate section: {section}.")
    with (output_dir / filename).open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(columns)
        for row in rows:
            if not isinstance(row, dict) or set(row) != set(columns):
                raise ValueError(f"Invalid fields in clinic aggregate section: {section}.")
            writer.writerow([row[column] if row[column] is not None else "" for column in columns])

metadata_columns = (
    "singleton", "generated_at", "coverage_start", "coverage_end", "total_appointments"
)
if not isinstance(document.get("total_appointments"), int):
    raise ValueError("Invalid clinic aggregate appointment count.")
with (output_dir / "clinic_dataset_status.csv").open(
    "w", encoding="utf-8", newline=""
) as output:
    writer = csv.writer(output)
    writer.writerow(metadata_columns)
    writer.writerow(
        (
            "true",
            document["generated_at"],
            document.get("coverage_start") or "",
            document.get("coverage_end") or "",
            document["total_appointments"],
        )
    )
PY

mkdir -p "$clinic_dir"
for file in "$staging_dir"/*.csv; do
  mv -f "$file" "$clinic_dir/"
done
chmod 644 "$clinic_dir"/*.csv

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
CREATE TABLE IF NOT EXISTS public.clinic_booking_monthly (
    period_month DATE PRIMARY KEY,
    total_bookings BIGINT NOT NULL CHECK (total_bookings >= 0),
    completed_bookings BIGINT NOT NULL CHECK (completed_bookings >= 0),
    cancelled_bookings BIGINT NOT NULL CHECK (cancelled_bookings >= 0),
    other_bookings BIGINT NOT NULL CHECK (other_bookings >= 0),
    service_revenue NUMERIC(14, 2) NOT NULL CHECK (service_revenue >= 0),
    average_duration_minutes NUMERIC(10, 2)
        CHECK (average_duration_minutes IS NULL OR average_duration_minutes >= 0)
);
CREATE TABLE IF NOT EXISTS public.clinic_services (
    period_month DATE NOT NULL,
    service_name TEXT NOT NULL,
    booking_count BIGINT NOT NULL CHECK (booking_count >= 0),
    total_revenue NUMERIC(14, 2) NOT NULL,
    average_revenue NUMERIC(14, 2) NOT NULL,
    PRIMARY KEY (period_month, service_name)
);
CREATE TABLE IF NOT EXISTS public.clinic_peak_hours (
    period_month DATE NOT NULL,
    weekday SMALLINT NOT NULL CHECK (weekday BETWEEN 0 AND 6),
    hour SMALLINT NOT NULL CHECK (hour BETWEEN 0 AND 23),
    booking_count BIGINT NOT NULL CHECK (booking_count >= 0),
    PRIMARY KEY (period_month, weekday, hour)
);
CREATE TABLE IF NOT EXISTS public.clinic_statuses (
    period_month DATE NOT NULL,
    status_name TEXT NOT NULL,
    booking_count BIGINT NOT NULL CHECK (booking_count >= 0),
    PRIMARY KEY (period_month, status_name)
);
CREATE TABLE IF NOT EXISTS public.clinic_dataset_status (
    singleton BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (singleton),
    generated_at TIMESTAMPTZ NOT NULL,
    coverage_start DATE,
    coverage_end DATE,
    total_appointments BIGINT NOT NULL CHECK (total_appointments >= 0)
);
TRUNCATE TABLE
  public.clinic_booking_monthly,
  public.clinic_services,
  public.clinic_peak_hours,
  public.clinic_statuses,
  public.clinic_dataset_status;
\copy public.clinic_booking_monthly (period_month, total_bookings, completed_bookings, cancelled_bookings, other_bookings, service_revenue, average_duration_minutes) FROM '/data/clinic/clinic_booking_monthly.csv' WITH (FORMAT CSV, HEADER TRUE, ENCODING 'UTF8')
\copy public.clinic_services (period_month, service_name, booking_count, total_revenue, average_revenue) FROM '/data/clinic/clinic_services.csv' WITH (FORMAT CSV, HEADER TRUE, ENCODING 'UTF8')
\copy public.clinic_peak_hours (period_month, weekday, hour, booking_count) FROM '/data/clinic/clinic_peak_hours.csv' WITH (FORMAT CSV, HEADER TRUE, ENCODING 'UTF8')
\copy public.clinic_statuses (period_month, status_name, booking_count) FROM '/data/clinic/clinic_statuses.csv' WITH (FORMAT CSV, HEADER TRUE, ENCODING 'UTF8')
\copy public.clinic_dataset_status (singleton, generated_at, coverage_start, coverage_end, total_appointments) FROM '/data/clinic/clinic_dataset_status.csv' WITH (FORMAT CSV, HEADER TRUE, ENCODING 'UTF8')
COMMIT;
SQL

printf '%s\n' "$current_hash" > "$temporary_hash"
mv -f "$temporary_hash" "$hash_path"

echo "Clinic dashboard tables synchronized from sanitized S3 aggregates."

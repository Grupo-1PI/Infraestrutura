#!/bin/bash
set -euo pipefail
umask 022

app_dir=/opt/datalake-grafana
set -a
. "$app_dir/.env"
set +a

data_dir="$app_dir/data"
clinic_dir="$data_dir/clinic"
object_key=clinic/appointments/aggregates-v2.json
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
staging_path = Path(sys.argv[2])

schemas = {
    "monthly": (
        "period_month",
        "total_bookings",
        "completed_bookings",
        "cancelled_bookings",
        "no_show_bookings",
        "open_bookings",
        "unique_clients",
    ),
    "weekdays": (
        "period_month",
        "weekday",
        "total_bookings",
        "completed_bookings",
        "cancelled_bookings",
        "no_show_bookings",
        "open_bookings",
    ),
    "hours": (
        "period_month",
        "hour",
        "total_bookings",
        "completed_bookings",
        "cancelled_bookings",
        "no_show_bookings",
        "open_bookings",
    ),
    "rooms": ("period_month", "room", "total_bookings"),
}

with source_path.open(encoding="utf-8") as source:
    document = json.load(source)
expected_keys = {
    "schema_version",
    "source_files",
    "latest_snapshot_at",
    *schemas.keys(),
}
if set(document) != expected_keys or document["schema_version"] != 2:
    raise ValueError("Unsupported clinic aggregate schema.")
if not isinstance(document["source_files"], int) or document["source_files"] < 0:
    raise ValueError("Invalid clinic source file count.")
if document["latest_snapshot_at"] is not None and not isinstance(
    document["latest_snapshot_at"], str
):
    raise ValueError("Invalid latest clinic snapshot timestamp.")

for section, columns in schemas.items():
    rows = document[section]
    if not isinstance(rows, list):
        raise ValueError(f"Invalid clinic {section} aggregate.")
    output_path = staging_path / f"clinic_booking_{section}.csv"
    with output_path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(columns)
        for row in rows:
            if not isinstance(row, dict) or set(row) != set(columns):
                raise ValueError(f"Invalid fields in clinic {section} aggregate.")
            writer.writerow([row[column] for column in columns])

meta_path = staging_path / "clinic_dataset_meta.csv"
with meta_path.open("w", encoding="utf-8", newline="") as output:
    writer = csv.writer(output)
    writer.writerow(("source_files", "latest_snapshot_at"))
    writer.writerow((document["source_files"], document["latest_snapshot_at"]))
PY

mkdir -p "$clinic_dir"
for section in monthly weekdays hours rooms; do
  mv -f "$staging_dir/clinic_booking_${section}.csv" "$clinic_dir/"
  chmod 644 "$clinic_dir/clinic_booking_${section}.csv"
done
mv -f "$staging_dir/clinic_dataset_meta.csv" "$clinic_dir/"
chmod 644 "$clinic_dir/clinic_dataset_meta.csv"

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
  public.clinic_booking_weekdays,
  public.clinic_booking_hours,
  public.clinic_booking_rooms,
  public.clinic_dataset_meta,
  public.clinic_services,
  public.clinic_peak_hours,
  public.clinic_statuses,
  public.clinic_dataset_status,
  public.clinic_booking_monthly;
CREATE TABLE public.clinic_booking_monthly (
    period_month DATE PRIMARY KEY,
    total_bookings BIGINT NOT NULL CHECK (total_bookings >= 0),
    completed_bookings BIGINT NOT NULL CHECK (completed_bookings >= 0),
    cancelled_bookings BIGINT NOT NULL CHECK (cancelled_bookings >= 0),
    no_show_bookings BIGINT NOT NULL CHECK (no_show_bookings >= 0),
    open_bookings BIGINT NOT NULL CHECK (open_bookings >= 0),
    unique_clients BIGINT NOT NULL CHECK (unique_clients >= 0)
);
CREATE TABLE public.clinic_booking_weekdays (
    period_month DATE NOT NULL,
    weekday SMALLINT NOT NULL CHECK (weekday BETWEEN 0 AND 6),
    total_bookings BIGINT NOT NULL CHECK (total_bookings >= 0),
    completed_bookings BIGINT NOT NULL CHECK (completed_bookings >= 0),
    cancelled_bookings BIGINT NOT NULL CHECK (cancelled_bookings >= 0),
    no_show_bookings BIGINT NOT NULL CHECK (no_show_bookings >= 0),
    open_bookings BIGINT NOT NULL CHECK (open_bookings >= 0),
    PRIMARY KEY (period_month, weekday)
);
CREATE TABLE public.clinic_booking_hours (
    period_month DATE NOT NULL,
    hour SMALLINT NOT NULL CHECK (hour BETWEEN 0 AND 23),
    total_bookings BIGINT NOT NULL CHECK (total_bookings >= 0),
    completed_bookings BIGINT NOT NULL CHECK (completed_bookings >= 0),
    cancelled_bookings BIGINT NOT NULL CHECK (cancelled_bookings >= 0),
    no_show_bookings BIGINT NOT NULL CHECK (no_show_bookings >= 0),
    open_bookings BIGINT NOT NULL CHECK (open_bookings >= 0),
    PRIMARY KEY (period_month, hour)
);
CREATE TABLE public.clinic_booking_rooms (
    period_month DATE NOT NULL,
    room TEXT NOT NULL,
    total_bookings BIGINT NOT NULL CHECK (total_bookings >= 0),
    PRIMARY KEY (period_month, room)
);
CREATE TABLE public.clinic_dataset_meta (
    singleton BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (singleton),
    source_files INTEGER NOT NULL CHECK (source_files >= 0),
    latest_snapshot_at TIMESTAMPTZ
);
\copy public.clinic_booking_monthly (period_month, total_bookings, completed_bookings, cancelled_bookings, no_show_bookings, open_bookings, unique_clients) FROM '/data/clinic/clinic_booking_monthly.csv' WITH (FORMAT CSV, HEADER TRUE, ENCODING 'UTF8')
\copy public.clinic_booking_weekdays (period_month, weekday, total_bookings, completed_bookings, cancelled_bookings, no_show_bookings, open_bookings) FROM '/data/clinic/clinic_booking_weekdays.csv' WITH (FORMAT CSV, HEADER TRUE, ENCODING 'UTF8')
\copy public.clinic_booking_hours (period_month, hour, total_bookings, completed_bookings, cancelled_bookings, no_show_bookings, open_bookings) FROM '/data/clinic/clinic_booking_hours.csv' WITH (FORMAT CSV, HEADER TRUE, ENCODING 'UTF8')
\copy public.clinic_booking_rooms (period_month, room, total_bookings) FROM '/data/clinic/clinic_booking_rooms.csv' WITH (FORMAT CSV, HEADER TRUE, ENCODING 'UTF8')
\copy public.clinic_dataset_meta (source_files, latest_snapshot_at) FROM '/data/clinic/clinic_dataset_meta.csv' WITH (FORMAT CSV, HEADER TRUE, ENCODING 'UTF8')
COMMIT;
SQL

printf '%s\n' "$current_hash" > "$temporary_hash"
mv -f "$temporary_hash" "$hash_path"

echo "Clinic monthly and operational aggregates synchronized from all sanitized S3 backups."

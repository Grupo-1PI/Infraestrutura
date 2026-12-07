from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from urllib.parse import unquote_plus


BACKUP_PREFIX = "backups/agendamentos/"
OUTPUT_KEY = "clinic/appointments/aggregates-v2.json"
MAX_DUMP_BYTES = 100 * 1024 * 1024
TABLE_COLUMNS = {
    "status": ("id", "nome"),
    "agendamento": (
        "id",
        "data_hora_inicio",
        "data_hora_fim",
        "observacao",
        "fkCliente",
        "fkSala",
        "fkStatus",
    ),
}
SELECTED_COLUMNS = {
    "status": {"id", "nome"},
    "agendamento": {"id", "data_hora_inicio", "fkCliente", "fkSala", "fkStatus"},
}
INSERT_HEADER = re.compile(
    r"\bINSERT\s+INTO\s+`?([A-Za-z0-9_]+)`?\s*"
    r"(?:\((.*?)\)\s*)?VALUES\s*",
    re.IGNORECASE | re.DOTALL,
)


def _iter_sql_statements(source: str):
    start = 0
    index = 0
    quote = None
    line_comment = False
    block_comment = False

    while index < len(source):
        char = source[index]
        next_char = source[index + 1] if index + 1 < len(source) else ""

        if line_comment:
            if char in "\r\n":
                line_comment = False
        elif block_comment:
            if char == "*" and next_char == "/":
                block_comment = False
                index += 1
        elif quote:
            if char == "\\":
                index += 1
            elif char == quote:
                if next_char == quote:
                    index += 1
                else:
                    quote = None
        elif char in ("'", '"', "`"):
            quote = char
        elif char == "#" or (
            char == "-"
            and next_char == "-"
            and (index + 2 == len(source) or source[index + 2].isspace())
        ):
            line_comment = True
        elif char == "/" and next_char == "*":
            block_comment = True
            index += 1
        elif char == ";":
            yield source[start : index + 1]
            start = index + 1
        index += 1

    if source[start:].strip():
        yield source[start:]


def _parse_tuple(source: str, start: int) -> tuple[list[str], int]:
    fields = []
    value = []
    depth = 1
    quote = None
    index = start + 1

    while index < len(source):
        char = source[index]
        next_char = source[index + 1] if index + 1 < len(source) else ""

        if quote:
            value.append(char)
            if char == "\\" and next_char:
                value.append(next_char)
                index += 1
            elif char == quote:
                if next_char == quote:
                    value.append(next_char)
                    index += 1
                else:
                    quote = None
        elif char in ("'", '"'):
            quote = char
            value.append(char)
        elif char == "(":
            depth += 1
            value.append(char)
        elif char == ")":
            depth -= 1
            if depth == 0:
                fields.append("".join(value).strip())
                return fields, index + 1
            value.append(char)
        elif char == "," and depth == 1:
            fields.append("".join(value).strip())
            value = []
        else:
            value.append(char)
        index += 1

    raise ValueError("An INSERT row in the SQL dump is incomplete.")


def _decode_value(value: str):
    value = value.strip()
    if value.upper() == "NULL":
        return None
    if len(value) < 2 or value[0] not in ("'", '"') or value[-1] != value[0]:
        return value

    quote = value[0]
    source = value[1:-1]
    decoded = []
    escapes = {
        "0": "\0",
        "b": "\b",
        "n": "\n",
        "r": "\r",
        "t": "\t",
        "Z": "\x1a",
    }
    index = 0
    while index < len(source):
        char = source[index]
        next_char = source[index + 1] if index + 1 < len(source) else ""
        if char == "\\" and next_char:
            decoded.append(escapes.get(next_char, next_char))
            index += 2
        elif char == quote and next_char == quote:
            decoded.append(quote)
            index += 2
        else:
            decoded.append(char)
            index += 1
    return "".join(decoded)


def _iter_insert_rows(statement: str):
    match = INSERT_HEADER.search(statement)
    if not match:
        return

    table = match.group(1).lower()
    if table not in TABLE_COLUMNS:
        return

    explicit_columns = match.group(2)
    if explicit_columns:
        columns = tuple(re.findall(r"`?([A-Za-z0-9_]+)`?", explicit_columns))
    else:
        columns = TABLE_COLUMNS[table]

    values = statement[match.end() :]
    index = 0
    while index < len(values):
        while index < len(values) and values[index] in " \t\r\n,":
            index += 1
        if (
            index >= len(values)
            or values[index] == ";"
            or values[index] == "#"
            or values.startswith("--", index)
            or values.startswith("/*", index)
        ):
            break
        if values[index] != "(":
            raise ValueError("The SQL dump contains an invalid INSERT row.")

        row, index = _parse_tuple(values, index)
        if len(row) != len(columns):
            raise ValueError(f"The SQL dump has an invalid row for table {table}.")
        yield table, {
            column: _decode_value(value)
            for column, value in zip(columns, row)
            if column in SELECTED_COLUMNS[table]
        }


def _integer(value, field: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"The SQL dump contains an invalid {field}.") from error


def _parse_datetime(value) -> datetime:
    for date_format in (
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
    ):
        try:
            return datetime.strptime(str(value), date_format)
        except (TypeError, ValueError):
            continue
    raise ValueError("The SQL dump contains an invalid appointment date.")


def _clean_label(value) -> str:
    if value is None:
        return "Sem status"
    label = " ".join(str(value).split())
    return "".join(char for char in label if char.isprintable())[:45] or "Sem status"


def _status_category(status: str) -> str:
    normalized = unicodedata.normalize("NFKD", status)
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    normalized = normalized.casefold()
    if any(
        token in normalized
        for token in ("nao compare", "ausente", "falt", "no show", "no-show")
    ):
        return "no_show_bookings"
    if any(token in normalized for token in ("cancel", "desmarcad")):
        return "cancelled_bookings"
    if any(token in normalized for token in ("conclu", "finaliz", "realiz", "atendid", "completed")):
        return "completed_bookings"
    return "open_bookings"


def _snapshot_timestamp(source: str, fallback: datetime | None = None) -> datetime:
    match = re.search(r"Gerado\s+em\s*:\s*([^\r\n]+)", source, re.IGNORECASE)
    if match:
        value = match.group(1).strip()
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as error:
            raise ValueError("The SQL dump contains an invalid generation timestamp.") from error
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    if fallback is None:
        return datetime.fromtimestamp(0, timezone.utc)
    if fallback.tzinfo is None:
        fallback = fallback.replace(tzinfo=timezone.utc)
    return fallback.astimezone(timezone.utc)


def _parse_dump(source: str, fallback_timestamp: datetime | None = None) -> dict:
    status_names = {}
    for statement in _iter_sql_statements(source):
        for table, row in _iter_insert_rows(statement):
            if table == "status":
                status_names[_integer(row.get("id"), "status ID")] = _clean_label(
                    row.get("nome")
                )

    snapshot_at = _snapshot_timestamp(source, fallback_timestamp)
    appointments = []
    for statement in _iter_sql_statements(source):
        for table, row in _iter_insert_rows(statement):
            if table != "agendamento":
                continue
            try:
                starts_at = _parse_datetime(row.get("data_hora_inicio"))
            except ValueError as error:
                raise ValueError("The SQL dump contains an invalid appointment date.") from error
            appointment_id = _integer(row.get("id"), "appointment ID")
            client_id = _integer(row.get("fkCliente"), "appointment client ID")
            room_id = _integer(row.get("fkSala"), "appointment room ID")
            status_id = _integer(row.get("fkStatus"), "appointment status ID")
            identity = hashlib.sha256(
                f"{appointment_id}:{client_id}".encode("ascii")
            ).hexdigest()
            appointments.append(
                {
                    "identity": identity,
                    "period_month": starts_at.strftime("%Y-%m-01"),
                    "weekday": starts_at.weekday(),
                    "hour": starts_at.hour,
                    "room": f"Sala {room_id}",
                    "client_id": client_id,
                    "category": _status_category(
                        status_names.get(status_id, "Sem status")
                    ),
                    "snapshot_at": snapshot_at,
                }
            )

    if not appointments:
        raise ValueError("The SQL dump does not contain the agendamento table.")

    return {"snapshot_at": snapshot_at, "appointments": appointments}


def _booking_counts():
    return {
        "total_bookings": 0,
        "completed_bookings": 0,
        "cancelled_bookings": 0,
        "no_show_bookings": 0,
        "open_bookings": 0,
    }


def aggregate_snapshots(snapshots) -> dict:
    latest_appointments = {}
    latest_snapshot = None
    source_files = 0

    for snapshot in snapshots:
        parsed = _parse_dump(snapshot["source"], snapshot.get("last_modified"))
        source_files += 1
        snapshot_at = parsed["snapshot_at"]
        if latest_snapshot is None or snapshot_at > latest_snapshot:
            latest_snapshot = snapshot_at
        tie_breaker = (
            snapshot_at,
            snapshot.get("last_modified") or snapshot_at,
            snapshot.get("key", ""),
        )
        for appointment in parsed["appointments"]:
            previous = latest_appointments.get(appointment["identity"])
            if previous is None or tie_breaker >= previous[0]:
                latest_appointments[appointment["identity"]] = (
                    tie_breaker,
                    appointment,
                )

    if source_files and not latest_appointments:
        raise ValueError("No valid appointment rows were found in the SQL backups.")

    if not source_files:
        return {
            "schema_version": 2,
            "source_files": 0,
            "latest_snapshot_at": None,
            "monthly": [],
            "weekdays": [],
            "hours": [],
            "rooms": [],
        }

    monthly = defaultdict(_booking_counts)
    monthly_clients = defaultdict(set)
    weekdays = defaultdict(_booking_counts)
    hours = defaultdict(_booking_counts)
    rooms = defaultdict(lambda: {"total_bookings": 0})

    for _, appointment in latest_appointments.values():
        month = appointment["period_month"]
        category = appointment["category"]
        for aggregate in (
            monthly[month],
            weekdays[(month, appointment["weekday"])],
            hours[(month, appointment["hour"])],
        ):
            aggregate["total_bookings"] += 1
            aggregate[category] += 1
        monthly_clients[month].add(appointment["client_id"])
        rooms[(month, appointment["room"])]["total_bookings"] += 1

    monthly_rows = [
        {
            "period_month": month,
            **counts,
            "unique_clients": len(monthly_clients[month]),
        }
        for month, counts in sorted(monthly.items())
    ]
    weekday_rows = [
        {"period_month": month, "weekday": weekday, **counts}
        for (month, weekday), counts in sorted(weekdays.items())
    ]
    hour_rows = [
        {"period_month": month, "hour": hour, **counts}
        for (month, hour), counts in sorted(hours.items())
    ]
    room_rows = [
        {"period_month": month, "room": room, **counts}
        for (month, room), counts in sorted(rooms.items())
    ]
    return {
        "schema_version": 2,
        "source_files": source_files,
        "latest_snapshot_at": latest_snapshot.isoformat().replace("+00:00", "Z"),
        "monthly": monthly_rows,
        "weekdays": weekday_rows,
        "hours": hour_rows,
        "rooms": room_rows,
    }


def aggregate_dump(source: str) -> dict:
    return aggregate_snapshots([{"source": source}])


def _s3_client():
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        config=Config(connect_timeout=10, read_timeout=60, retries={"max_attempts": 3}),
    )


def lambda_handler(event, context):
    import os

    expected_bucket = os.environ["BACKUP_BUCKET"]
    analytics_bucket = os.environ["ANALISE_BUCKET"]
    owner_account_id = os.environ["BUCKET_OWNER_ACCOUNT_ID"]
    client = _s3_client()
    should_rebuild = False

    for record in event.get("Records", []):
        s3_record = record.get("s3", {})
        bucket = s3_record.get("bucket", {}).get("name")
        object_info = s3_record.get("object", {})
        key = unquote_plus(object_info.get("key", ""))
        if bucket != expected_bucket:
            raise ValueError("The S3 event came from an unexpected bucket.")
        if not key.startswith(BACKUP_PREFIX) or not key.lower().endswith(".sql"):
            continue
        should_rebuild = True

    if not should_rebuild:
        return {"processed": []}

    def iter_backup_snapshots():
        continuation_token = None
        while True:
            list_args = {
                "Bucket": expected_bucket,
                "Prefix": BACKUP_PREFIX,
                "ExpectedBucketOwner": owner_account_id,
            }
            if continuation_token:
                list_args["ContinuationToken"] = continuation_token
            response = client.list_objects_v2(**list_args)
            for item in response.get("Contents", []):
                key = item["Key"]
                if not key.lower().endswith(".sql"):
                    continue
                if item.get("Size", 0) > MAX_DUMP_BYTES:
                    raise ValueError(
                        f"SQL dump {key} exceeds the supported size limit."
                    )
                object_response = client.get_object(
                    Bucket=expected_bucket,
                    Key=key,
                    ExpectedBucketOwner=owner_account_id,
                )
                body = object_response["Body"]
                try:
                    dump_bytes = body.read(MAX_DUMP_BYTES + 1)
                finally:
                    body.close()
                if len(dump_bytes) > MAX_DUMP_BYTES:
                    raise ValueError(
                        f"SQL dump {key} exceeds the supported size limit."
                    )
                try:
                    dump = dump_bytes.decode("utf-8-sig")
                except UnicodeDecodeError as error:
                    raise ValueError(
                        f"SQL dump {key} must use UTF-8 encoding."
                    ) from error
                yield {
                    "key": key,
                    "source": dump,
                    "last_modified": item.get("LastModified"),
                }
            if not response.get("IsTruncated"):
                break
            continuation_token = response.get("NextContinuationToken")

    aggregate = aggregate_snapshots(iter_backup_snapshots())
    payload = json.dumps(
        aggregate, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    client.put_object(
        Bucket=analytics_bucket,
        Key=OUTPUT_KEY,
        Body=payload,
        ContentType="application/json; charset=utf-8",
        ServerSideEncryption="AES256",
        ExpectedBucketOwner=owner_account_id,
    )
    total_appointments = sum(row["total_bookings"] for row in aggregate["monthly"])
    return {
        "processed": [
            {
                "key": OUTPUT_KEY,
                "appointments": total_appointments,
                "source_files": aggregate["source_files"],
            }
        ]
    }

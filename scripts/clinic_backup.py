from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from urllib.parse import unquote_plus


BACKUP_PREFIX = "backups/agendamentos/"
OUTPUT_KEY = "clinic/appointments/aggregates.json"
MAX_DUMP_BYTES = 100 * 1024 * 1024
TABLE_COLUMNS = {
    "status": ("id", "nome"),
    "servico": ("id", "nome", "valor", "descricao", "tempoMedio"),
    "agendamento": (
        "id",
        "data_hora_inicio",
        "data_hora_fim",
        "observacao",
        "fkCliente",
        "fkSala",
        "fkStatus",
    ),
    "atendimento_servico": (
        "id",
        "valor_unitario",
        "fkServico",
        "fkAgendamento",
        "descricao",
        "observacoes",
    ),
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
        yield table, dict(zip(columns, (_decode_value(item) for item in row)))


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


def _clean_label(value, fallback: str, limit: int) -> str:
    if value is None:
        return fallback
    label = " ".join(str(value).split())
    label = "".join(char for char in label if char.isprintable())
    return label[:limit] or fallback


def _status_category(status: str) -> str:
    normalized = unicodedata.normalize("NFKD", status)
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    normalized = normalized.casefold()
    if any(token in normalized for token in ("cancel", "ausente", "falta", "nao compare")):
        return "cancelled"
    if any(token in normalized for token in ("conclu", "finaliz", "realiz", "atendid", "completed")):
        return "completed"
    return "other"


def aggregate_dump(source: str) -> dict:
    status_names = {}
    service_names = {}
    appointments = {}
    service_rows = []
    seen_tables = set()

    for statement in _iter_sql_statements(source):
        for table, row in _iter_insert_rows(statement):
            seen_tables.add(table)
            if table == "status":
                status_names[_integer(row.get("id"), "status ID")] = _clean_label(
                    row.get("nome"), "Sem status", 45
                )
            elif table == "servico":
                service_names[_integer(row.get("id"), "service ID")] = _clean_label(
                    row.get("nome"), "Serviço sem nome", 100
                )
            elif table == "agendamento":
                appointment_id = _integer(row.get("id"), "appointment ID")
                if appointment_id in appointments:
                    raise ValueError("The SQL dump contains a duplicate appointment.")
                try:
                    starts_at = _parse_datetime(row.get("data_hora_inicio"))
                    ends_at = _parse_datetime(row.get("data_hora_fim"))
                except ValueError as error:
                    raise ValueError("The SQL dump contains an invalid appointment date.") from error
                if ends_at < starts_at:
                    raise ValueError("The SQL dump contains an appointment with a negative duration.")
                status_id = _integer(row.get("fkStatus"), "appointment status ID")
                appointments[appointment_id] = (starts_at, ends_at, status_id)
            elif table == "atendimento_servico":
                service_rows.append(
                    (
                        row.get("valor_unitario"),
                        row.get("fkServico"),
                        row.get("fkAgendamento"),
                    )
                )

    if "agendamento" not in seen_tables:
        raise ValueError("The SQL dump does not contain the agendamento table.")

    monthly = defaultdict(
        lambda: {
            "total_bookings": 0,
            "completed_bookings": 0,
            "cancelled_bookings": 0,
            "other_bookings": 0,
            "duration_total": 0.0,
            "duration_count": 0,
            "service_revenue": Decimal("0.00"),
        }
    )
    statuses = defaultdict(int)
    peak_hours = defaultdict(int)
    appointment_statuses = {}
    appointment_months = {}
    coverage_dates = []

    for appointment_id, (starts_at, ends_at, status_id) in appointments.items():
        status_name = status_names.get(status_id, "Sem status")
        category = _status_category(status_name)
        month = starts_at.strftime("%Y-%m-01")
        duration_minutes = (ends_at - starts_at).total_seconds() / 60
        current = monthly[month]
        current["total_bookings"] += 1
        current[f"{category}_bookings"] += 1
        current["duration_total"] += duration_minutes
        current["duration_count"] += 1
        statuses[(month, status_name)] += 1
        peak_hours[(month, starts_at.weekday(), starts_at.hour)] += 1
        appointment_statuses[appointment_id] = status_name
        appointment_months[appointment_id] = month
        coverage_dates.append(starts_at.date())

    service_bookings = defaultdict(set)
    service_revenue = defaultdict(lambda: Decimal("0.00"))
    for service_value, service_id_value, appointment_id_value in service_rows:
        appointment_id = _integer(appointment_id_value, "service appointment ID")
        if appointment_id not in appointments:
            continue
        service_id = _integer(service_id_value, "service ID")
        service_name = service_names.get(service_id, "Serviço sem nome")
        month = appointment_months[appointment_id]
        try:
            amount = Decimal(str(service_value))
        except (InvalidOperation, TypeError) as error:
            raise ValueError("The SQL dump contains an invalid service value.") from error
        if not amount.is_finite():
            raise ValueError("The SQL dump contains an invalid service value.")
        amount = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        service_bookings[(month, service_name)].add(appointment_id)
        service_revenue[(month, service_name)] += amount
        monthly[month]["service_revenue"] += amount

    monthly_rows = []
    for period, values in sorted(monthly.items()):
        average_duration = ""
        if values["duration_count"]:
            average_duration = format(
                Decimal(str(values["duration_total"] / values["duration_count"]))
                .quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
                "f",
            )
        monthly_rows.append(
            {
                "period_month": period,
                "total_bookings": values["total_bookings"],
                "completed_bookings": values["completed_bookings"],
                "cancelled_bookings": values["cancelled_bookings"],
                "other_bookings": values["other_bookings"],
                "service_revenue": format(values["service_revenue"], "f"),
                "average_duration_minutes": average_duration,
            }
        )

    service_rows_out = [
        {
            "period_month": month,
            "service_name": name,
            "booking_count": len(service_bookings[(month, name)]),
            "total_revenue": format(service_revenue[(month, name)], "f"),
            "average_revenue": format(
                (
                    service_revenue[(month, name)]
                    / len(service_bookings[(month, name)])
                ).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                ),
                "f",
            ),
        }
        for month, name in sorted(service_bookings)
        if service_bookings[(month, name)]
    ]
    peak_hour_rows = [
        {
            "period_month": month,
            "weekday": weekday,
            "hour": hour,
            "booking_count": count,
        }
        for (month, weekday, hour), count in sorted(peak_hours.items())
    ]
    status_rows = [
        {"period_month": month, "status_name": name, "booking_count": count}
        for (month, name), count in sorted(statuses.items())
    ]

    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "coverage_start": min(coverage_dates).isoformat() if coverage_dates else None,
        "coverage_end": max(coverage_dates).isoformat() if coverage_dates else None,
        "total_appointments": len(appointments),
        "monthly": monthly_rows,
        "services": service_rows_out,
        "peak_hours": peak_hour_rows,
        "statuses": status_rows,
    }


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
    processed = []

    for record in event.get("Records", []):
        s3_record = record.get("s3", {})
        bucket = s3_record.get("bucket", {}).get("name")
        object_info = s3_record.get("object", {})
        key = unquote_plus(object_info.get("key", ""))
        if bucket != expected_bucket:
            raise ValueError("The S3 event came from an unexpected bucket.")
        if not key.startswith(BACKUP_PREFIX) or not key.lower().endswith(".sql"):
            continue

        get_args = {
            "Bucket": bucket,
            "Key": key,
            "ExpectedBucketOwner": owner_account_id,
        }
        version_id = object_info.get("versionId")
        if version_id:
            get_args["VersionId"] = version_id
        response = client.get_object(**get_args)
        if response.get("ContentLength", 0) > MAX_DUMP_BYTES:
            raise ValueError("The uploaded SQL dump exceeds the supported size limit.")
        body = response["Body"]
        try:
            dump_bytes = body.read(MAX_DUMP_BYTES + 1)
        finally:
            body.close()
        if len(dump_bytes) > MAX_DUMP_BYTES:
            raise ValueError("The uploaded SQL dump exceeds the supported size limit.")
        try:
            dump = dump_bytes.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ValueError("The SQL dump must use UTF-8 encoding.") from error

        aggregate = aggregate_dump(dump)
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
        processed.append(
            {
                "key": OUTPUT_KEY,
                "appointments": aggregate["total_appointments"],
            }
        )

    return {"processed": processed}

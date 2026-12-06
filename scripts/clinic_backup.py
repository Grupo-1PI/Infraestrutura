from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict
from datetime import datetime
from urllib.parse import unquote_plus


BACKUP_PREFIX = "backups/agendamentos/"
OUTPUT_KEY = "clinic/appointments/aggregates.json"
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
    "agendamento": {"data_hora_inicio", "fkStatus"},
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
    if any(token in normalized for token in ("cancel", "ausente", "falta", "nao compare")):
        return "cancelled_bookings"
    if any(token in normalized for token in ("conclu", "finaliz", "realiz", "atendid", "completed")):
        return "completed_bookings"
    return "other_bookings"


def aggregate_dump(source: str) -> dict:
    status_names = {}
    for statement in _iter_sql_statements(source):
        for table, row in _iter_insert_rows(statement):
            if table == "status":
                status_names[_integer(row.get("id"), "status ID")] = _clean_label(
                    row.get("nome")
                )

    monthly = defaultdict(
        lambda: {
            "total_bookings": 0,
            "completed_bookings": 0,
            "cancelled_bookings": 0,
            "other_bookings": 0,
        }
    )
    found_appointments = False

    for statement in _iter_sql_statements(source):
        for table, row in _iter_insert_rows(statement):
            if table != "agendamento":
                continue
            found_appointments = True
            try:
                starts_at = _parse_datetime(row.get("data_hora_inicio"))
            except ValueError as error:
                raise ValueError("The SQL dump contains an invalid appointment date.") from error
            status_id = _integer(row.get("fkStatus"), "appointment status ID")
            month = starts_at.strftime("%Y-%m-01")
            current = monthly[month]
            current["total_bookings"] += 1
            category = _status_category(status_names.get(status_id, "Sem status"))
            current[category] += 1

    if not found_appointments:
        raise ValueError("The SQL dump does not contain the agendamento table.")

    return {
        "schema_version": 1,
        "monthly": [
            {"period_month": period, **values}
            for period, values in sorted(monthly.items())
        ],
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
        total_appointments = sum(
            row["total_bookings"] for row in aggregate["monthly"]
        )
        processed.append(
            {"key": OUTPUT_KEY, "appointments": total_appointments}
        )

    return {"processed": processed}

#!/usr/bin/env python3
"""Generate a deterministic, PII-free historical SQL fixture for the clinic dashboard."""

import argparse
import calendar
import random
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path


MONTHLY_VOLUME = {
    2019: 18,
    2020: 20,
    2021: 28,
    2022: 36,
    2023: 44,
    2024: 52,
    2025: 60,
    2026: 68,
}
STATUSES = (
    (1, "Agendado"),
    (2, "Confirmado"),
    (3, "Cancelado"),
    (4, "Finalizado"),
    (5, "Pendente de Confirmacao"),
    (6, "Nao Compareceu"),
    (7, "Em Atendimento"),
)
HOURS = (8, 9, 10, 11, 13, 14, 15, 16, 17)
HOUR_WEIGHTS = (1, 3, 3, 2, 2, 3, 3, 2, 1)
PAST_STATUS_WEIGHTS = (0, 3, 20, 66, 0, 9, 2)


def build_rows(seed: int = 20261205):
    rng = random.Random(seed)
    rows = []
    appointment_id = 9000000
    snapshot_date = date(2026, 12, 5)

    for year, monthly_volume in MONTHLY_VOLUME.items():
        last_month = snapshot_date.month if year == snapshot_date.year else 12
        for month in range(1, last_month + 1):
            days_in_month = calendar.monthrange(year, month)[1]
            clinic_days = [
                date(year, month, day)
                for day in range(1, days_in_month + 1)
                if date(year, month, day).weekday() < 6
                and date(year, month, day) <= snapshot_date
            ]
            if not clinic_days:
                continue
            volume = monthly_volume
            if year == snapshot_date.year and month == snapshot_date.month:
                volume = max(1, round(monthly_volume * len(clinic_days) / 26))

            for _ in range(volume):
                appointment_id += 1
                day = rng.choice(clinic_days)
                hour = rng.choices(HOURS, weights=HOUR_WEIGHTS, k=1)[0]
                start = datetime.combine(day, time(hour, rng.choice((0, 30))))
                end = start + timedelta(minutes=60)
                status_id = rng.choices(
                    [status_id for status_id, _ in STATUSES],
                    weights=PAST_STATUS_WEIGHTS,
                    k=1,
                )[0]
                client_id = rng.randint(1001, 1150)
                room_id = rng.randint(1, 4)
                rows.append(
                    (
                        appointment_id,
                        start.strftime("%Y-%m-%d %H:%M:%S"),
                        end.strftime("%Y-%m-%d %H:%M:%S"),
                        client_id,
                        room_id,
                        status_id,
                    )
                )
    return rows


def render_backup(rows):
    generated_at = datetime(2026, 12, 7, 0, 15, tzinfo=timezone.utc)
    lines = [
        "-- Tao Tenshin - arquivo sintetico para demonstracao do dashboard.",
        "-- Todos os agendamentos, IDs de cliente e salas deste arquivo sao ficticios.",
        "-- Este arquivo nao contem nomes, contatos, enderecos ou observacoes pessoais.",
        "-- NAO EXECUTAR nem restaurar em banco: arquivo exclusivo para ETL de demonstracao.",
        f"-- Gerado em : {generated_at.isoformat().replace('+00:00', 'Z')}",
        f"-- Agendamentos sinteticos : {len(rows)}",
        "",
        "INSERT INTO `status` (`id`,`nome`) VALUES",
    ]
    lines.extend(
        f"({status_id},'{name}')" + ("," if index < len(STATUSES) - 1 else ";")
        for index, (status_id, name) in enumerate(STATUSES)
    )
    lines.extend(
        [
            "",
            "INSERT INTO `agendamento` (`id`,`data_hora_inicio`,`data_hora_fim`,`observacao`,`fkCliente`,`fkSala`,`fkStatus`) VALUES",
        ]
    )
    for index, row in enumerate(rows):
        appointment_id, starts_at, ends_at, client_id, room_id, status_id = row
        suffix = ";" if index == len(rows) - 1 else ","
        lines.append(
            f"({appointment_id},'{starts_at}','{ends_at}',NULL,"
            f"{client_id},{room_id},{status_id}){suffix}"
        )
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("samples/backup-agendamentos-historico-sintetico.sql"),
    )
    args = parser.parse_args()
    rows = build_rows()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render_backup(rows), encoding="utf-8", newline="\n")
    print(f"Generated {len(rows)} synthetic appointments: {args.output}")


if __name__ == "__main__":
    main()

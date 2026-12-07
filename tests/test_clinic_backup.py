import io
import json
import os
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from scripts import clinic_backup


SNAPSHOT_1 = """
-- Gerado em : 2025-01-08T10:00:00Z
INSERT INTO `status` (`id`,`nome`) VALUES
(1,'Agendado'),
(2,'Concluído'),
(3,'Cancelado'),
(4,'Não Compareceu');
INSERT INTO `agendamento` (`id`,`data_hora_inicio`,`data_hora_fim`,`observacao`,`fkCliente`,`fkSala`,`fkStatus`) VALUES
(10,'2025-01-08 09:00','2025-01-08 09:30','anotação privada',97,1,1),
(11,'2025-01-09 10:00','2025-01-09 10:30',NULL,98,2,3);
INSERT INTO `usuario` (`id`,`nome`,`telefone`,`email`,`senha`,`data_nascimento`,`ativo`,`fkEndereco`) VALUES
(1,'Nome Privado','11999999999','privado@example.com','hash-nao-exportar','1990-01-01',1,1);
"""

SNAPSHOT_2 = """
-- Gerado em : 2025-01-15T10:00:00Z
INSERT INTO `status` (`id`,`nome`) VALUES
(1,'Agendado'),
(2,'Concluído'),
(3,'Cancelado'),
(4,'Não Compareceu');
INSERT INTO `agendamento` (`id`,`data_hora_inicio`,`data_hora_fim`,`observacao`,`fkCliente`,`fkSala`,`fkStatus`) VALUES
(10,'2025-01-08 09:00','2025-01-08 09:30','outra anotação privada',97,1,2),
(11,'2025-01-09 10:00','2025-01-09 10:30',NULL,98,2,3),
(12,'2025-01-16 14:00','2025-01-16 14:30',NULL,97,2,4);
"""


class ClinicBackupTests(unittest.TestCase):
    def test_merges_snapshots_and_uses_latest_booking_status(self):
        result = clinic_backup.aggregate_snapshots(
            [
                {"key": "older.sql", "source": SNAPSHOT_1},
                {"key": "newer.sql", "source": SNAPSHOT_2},
            ]
        )

        self.assertEqual(result["schema_version"], 2)
        self.assertEqual(result["source_files"], 2)
        self.assertEqual(result["latest_snapshot_at"], "2025-01-15T10:00:00Z")
        self.assertEqual(
            result["monthly"],
            [
                {
                    "period_month": "2025-01-01",
                    "total_bookings": 3,
                    "completed_bookings": 1,
                    "cancelled_bookings": 1,
                    "no_show_bookings": 1,
                    "open_bookings": 0,
                    "unique_clients": 2,
                }
            ],
        )
        self.assertEqual(result["weekdays"][0]["weekday"], 2)
        self.assertEqual(result["weekdays"][0]["total_bookings"], 1)
        self.assertEqual(
            sum(row["total_bookings"] for row in result["hours"]), 3
        )
        self.assertEqual(
            sum(row["total_bookings"] for row in result["rooms"]), 3
        )
        serialized = json.dumps(result, ensure_ascii=False)
        for excluded_value in (
            "Nome Privado",
            "11999999999",
            "privado@example.com",
            "hash-nao-exportar",
            "anotação privada",
            "outra anotação privada",
            "97",
            "98",
            "average_duration_minutes",
            "service_revenue",
        ):
            self.assertNotIn(excluded_value, serialized)

    def test_statuses_distinguish_no_show_cancellation_and_open(self):
        result = clinic_backup.aggregate_dump(SNAPSHOT_1)
        monthly = result["monthly"][0]

        self.assertEqual(monthly["cancelled_bookings"], 1)
        self.assertEqual(monthly["no_show_bookings"], 0)
        self.assertEqual(monthly["open_bookings"], 1)

    def test_rejects_dump_without_appointment_table(self):
        with self.assertRaisesRegex(ValueError, "agendamento table"):
            clinic_backup.aggregate_dump("INSERT INTO `status` VALUES (1,'Ativo');")

    def test_empty_snapshot_collection_resets_aggregate(self):
        self.assertEqual(
            clinic_backup.aggregate_snapshots([]),
            {
                "schema_version": 2,
                "source_files": 0,
                "latest_snapshot_at": None,
                "monthly": [],
                "weekdays": [],
                "hours": [],
                "rooms": [],
            },
        )

    def test_synthetic_sample_contains_many_pii_free_historical_appointments(self):
        sample_path = (
            Path(__file__).parent.parent
            / "samples"
            / "backup-agendamentos-historico-sintetico.sql"
        )
        source = sample_path.read_text(encoding="utf-8")
        result = clinic_backup.aggregate_dump(source)
        total_bookings = sum(row["total_bookings"] for row in result["monthly"])

        self.assertGreaterEqual(total_bookings, 3000)
        self.assertEqual(result["monthly"][0]["period_month"], "2019-01-01")
        self.assertEqual(result["monthly"][-1]["period_month"], "2026-12-01")
        self.assertIn("ficticios", source)
        for marker in ("@", "$2a$", "119999", "observacao pessoal"):
            self.assertNotIn(marker, source)

    def test_lambda_reads_every_sql_dump_and_writes_sanitized_aggregate(self):
        uploads = []

        class FakeBody(io.BytesIO):
            pass

        class FakeS3:
            def __init__(self):
                self.keys = {
                    "backups/agendamentos/older.sql": SNAPSHOT_1.encode("utf-8"),
                    "backups/agendamentos/newer.sql": SNAPSHOT_2.encode("utf-8"),
                }
                self.get_keys = []
                self.list_args = []

            def list_objects_v2(self, **kwargs):
                self.list_args.append(kwargs)
                if kwargs.get("ContinuationToken") == "page-2":
                    keys = ["backups/agendamentos/newer.sql"]
                    is_truncated = False
                else:
                    keys = ["backups/agendamentos/older.sql"]
                    is_truncated = True
                return {
                    "Contents": [
                        {
                            "Key": key,
                            "Size": len(self.keys[key]),
                            "LastModified": datetime(2025, 1, 15, tzinfo=timezone.utc),
                        }
                        for key in keys
                    ],
                    "IsTruncated": is_truncated,
                    "NextContinuationToken": "page-2" if is_truncated else None,
                }

            def get_object(self, **kwargs):
                self.get_keys.append(kwargs["Key"])
                value = self.keys[kwargs["Key"]]
                return {"ContentLength": len(value), "Body": FakeBody(value)}

            def put_object(self, **kwargs):
                uploads.append(kwargs)

        client = FakeS3()
        event = {
            "Records": [
                {
                    "s3": {
                        "bucket": {"name": "backup-bucket"},
                        "object": {"key": "backups%2Fagendamentos%2Fnewer.sql"},
                    }
                }
            ]
        }
        with patch.object(clinic_backup, "_s3_client", return_value=client):
            with patch.dict(
                os.environ,
                {
                    "BACKUP_BUCKET": "backup-bucket",
                    "ANALISE_BUCKET": "analytics-bucket",
                    "BUCKET_OWNER_ACCOUNT_ID": "123456789012",
                },
            ):
                result = clinic_backup.lambda_handler(event, None)

        self.assertEqual(
            result,
            {
                "processed": [
                    {
                        "key": clinic_backup.OUTPUT_KEY,
                        "appointments": 3,
                        "source_files": 2,
                    }
                ]
            },
        )
        self.assertEqual(
            client.list_args[0],
            {
                "Bucket": "backup-bucket",
                "Prefix": "backups/agendamentos/",
                "ExpectedBucketOwner": "123456789012",
            },
        )
        self.assertEqual(client.list_args[1]["ContinuationToken"], "page-2")
        self.assertEqual(
            set(client.get_keys),
            {"backups/agendamentos/older.sql", "backups/agendamentos/newer.sql"},
        )
        self.assertEqual(uploads[0]["Bucket"], "analytics-bucket")
        self.assertEqual(uploads[0]["Key"], clinic_backup.OUTPUT_KEY)
        saved = json.loads(uploads[0]["Body"])
        self.assertEqual(saved["monthly"][0]["total_bookings"], 3)
        self.assertNotIn("Nome Privado", uploads[0]["Body"].decode("utf-8"))

    def test_handler_does_not_rebuild_for_unrelated_object(self):
        event = {
            "Records": [
                {
                    "s3": {
                        "bucket": {"name": "backup-bucket"},
                        "object": {"key": "backups%2Fother%2Ffile.sql"},
                    }
                }
            ]
        }
        with patch.object(clinic_backup, "_s3_client") as create_client:
            with patch.dict(
                os.environ,
                {
                    "BACKUP_BUCKET": "backup-bucket",
                    "ANALISE_BUCKET": "analytics-bucket",
                    "BUCKET_OWNER_ACCOUNT_ID": "123456789012",
                },
            ):
                result = clinic_backup.lambda_handler(event, None)

        self.assertEqual(result, {"processed": []})
        create_client.assert_called_once()

    def test_removed_sql_file_rebuilds_empty_aggregate(self):
        uploads = []

        class FakeS3:
            def list_objects_v2(self, **kwargs):
                return {"Contents": [], "IsTruncated": False}

            def put_object(self, **kwargs):
                uploads.append(kwargs)

        event = {
            "Records": [
                {
                    "eventName": "ObjectRemoved:DeleteMarkerCreated",
                    "s3": {
                        "bucket": {"name": "backup-bucket"},
                        "object": {"key": "backups%2Fagendamentos%2Fdeleted.sql"},
                    },
                }
            ]
        }
        with patch.object(clinic_backup, "_s3_client", return_value=FakeS3()):
            with patch.dict(
                os.environ,
                {
                    "BACKUP_BUCKET": "backup-bucket",
                    "ANALISE_BUCKET": "analytics-bucket",
                    "BUCKET_OWNER_ACCOUNT_ID": "123456789012",
                },
            ):
                result = clinic_backup.lambda_handler(event, None)

        self.assertEqual(
            result,
            {
                "processed": [
                    {
                        "key": clinic_backup.OUTPUT_KEY,
                        "appointments": 0,
                        "source_files": 0,
                    }
                ]
            },
        )
        self.assertEqual(
            json.loads(uploads[0]["Body"]),
            clinic_backup.aggregate_snapshots([]),
        )


if __name__ == "__main__":
    unittest.main()

import io
import json
import os
import unittest
from unittest.mock import patch

from scripts import clinic_backup


FIXTURE = """
INSERT INTO `status` (`id`,`nome`) VALUES
(1,'Concluído'),
(2,'Cancelado');
INSERT INTO `servico` (`id`,`nome`,`valor`,`descricao`,`tempoMedio`) VALUES
(3,'Serviço Financeiro','50.00','descrição privada não exportada',30);
INSERT INTO `agendamento` (`id`,`data_hora_inicio`,`data_hora_fim`,`observacao`,`fkCliente`,`fkSala`,`fkStatus`) VALUES
(10,'2025-01-08 09:00','2025-01-08 09:30','anotação privada',99,1,1),
(11,'2025-02-10 10:00:00','2025-02-10 10:45:00','outro texto privado',98,1,2);
INSERT INTO `atendimento_servico` (`id`,`valor_unitario`,`fkServico`,`fkAgendamento`,`descricao`,`observacoes`) VALUES
(1,50.00,3,10,'detalhe privado',NULL),
(2,45.00,3,11,'outro detalhe privado',NULL);
INSERT INTO `usuario` (`id`,`nome`,`telefone`,`email`,`senha`,`data_nascimento`,`ativo`,`fkEndereco`) VALUES
(1,'Nome Privado','11999999999','privado@example.com','hash-nao-exportar','1990-01-01',1,1);
"""


class ClinicBackupTests(unittest.TestCase):
    def test_aggregate_contains_only_monthly_booking_counts(self):
        result = clinic_backup.aggregate_dump(FIXTURE)

        self.assertEqual(
            result["monthly"],
            [
                {
                    "period_month": "2025-01-01",
                    "total_bookings": 1,
                    "completed_bookings": 1,
                    "cancelled_bookings": 0,
                    "other_bookings": 0,
                },
                {
                    "period_month": "2025-02-01",
                    "total_bookings": 1,
                    "completed_bookings": 0,
                    "cancelled_bookings": 1,
                    "other_bookings": 0,
                },
            ],
        )
        self.assertEqual(set(result), {"schema_version", "monthly"})
        serialized = json.dumps(result, ensure_ascii=False)
        for excluded_value in (
            "Nome Privado",
            "11999999999",
            "privado@example.com",
            "hash-nao-exportar",
            "anotação privada",
            "descrição privada",
            "50.00",
            "Serviço Financeiro",
            "average_duration_minutes",
            "service_revenue",
        ):
            self.assertNotIn(excluded_value, serialized)

    def test_rejects_dump_without_appointment_table(self):
        with self.assertRaisesRegex(ValueError, "agendamento table"):
            clinic_backup.aggregate_dump("INSERT INTO `status` VALUES (1,'Ativo');")

    def test_handler_reads_dump_and_writes_only_aggregate(self):
        uploads = []

        class FakeBody(io.BytesIO):
            def close(self):
                super().close()

        class FakeS3:
            def get_object(self, **kwargs):
                self.get_args = kwargs
                return {
                    "ContentLength": len(FIXTURE.encode("utf-8")),
                    "Body": FakeBody(FIXTURE.encode("utf-8")),
                }

            def put_object(self, **kwargs):
                uploads.append(kwargs)

        client = FakeS3()
        event = {
            "Records": [
                {
                    "s3": {
                        "bucket": {"name": "backup-bucket"},
                        "object": {
                            "key": "backups%2Fagendamentos%2Fhistorico.sql",
                            "versionId": "version-1",
                        },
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
            {"processed": [{"key": clinic_backup.OUTPUT_KEY, "appointments": 2}]},
        )
        self.assertEqual(client.get_args["VersionId"], "version-1")
        self.assertEqual(uploads[0]["Bucket"], "analytics-bucket")
        self.assertEqual(uploads[0]["Key"], clinic_backup.OUTPUT_KEY)
        saved = json.loads(uploads[0]["Body"])
        self.assertEqual(saved, clinic_backup.aggregate_dump(FIXTURE))
        self.assertNotIn("50.00", uploads[0]["Body"].decode("utf-8"))


if __name__ == "__main__":
    unittest.main()

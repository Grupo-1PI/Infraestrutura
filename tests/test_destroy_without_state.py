import os
import unittest
from unittest.mock import patch

from scripts import destroy_without_state


class DestroyWithoutStateTests(unittest.TestCase):
    def test_project_tag_filter_uses_exact_names(self):
        self.assertEqual(
            destroy_without_state.tagged_filter("frontend-1", "frontend-2"),
            "Name=tag:Name,Values=frontend-1,frontend-2",
        )

    def test_refuses_to_clean_when_aws_account_differs(self):
        with patch.dict(
            os.environ,
            {
                "AWS_ACCOUNT_ID": "512050706252",
                "GITHUB_RUN_ID": "12345",
                "GITHUB_RUN_ATTEMPT": "1",
            },
        ), patch.object(
            destroy_without_state, "aws_json", return_value={"Account": "000000000000"}
        ) as aws_json:
            with self.assertRaisesRegex(RuntimeError, "AWS account changed"):
                destroy_without_state.main()

        aws_json.assert_called_once_with("sts", "get-caller-identity")

    def test_rds_delete_uses_unique_preserved_snapshot_name(self):
        with patch.object(
            destroy_without_state,
            "aws_json",
            return_value={
                "DBInstances": [
                    {
                        "DBInstanceIdentifier": "rds-taotenshin-db",
                        "DBInstanceStatus": "available",
                    }
                ]
            },
        ), patch.object(destroy_without_state, "aws_command") as aws_command:
            destroy_without_state.delete_rds("rds-taotenshin-db-final-12345-1")

        delete_instance = aws_command.call_args_list[0].args
        self.assertEqual(delete_instance[:3], ("rds", "delete-db-instance", "--db-instance-identifier"))
        self.assertIn("--no-skip-final-snapshot", delete_instance)
        self.assertEqual(
            delete_instance[-1],
            "rds-taotenshin-db-final-12345-1",
        )


if __name__ == "__main__":
    unittest.main()

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import lab


class LabTests(unittest.TestCase):
    def test_parse_slave_status_requires_one_complete_row(self):
        result = lab.parse_slave_status(
            "Slave_IO_Running\tSlave_SQL_Running\tLast_SQL_Error\nYes\tYes\t\n"
        )
        self.assertEqual(result["Slave_IO_Running"], "Yes")
        self.assertEqual(result["Slave_SQL_Running"], "Yes")
        with self.assertRaises(lab.LabError):
            lab.parse_slave_status("Slave_IO_Running\n")
        with self.assertRaises(lab.LabError):
            lab.parse_slave_status("Slave_IO_Running\tSlave_SQL_Running\nYes\n")

    def test_sql_keeps_empty_status_columns(self):
        with patch.object(lab, "compose", return_value=type("Result", (), {"stdout": "A\tB\tC\n1\t2\t\n"})()):
            output = lab.sql("mariadb-replica", "SHOW SLAVE STATUS", headers=True)
        self.assertEqual(output, "A\tB\tC\n1\t2\t")

    def test_mac_docker_desktop_cli_fallback(self):
        with patch.object(lab.shutil, "which", return_value=None), \
             patch.object(lab.Path, "is_file", return_value=True):
            self.assertEqual(lab.docker_cli(), "/Applications/Docker.app/Contents/Resources/bin/docker")

    def test_rpet_images_deduplicates_and_keeps_replica_override(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "targets.json"
            config.write_text(json.dumps({
                "schema_version": 1,
                "targets": [
                    {"id": "a", "adapter": "mysql-family", "options": {"source_image": "mariadb:10.11.20"}},
                    {"id": "b", "adapter": "mysql-family", "options": {
                        "source_image": "mariadb:10.11.20", "replica_image": "mariadb:11.4.12"
                    }},
                ],
            }), encoding="utf-8")
            self.assertEqual(lab.rpet_images(config), ["mariadb:10.11.20", "mariadb:11.4.12"])

    def test_smoke_rejects_unhealthy_replica_before_writing(self):
        with patch.object(lab, "sql", return_value="Slave_IO_Running\tSlave_SQL_Running\nNo\tYes") as fake_sql:
            with self.assertRaisesRegex(lab.LabError, "Slave_IO_Running=No"):
                lab.smoke_mariadb()
        self.assertEqual(fake_sql.call_count, 1)

    def test_smoke_requires_exact_replicated_marker(self):
        marker = "a" * 32
        seen_statements = []

        def fake_sql(service, statement, *, headers=False):
            seen_statements.append((service, statement))
            if statement == "SHOW SLAVE STATUS":
                return "Slave_IO_Running\tSlave_SQL_Running\nYes\tYes"
            if statement.startswith("SELECT marker"):
                return marker
            return ""

        with patch.object(lab, "sql", side_effect=fake_sql), patch.object(lab.uuid, "uuid4") as fake_uuid:
            fake_uuid.return_value.hex = marker
            lab.smoke_mariadb()
        self.assertTrue(any(service == "mariadb-primary" and marker in statement for service, statement in seen_statements))
        self.assertTrue(any(service == "mariadb-replica" and statement.startswith("SELECT marker") for service, statement in seen_statements))


if __name__ == "__main__":
    unittest.main()

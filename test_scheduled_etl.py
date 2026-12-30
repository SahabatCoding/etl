"""Uji peluncur Windows tanpa jaringan dan tanpa mengubah .env."""
import os
import subprocess
import tempfile
import unittest
import venv
import shutil
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

import date_control
import scheduled_etl as runner


class ScheduledTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, APP_ENV="development", DB_ENV="production", DRY_RUN="false",
                                     REPLACE_PARTITION="true", TIMEZONE="Asia/Jakarta"))
        self.enterContext(patch("config.load_environment"))

    def test_safe_defaults_and_exit(self):
        with patch("main.main", return_value=130) as execute:
            self.assertEqual(runner.run([]), 130)
            execute.assert_called_once_with()
        self.assertEqual(os.environ["APP_ENV"], "production")
        self.assertEqual(os.environ["DB_ENV"], "development")
        self.assertEqual(os.environ["DRY_RUN"], "true")
        self.assertEqual(os.environ["REPLACE_PARTITION"], "false")

    def test_only_explicit_commit(self):
        with patch("main.main", return_value=0) as execute, self.assertLogs(level="ERROR"):
            self.assertEqual(runner.run(["--committ"]), 2)
            execute.assert_not_called()
            self.assertEqual(runner.run(["--commit"]), 0)
            self.assertEqual(os.environ["DRY_RUN"], "false")
            self.assertEqual(os.environ["REPLACE_PARTITION"], "false")

    def test_simulation_and_rollover(self):
        with patch.object(date_control, "datetime") as clock, patch("main.main") as execute, \
                patch("scheduled_etl.time.sleep"), self.assertLogs(level="INFO") as logs:
            clock.now.side_effect = [datetime(2028, 3, 1), datetime(2027, 1, 1)]
            self.assertEqual(runner.run(["--simulate"]), 0)
            self.assertEqual(runner.run(["--simulate"]), 0)
            execute.assert_not_called()
        self.assertIn("2028-02-29", str(logs.output))
        self.assertIn("2026-12-31", str(logs.output))

    def test_retention(self):
        with tempfile.TemporaryDirectory() as path:
            folder = Path(path)
            kept = {"etl_20261130.log", "etl_20261230.log", "etl_20260231.log",
                    "other_20261101.log", "etl_20260101.log.bak"}
            for name in kept | {"etl_20261129.log"}:
                (folder / name).touch()
            runner.cleanup(folder, date(2026, 12, 30))
            self.assertEqual({p.name for p in folder.iterdir()}, kept)

    @unittest.skipUnless(os.name == "nt", "Batch Windows")
    def test_batch_from_other_directory(self):
        root = Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as cwd:
            project = Path(cwd) / "ETL test"
            venv.EnvBuilder().create(project / ".venv")
            for name in ("run_etl.bat", "scheduled_etl.py"):
                shutil.copy(root / name, project)
            (project / "main.py").write_text(
                "import logging\n"
                "def main():\n"
                "    logging.getLogger('driver').error('secret')\n"
                "    return 130\n")
            for args, code in [(["--invalid"], 2), ([], 130)]:
                result = subprocess.run([str(project / "run_etl.bat"), *args], cwd=cwd,
                                        capture_output=True, timeout=20)
                self.assertEqual(result.returncode, code, result.stderr)
            log, = (project / "logs").glob("etl_*.log")
            self.assertIn("Exit code 2", log.read_text())
            self.assertIn("Exit code 130", log.read_text())
            self.assertNotIn("secret", log.read_text())
            self.assertEqual(os.environ["APP_ENV"], "development")

import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock, patch

import backup


class BackupTests(unittest.TestCase):
    def test_pruning_only_removes_expired_archive_bundles(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for day in ("2026-09-01", "2026-11-14"):
                bundle = root / ("abc-" + day)
                bundle.mkdir()
                (bundle / "database.dump").touch()
                (bundle / "sha256").touch()
            (root / "unrelated").mkdir()
            backup.prune(root, (1, 1, 1))
            self.assertEqual({item.name for item in root.iterdir()}, {"unrelated", "abc-2026-11-14"})

    def test_daily_weekly_monthly_latest(self):
        days = [date(2026, 11, 14) - timedelta(days=i) for i in range(400)]
        keep = backup.retained(days, 7, 4, 6)
        self.assertEqual(keep, set(days[:7]) | {
            date(2026, 11, 1), date(2026, 10, 25), date(2026, 10, 31),
            date(2026, 9, 30), date(2026, 8, 31), date(2026, 7, 31), date(2026, 6, 30)})

    def test_configuration_failure_precedes_dump_and_alerts(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(
            "os.environ", {"ABC_BACKUP_PRIMARY_DIR": directory, "ABC_BACKUP_REPLICA_DIR": directory}
        ), patch.object(backup, "publish") as publish, patch.object(backup, "alert", return_value=True) as alert:
            (Path(directory) / "backup.json").write_text("{corrupt")
            self.assertEqual(backup.run(Path(directory)), 1)
            publish.assert_not_called()
            alert.assert_called_once()

    def test_only_enrolled_recipient_receives_failure(self):
        import runpy
        modules = {name: ModuleType(name) for name in (
            "abc_api", "abc_api.notifications", "abc_api.telegram_transport")}
        notifications = modules["abc_api.notifications"]
        notifications.settings = lambda: SimpleNamespace(enabled=True, configured=True, identity="a", token="x", chat_id="1")
        notifications.database = MagicMock()
        result = notifications.database.return_value.__enter__.return_value.execute.return_value
        modules["abc_api.telegram_transport"].Telegram = telegram = MagicMock()
        with patch.dict(sys.modules, modules):
            notify = runpy.run_path(str(backup.ROOT / "infra/backup/alert.py"))["notify"]
            for state in (None, {"identity": "old", "enrolled": True}, {"identity": "a", "enrolled": False}):
                result.fetchone.return_value = state
                self.assertFalse(notify())
            telegram.assert_not_called()
            result.fetchone.return_value = {"identity": "a", "enrolled": True}
            self.assertTrue(notify())
            self.assertEqual(telegram.return_value.send.call_args.args[0], "1")


if __name__ == "__main__":
    unittest.main()

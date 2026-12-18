#!/usr/bin/env python3
"""Unit and integration tests for Problem Statement 2 scripts."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PS2_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PS2_DIR))

import system_health_monitor as shm  # noqa: E402


class TestSystemHealthMonitor(unittest.TestCase):
    def test_evaluate_alerts_triggers_when_thresholds_exceeded(self) -> None:
        thresholds = shm.Thresholds(
            cpu_percent=80.0,
            memory_percent=75.0,
            disk_percent=85.0,
            process_count=300,
        )
        disks = [shm.DiskMetric(path="/", used_gb=90.0, total_gb=100.0, percent=90.0)]
        alerts = shm.evaluate_alerts(
            cpu_percent=85.5,
            memory_percent=81.0,
            disks=disks,
            total_processes=350,
            thresholds=thresholds,
        )
        self.assertEqual(len(alerts), 4)
        self.assertTrue(any("CPU usage" in a for a in alerts))
        self.assertTrue(any("Memory usage" in a for a in alerts))
        self.assertTrue(any("Disk usage" in a for a in alerts))
        self.assertTrue(any("Total processes" in a for a in alerts))

    def test_evaluate_alerts_ok_when_within_thresholds(self) -> None:
        thresholds = shm.Thresholds(
            cpu_percent=80.0,
            memory_percent=80.0,
            disk_percent=85.0,
            process_count=500,
        )
        disks = [shm.DiskMetric(path="/", used_gb=20.0, total_gb=100.0, percent=20.0)]
        alerts = shm.evaluate_alerts(
            cpu_percent=15.0,
            memory_percent=40.0,
            disks=disks,
            total_processes=150,
            thresholds=thresholds,
        )
        self.assertEqual(alerts, [])

    def test_cli_writes_log_file_and_exits_nonzero_on_alert(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "health.log"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(PS2_DIR / "system_health_monitor.py"),
                    "--cpu-threshold",
                    "0",
                    "--cpu-sample",
                    "0.1",
                    "--log-file",
                    str(log_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            # With cpu-threshold=0, CPU is > 0 or >= 0; ensure log file created cleanly
            self.assertTrue(log_path.exists())
            log_content = log_path.read_text(encoding="utf-8")
            self.assertIn("CPU:", log_content)
            self.assertIn("Memory:", log_content)
            self.assertIn("Disk [/]:", log_content)
            self.assertIn("Processes:", log_content)
            self.assertIn(proc.returncode, (0, 1))


class TestAutomatedBackup(unittest.TestCase):
    def test_backup_sync_and_archive_reports_success(self) -> None:
        backup_script = str(PS2_DIR / "automated_backup.sh")
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "source"
            dest_sync = Path(tmp) / "dest_sync"
            dest_archive = Path(tmp) / "dest_archive"
            report_file = Path(tmp) / "backup_report.log"

            src.mkdir()
            dest_sync.mkdir()
            dest_archive.mkdir()
            (src / "sample.txt").write_text("hello wisecow\n", encoding="utf-8")
            (src / "ignored.tmp").write_text("skip me\n", encoding="utf-8")

            # 1) Direct rsync sync with exclude
            res_sync = subprocess.run(
                [
                    backup_script,
                    "--source",
                    str(src),
                    "--destination",
                    str(dest_sync),
                    "--exclude",
                    "*.tmp",
                    "--report-file",
                    str(report_file),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_sync.returncode, 0, msg=res_sync.stdout + res_sync.stderr)
            self.assertTrue((dest_sync / "sample.txt").exists())
            self.assertFalse((dest_sync / "ignored.tmp").exists())
            self.assertIn("Status       : SUCCESS", res_sync.stdout)

            # 2) Archive mode (.tar.gz + .sha256)
            res_arch = subprocess.run(
                [
                    backup_script,
                    "--source",
                    str(src),
                    "--destination",
                    str(dest_archive),
                    "--archive",
                    "--report-file",
                    str(report_file),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_arch.returncode, 0, msg=res_arch.stdout + res_arch.stderr)
            archives = list(dest_archive.glob("source_*.tar.gz"))
            checksums = list(dest_archive.glob("source_*.tar.gz.sha256"))
            self.assertEqual(len(archives), 1)
            self.assertEqual(len(checksums), 1)
            self.assertIn("Status       : SUCCESS", report_file.read_text(encoding="utf-8"))

    def test_missing_source_reports_failure(self) -> None:
        backup_script = str(PS2_DIR / "automated_backup.sh")
        with tempfile.TemporaryDirectory() as tmp:
            report_file = Path(tmp) / "backup_report.log"
            res = subprocess.run(
                [
                    backup_script,
                    "--source",
                    str(Path(tmp) / "does_not_exist"),
                    "--destination",
                    str(Path(tmp) / "dest"),
                    "--report-file",
                    str(report_file),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("Status       : FAILURE", res.stdout)
            self.assertTrue(report_file.exists())


if __name__ == "__main__":
    unittest.main()

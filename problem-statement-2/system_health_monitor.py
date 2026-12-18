#!/usr/bin/env python3
"""Linux System Health Monitoring Script.

Checks CPU usage, memory usage, disk space, and running processes against
predefined thresholds and logs alerts to both console and a log file.
"""

from __future__ import annotations

import argparse
import logging
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class Thresholds:
    cpu_percent: float = 80.0
    memory_percent: float = 80.0
    disk_percent: float = 85.0
    process_count: int = 500


@dataclass(frozen=True)
class DiskMetric:
    path: str
    used_gb: float
    total_gb: float
    percent: float


@dataclass(frozen=True)
class HealthReport:
    cpu_percent: float
    load_avg: tuple[float, float, float]
    memory_percent: float
    memory_used_gb: float
    memory_total_gb: float
    disks: list[DiskMetric]
    total_processes: int
    running_processes: int
    top_processes: list[str]
    alerts: list[str]


def setup_logger(log_file: Path | None) -> logging.Logger:
    """Configure logger for console and optional log file output."""
    logger = logging.getLogger("system_health_monitor")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    logger.propagate = False

    formatter = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    return logger


def _read_cpu_times() -> tuple[int, int]:
    """Read aggregate (idle_time, total_time) from /proc/stat."""
    with open("/proc/stat", "r", encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("cpu "):
                parts = [int(val) for val in line.split()[1:]]
                idle = parts[3] + (parts[4] if len(parts) > 4 else 0)
                total = sum(parts)
                return idle, total
    raise RuntimeError("Could not find aggregate 'cpu' line in /proc/stat")


def get_cpu_usage(sample_seconds: float = 0.5) -> float:
    """Calculate CPU utilization percentage over a sampling interval."""
    idle_1, total_1 = _read_cpu_times()
    time.sleep(max(sample_seconds, 0.05))
    idle_2, total_2 = _read_cpu_times()

    total_delta = total_2 - total_1
    idle_delta = idle_2 - idle_1
    if total_delta <= 0:
        return 0.0
    usage = (1.0 - (idle_delta / total_delta)) * 100.0
    return round(max(0.0, min(usage, 100.0)), 2)


def get_memory_usage() -> tuple[float, float, float]:
    """Return (memory_percent, used_gb, total_gb) from /proc/meminfo."""
    meminfo: dict[str, int] = {}
    with open("/proc/meminfo", "r", encoding="utf-8") as fh:
        for line in fh:
            if ":" not in line:
                continue
            key, rest = line.split(":", 1)
            value_kb = int(rest.strip().split()[0])
            meminfo[key] = value_kb

    total_kb = meminfo.get("MemTotal", 0)
    if total_kb <= 0:
        raise RuntimeError("MemTotal not found or invalid in /proc/meminfo")

    if "MemAvailable" in meminfo:
        available_kb = meminfo["MemAvailable"]
    else:
        available_kb = (
            meminfo.get("MemFree", 0)
            + meminfo.get("Buffers", 0)
            + meminfo.get("Cached", 0)
        )

    used_kb = max(0, total_kb - available_kb)
    percent = round((used_kb / total_kb) * 100.0, 2)
    kb_to_gb = 1024.0 * 1024.0
    return percent, round(used_kb / kb_to_gb, 2), round(total_kb / kb_to_gb, 2)


def get_disk_usage(paths: Iterable[str]) -> list[DiskMetric]:
    """Collect disk usage statistics for each requested mount path."""
    metrics: list[DiskMetric] = []
    bytes_to_gb = 1024.0 ** 3
    for path in paths:
        usage = shutil.disk_usage(path)
        percent = round((usage.used / usage.total) * 100.0, 2) if usage.total else 0.0
        metrics.append(
            DiskMetric(
                path=path,
                used_gb=round(usage.used / bytes_to_gb, 2),
                total_gb=round(usage.total / bytes_to_gb, 2),
                percent=percent,
            )
        )
    return metrics


def get_process_metrics(top_n: int = 5) -> tuple[int, int, list[str]]:
    """Return (total_processes, running_processes, top_cpu_process_lines)."""
    running_processes = 0
    with open("/proc/stat", "r", encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("procs_running "):
                running_processes = int(line.split()[1])
                break

    total_processes = sum(1 for entry in os.scandir("/proc") if entry.name.isdigit())

    top_processes: list[str] = []
    result = subprocess.run(
        ["ps", "-eo", "pid,comm,%cpu,%mem", "--sort=-%cpu"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode == 0:
        lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
        # Skip header and take top N entries
        top_processes = lines[1 : 1 + top_n]

    return total_processes, running_processes, top_processes


def evaluate_alerts(
    cpu_percent: float,
    memory_percent: float,
    disks: list[DiskMetric],
    total_processes: int,
    thresholds: Thresholds,
) -> list[str]:
    """Compare collected metrics against configured thresholds."""
    alerts: list[str] = []
    if cpu_percent > thresholds.cpu_percent:
        alerts.append(
            f"ALERT: CPU usage {cpu_percent:.1f}% exceeds threshold {thresholds.cpu_percent:.1f}%"
        )
    if memory_percent > thresholds.memory_percent:
        alerts.append(
            f"ALERT: Memory usage {memory_percent:.1f}% exceeds threshold {thresholds.memory_percent:.1f}%"
        )
    for disk in disks:
        if disk.percent > thresholds.disk_percent:
            alerts.append(
                f"ALERT: Disk usage on '{disk.path}' is {disk.percent:.1f}% "
                f"(exceeds threshold {thresholds.disk_percent:.1f}%)"
            )
    if total_processes > thresholds.process_count:
        alerts.append(
            f"ALERT: Total processes ({total_processes}) exceeds threshold ({thresholds.process_count})"
        )
    return alerts


def collect_health_report(
    thresholds: Thresholds,
    disk_paths: list[str],
    cpu_sample_seconds: float,
    top_n: int,
) -> HealthReport:
    """Gather all system health metrics and evaluate threshold alerts."""
    cpu_percent = get_cpu_usage(sample_seconds=cpu_sample_seconds)
    load_avg = os.getloadavg()
    mem_percent, mem_used_gb, mem_total_gb = get_memory_usage()
    disks = get_disk_usage(disk_paths)
    total_procs, running_procs, top_procs = get_process_metrics(top_n=top_n)
    alerts = evaluate_alerts(
        cpu_percent=cpu_percent,
        memory_percent=mem_percent,
        disks=disks,
        total_processes=total_procs,
        thresholds=thresholds,
    )
    return HealthReport(
        cpu_percent=cpu_percent,
        load_avg=load_avg,
        memory_percent=mem_percent,
        memory_used_gb=mem_used_gb,
        memory_total_gb=mem_total_gb,
        disks=disks,
        total_processes=total_procs,
        running_processes=running_procs,
        top_processes=top_procs,
        alerts=alerts,
    )


def log_report(logger: logging.Logger, report: HealthReport) -> None:
    """Emit structured metrics and any threshold alerts via the logger."""
    logger.info(
        "CPU: %.2f%% (load avg: %.2f, %.2f, %.2f) | Memory: %.2f%% (%.2f/%.2f GiB) | "
        "Processes: %d total (%d running)",
        report.cpu_percent,
        report.load_avg[0],
        report.load_avg[1],
        report.load_avg[2],
        report.memory_percent,
        report.memory_used_gb,
        report.memory_total_gb,
        report.total_processes,
        report.running_processes,
    )
    for disk in report.disks:
        logger.info(
            "Disk [%s]: %.2f%% (%.2f/%.2f GiB)",
            disk.path,
            disk.percent,
            disk.used_gb,
            disk.total_gb,
        )
    if report.top_processes:
        logger.info("Top processes (PID COMMAND %%CPU %%MEM): %s", " ; ".join(report.top_processes))

    if report.alerts:
        for alert in report.alerts:
            logger.warning("%s", alert)
    else:
        logger.info("System health status: OK (all metrics within thresholds)")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Monitor Linux CPU, memory, disk, and process health against thresholds."
    )
    parser.add_argument("--cpu-threshold", type=float, default=80.0, help="CPU usage alert threshold %% (default: 80)")
    parser.add_argument("--mem-threshold", type=float, default=80.0, help="Memory usage alert threshold %% (default: 80)")
    parser.add_argument("--disk-threshold", type=float, default=85.0, help="Disk usage alert threshold %% (default: 85)")
    parser.add_argument("--proc-threshold", type=int, default=500, help="Total process count alert threshold (default: 500)")
    parser.add_argument(
        "--disk-path",
        action="append",
        dest="disk_paths",
        help="Mount path to check (repeatable; default: /)",
    )
    parser.add_argument("--cpu-sample", type=float, default=0.5, help="CPU sampling window in seconds (default: 0.5)")
    parser.add_argument("--top-n", type=int, default=5, help="Number of top CPU processes to log (default: 5)")
    parser.add_argument(
        "--log-file",
        type=Path,
        default=Path("logs/system_health.log"),
        help="Log file path (default: logs/system_health.log)",
    )
    parser.add_argument("--no-log-file", action="store_true", help="Log to console only")
    parser.add_argument(
        "--interval",
        type=float,
        default=0.0,
        help="Repeat check every N seconds (0 runs once and exits; default: 0)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    disk_paths = args.disk_paths if args.disk_paths else ["/"]
    thresholds = Thresholds(
        cpu_percent=args.cpu_threshold,
        memory_percent=args.mem_threshold,
        disk_percent=args.disk_threshold,
        process_count=args.proc_threshold,
    )
    logger = setup_logger(None if args.no_log_file else args.log_file)

    try:
        while True:
            report = collect_health_report(
                thresholds=thresholds,
                disk_paths=disk_paths,
                cpu_sample_seconds=args.cpu_sample,
                top_n=args.top_n,
            )
            log_report(logger, report)

            if args.interval <= 0:
                return 1 if report.alerts else 0
            time.sleep(args.interval)
    except KeyboardInterrupt:
        logger.info("Monitoring stopped by user.")
        return 0


if __name__ == "__main__":
    sys.exit(main())

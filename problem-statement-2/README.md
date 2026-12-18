# Problem Statement 2: DevOps Automation Scripts

This directory contains solutions for **Objective 1 (System Health Monitoring)** and **Objective 2 (Automated Backup Solution)**.

## 1. System Health Monitoring Script (`system_health_monitor.py`)

Monitors Linux CPU usage, memory usage, disk space, and running processes using `/proc` and standard utilities (Python 3 standard library only—no third-party dependencies). When any metric exceeds its configured threshold, an alert is logged to both the console and a log file.

### Usage

```bash
# Single check with default thresholds (CPU 80%, Memory 80%, Disk 85%, Processes 500)
./system_health_monitor.py

# Custom thresholds and multiple mount points
./system_health_monitor.py \
  --cpu-threshold 75 \
  --mem-threshold 80 \
  --disk-threshold 85 \
  --proc-threshold 400 \
  --disk-path / \
  --log-file logs/system_health.log

# Continuous monitoring every 60 seconds
./system_health_monitor.py --interval 60
```

Exit code is `0` when all metrics are within thresholds and `1` if one or more alerts are triggered.

---

## 2. Automated Backup Solution (`automated_backup.sh`)

Automates directory backups to a **remote server (`rsync` over `ssh`)** or **AWS S3 (`aws s3`)**, with optional compressed `.tar.gz` + `.sha256` archiving, dry-run support, and structured `SUCCESS`/`FAILURE` reporting to console and a report log file.

### Usage

```bash
# Sync directory to a remote server over SSH
./automated_backup.sh \
  --source /path/to/data \
  --destination user@remote-host:/backups/data \
  --target-type ssh \
  --ssh-key ~/.ssh/id_ed25519

# Create a timestamped .tar.gz + .sha256 archive and upload over SSH
./automated_backup.sh \
  --source /path/to/data \
  --destination user@remote-host:/backups/archives/ \
  --archive

# Sync directory to AWS S3
./automated_backup.sh \
  --source /path/to/data \
  --destination s3://my-backup-bucket/data \
  --target-type s3

# Dry-run preview
./automated_backup.sh -s /path/to/data -d user@remote-host:/backups/data --dry-run
```

### Automating with `cron`

```cron
# Run health check every 5 minutes
*/5 * * * * /home/gaurang/Desktop/Accuknox_Assessment/problem-statement-2/system_health_monitor.py --log-file /var/log/system_health.log

# Run nightly backup at 02:00 AM
0 2 * * * /home/gaurang/Desktop/Accuknox_Assessment/problem-statement-2/automated_backup.sh -s /data -d backup@remote:/backups/data -i /home/gaurang/.ssh/id_ed25519 -r /var/log/backup_report.log
```

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

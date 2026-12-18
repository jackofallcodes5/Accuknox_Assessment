# Accuknox DevOps Trainee Practical Assessment

This repository contains solutions for both Problem Statement 1 and Problem Statement 2.

## Repository Structure

```text
Accuknox_Assessment/
├── .github/workflows/ci-cd.yml   # GitHub Actions CI/CD for PS1 (Docker build/push + K8s CD) & PS2 tests
├── problem-statement-1/          # Containerized Wisecow app, Kubernetes manifests, TLS & scripts
└── problem-statement-2/          # System Health Monitor (Python) & Automated Backup Solution (Bash)
```

## Problem Statement 1: Wisecow on Kubernetes (Docker, K8s, TLS, CI/CD)

Located in [`problem-statement-1/`](problem-statement-1/):
- `wisecow.sh` — Wisecow application source
- `Dockerfile` & `.dockerignore` — Non-root Ubuntu 24.04 container image
- `k8s/` — Namespace, Deployment, ClusterIP Service, NGINX Ingress with TLS, `cert-manager` Issuer/Certificate, and `kind` config
- `scripts/generate-tls.sh` — Helper script to generate a self-signed `wisecow-tls` Kubernetes Secret
- `.github/workflows/ci-cd.yml` (at repo root) — Automated build & push to `ghcr.io` + Kubernetes CD via `KUBECONFIG` secret

See [`problem-statement-1/README.md`](problem-statement-1/README.md) for deployment and verification steps.

## Problem Statement 2: DevOps Automation Scripts (Objectives 1 & 2)

Located in [`problem-statement-2/`](problem-statement-2/):
- `system_health_monitor.py` — Monitors CPU, memory, disk, and processes against thresholds with console + file alerting
- `automated_backup.sh` — Automates directory backups via `rsync`/`ssh` or AWS S3 with structured `SUCCESS`/`FAILURE` reports
- `tests/test_ps2.py` — Unit and integration tests

See [`problem-statement-2/README.md`](problem-statement-2/README.md) for usage and test instructions.

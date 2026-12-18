#!/usr/bin/env bash
# Automated Backup Solution
# Backs up a specified directory to a remote SSH server (rsync/ssh) or AWS S3
# and writes a structured success/failure report to console and a report file.

set -uo pipefail

SCRIPT_NAME="$(basename "$0")"
START_TS="$(date '+%Y-%m-%d %H:%M:%S')"
START_EPOCH="$(date +%s)"
HOSTNAME_SHORT="$(hostname -s 2>/dev/null || hostname)"

SOURCE_DIR=""
DESTINATION=""
TARGET_TYPE="ssh"
SSH_PORT="22"
SSH_KEY=""
ARCHIVE_MODE=false
DRY_RUN=false
DELETE_EXTRAS=false
REPORT_FILE="logs/backup_report.log"
EXCLUDES=()

usage() {
  cat <<EOF
Usage: ${SCRIPT_NAME} -s <source_dir> -d <destination> [options]

Required:
  -s, --source <dir>          Local directory to back up
  -d, --destination <dest>    Remote destination:
                                - For ssh: user@host:/path/to/backup (or local path for rsync testing)
                                - For s3:  s3://bucket-name/prefix

Options:
  -t, --target-type <type>    Backup backend: 'ssh' (default) or 's3'
  -p, --ssh-port <port>       SSH port for ssh target (default: 22)
  -i, --ssh-key <key_path>    SSH private key file path
  -a, --archive               Create a compressed .tar.gz + .sha256 archive before upload
      --delete                Mirror deletions on destination (rsync --delete / aws s3 sync --delete)
      --exclude <pattern>     Exclude pattern (repeatable)
  -r, --report-file <path>    Report log output file (default: logs/backup_report.log)
  -n, --dry-run               Perform a trial run without writing remote changes
  -h, --help                  Show this help message
EOF
}

log_msg() {
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*"
}

write_report() {
  local status="$1"
  local summary="$2"
  local details="$3"
  local end_ts end_epoch duration

  end_ts="$(date '+%Y-%m-%d %H:%M:%S')"
  end_epoch="$(date +%s)"
  duration=$((end_epoch - START_EPOCH))

  mkdir -p "$(dirname "${REPORT_FILE}")"

  local report_block
  report_block=$(cat <<EOF
========================================================================
BACKUP OPERATION REPORT
========================================================================
Status       : ${status}
Mode         : $([ "${DRY_RUN}" = true ] && echo "DRY-RUN" || echo "LIVE")
Host         : ${HOSTNAME_SHORT}
Target Type  : ${TARGET_TYPE}
Source       : ${SOURCE_DIR}
Destination  : ${DESTINATION}
Archive Mode : ${ARCHIVE_MODE}
Started At   : ${START_TS}
Finished At  : ${end_ts}
Duration     : ${duration}s
Summary      : ${summary}
Details      :
${details}
========================================================================
EOF
)
  echo "${report_block}"
  echo "${report_block}" >> "${REPORT_FILE}"
}

require_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    return 1
  fi
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -s|--source)
      SOURCE_DIR="${2:-}"
      shift 2
      ;;
    -d|--destination)
      DESTINATION="${2:-}"
      shift 2
      ;;
    -t|--target-type)
      TARGET_TYPE="${2:-}"
      shift 2
      ;;
    -p|--ssh-port)
      SSH_PORT="${2:-}"
      shift 2
      ;;
    -i|--ssh-key)
      SSH_KEY="${2:-}"
      shift 2
      ;;
    -a|--archive)
      ARCHIVE_MODE=true
      shift
      ;;
    --delete)
      DELETE_EXTRAS=true
      shift
      ;;
    --exclude)
      EXCLUDES+=("${2:-}")
      shift 2
      ;;
    -r|--report-file)
      REPORT_FILE="${2:-}"
      shift 2
      ;;
    -n|--dry-run)
      DRY_RUN=true
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Error: Unknown option '$1'" >&2
      usage >&2
      exit 2
      ;;
  esac
done

# Validate inputs
if [[ -z "${SOURCE_DIR}" || -z "${DESTINATION}" ]]; then
  echo "Error: Both --source and --destination are required." >&2
  usage >&2
  exit 2
fi

if [[ ! -d "${SOURCE_DIR}" || ! -r "${SOURCE_DIR}" ]]; then
  write_report "FAILURE" "Source directory is missing or unreadable." "Path checked: ${SOURCE_DIR}"
  exit 1
fi

if [[ "${TARGET_TYPE}" != "ssh" && "${TARGET_TYPE}" != "s3" ]]; then
  write_report "FAILURE" "Unsupported target type '${TARGET_TYPE}'." "Allowed target types: ssh, s3"
  exit 2
fi

TMP_DIR=""
cleanup() {
  if [[ -n "${TMP_DIR}" && -d "${TMP_DIR}" ]]; then
    rm -rf "${TMP_DIR}"
  fi
}
trap cleanup EXIT

run_ssh_backup() {
  if ! require_cmd rsync; then
    write_report "FAILURE" "Required command 'rsync' is not installed." "Install rsync and retry."
    return 1
  fi

  local rsync_opts=(-az --stats --human-readable)
  local ssh_cmd=""
  if [[ "${DESTINATION}" == *":"* ]]; then
    if ! require_cmd ssh; then
      write_report "FAILURE" "Required command 'ssh' is not installed." "Install openssh-client and retry."
      return 1
    fi
    ssh_cmd="ssh -p ${SSH_PORT} -o BatchMode=yes -o ConnectTimeout=15"
    if [[ -n "${SSH_KEY}" ]]; then
      if [[ ! -r "${SSH_KEY}" ]]; then
        write_report "FAILURE" "SSH private key is missing or unreadable." "Key path: ${SSH_KEY}"
        return 1
      fi
      ssh_cmd="${ssh_cmd} -i ${SSH_KEY}"
    fi
    rsync_opts+=(-e "${ssh_cmd}")
  fi

  [[ "${DRY_RUN}" = true ]] && rsync_opts+=(--dry-run)
  [[ "${DELETE_EXTRAS}" = true ]] && rsync_opts+=(--delete)
  for pattern in "${EXCLUDES[@]}"; do
    rsync_opts+=(--exclude "${pattern}")
  done

  local output=""
  local rc=0

  if [[ "${ARCHIVE_MODE}" = true ]]; then
    if ! require_cmd tar; then
      write_report "FAILURE" "Required command 'tar' is not installed." "Install tar and retry."
      return 1
    fi
    TMP_DIR="$(mktemp -d)"
    local base_name stamp archive_file checksum_file
    base_name="$(basename "${SOURCE_DIR%/}")"
    stamp="$(date '+%Y%m%d_%H%M%S')"
    archive_file="${TMP_DIR}/${base_name}_${stamp}.tar.gz"
    checksum_file="${archive_file}.sha256"

    local tar_excludes=()
    for pattern in "${EXCLUDES[@]}"; do
      tar_excludes+=(--exclude="${pattern}")
    done

    log_msg "Creating compressed archive ${archive_file}..."
    if ! output="$(tar "${tar_excludes[@]}" -czf "${archive_file}" -C "$(dirname "${SOURCE_DIR%/}")" "${base_name}" 2>&1)"; then
      write_report "FAILURE" "Failed to create archive from source directory." "${output}"
      return 1
    fi
    sha256sum "${archive_file}" > "${checksum_file}"

    log_msg "Transferring archive to ${DESTINATION}..."
    output="$(rsync "${rsync_opts[@]}" "${archive_file}" "${checksum_file}" "${DESTINATION}" 2>&1)"
    rc=$?
  else
    log_msg "Syncing ${SOURCE_DIR%/}/ -> ${DESTINATION}..."
    output="$(rsync "${rsync_opts[@]}" "${SOURCE_DIR%/}/" "${DESTINATION}" 2>&1)"
    rc=$?
  fi

  if [[ ${rc} -eq 0 ]]; then
    local stats
    stats="$(echo "${output}" | grep -E 'Number of files|Total file size|Total transferred file size' || echo "${output}")"
    write_report "SUCCESS" "Backup completed via rsync (exit code 0)." "${stats}"
    return 0
  else
    write_report "FAILURE" "Backup failed during rsync transfer (exit code ${rc})." "${output}"
    return ${rc}
  fi
}

run_s3_backup() {
  if ! require_cmd aws; then
    write_report "FAILURE" "Required command 'aws' (AWS CLI) is not installed." "Install and configure awscli before using --target-type s3."
    return 1
  fi

  if [[ "${DESTINATION}" != s3://* ]]; then
    write_report "FAILURE" "Invalid S3 destination '${DESTINATION}'." "Destination must start with s3://"
    return 2
  fi

  local aws_opts=()
  [[ "${DRY_RUN}" = true ]] && aws_opts+=(--dryrun)
  for pattern in "${EXCLUDES[@]}"; do
    aws_opts+=(--exclude "${pattern}")
  done

  local output=""
  local rc=0

  if [[ "${ARCHIVE_MODE}" = true ]]; then
    TMP_DIR="$(mktemp -d)"
    local base_name stamp archive_file dest_prefix
    base_name="$(basename "${SOURCE_DIR%/}")"
    stamp="$(date '+%Y%m%d_%H%M%S')"
    archive_file="${TMP_DIR}/${base_name}_${stamp}.tar.gz"
    dest_prefix="${DESTINATION%/}"

    if ! output="$(tar -czf "${archive_file}" -C "$(dirname "${SOURCE_DIR%/}")" "${base_name}" 2>&1)"; then
      write_report "FAILURE" "Failed to create archive for S3 upload." "${output}"
      return 1
    fi

    log_msg "Uploading archive to ${dest_prefix}/..."
    output="$(aws s3 cp "${archive_file}" "${dest_prefix}/$(basename "${archive_file}")" "${aws_opts[@]}" 2>&1)"
    rc=$?
  else
    [[ "${DELETE_EXTRAS}" = true ]] && aws_opts+=(--delete)
    log_msg "Syncing ${SOURCE_DIR%/}/ to ${DESTINATION}..."
    output="$(aws s3 sync "${SOURCE_DIR%/}/" "${DESTINATION}" "${aws_opts[@]}" 2>&1)"
    rc=$?
  fi

  if [[ ${rc} -eq 0 ]]; then
    write_report "SUCCESS" "Backup completed to AWS S3 (exit code 0)." "${output:-Upload finished cleanly.}"
    return 0
  else
    write_report "FAILURE" "Backup failed during AWS S3 transfer (exit code ${rc})." "${output}"
    return ${rc}
  fi
}

case "${TARGET_TYPE}" in
  ssh) run_ssh_backup ;;
  s3)  run_s3_backup ;;
esac

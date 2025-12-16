#!/usr/bin/env bash
set -euo pipefail

ENV_FILE="../../.env"
OUTPUT_DIR="../../backups"
DATABASE_NAME=""

usage() {
  cat <<'USAGE'
Usage: ./export_db.sh [--env-file PATH] [--output-dir PATH] [--db-name NAME]

Creates a pg_dump backup using connection details from the project .env file.

Options:
  --env-file PATH     Path to .env file (default: ../../.env)
  --output-dir PATH   Directory to write the dump file (default: ../../backups)
  --db-name NAME      Override DB_NAME from .env
  -h, --help          Show this help message
USAGE
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --env-file)
      ENV_FILE="$2"
      shift 2
      ;;
    --output-dir)
      OUTPUT_DIR="$2"
      shift 2
      ;;
    --db-name)
      DATABASE_NAME="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage
      exit 1
      ;;
  esac
done

if [[ ! -f "$ENV_FILE" ]]; then
  echo "Unable to locate .env file at '$ENV_FILE'." >&2
  exit 1
fi

if ! command -v pg_dump >/dev/null 2>&1; then
  echo "pg_dump is not available on PATH. Install PostgreSQL client utilities and retry." >&2
  exit 1
fi

# shellcheck disable=SC1090
set -a
source "$ENV_FILE"
set +a

DB_HOST=${DB_HOST:-localhost}
DB_PORT=${DB_PORT:-5432}
DB_USER=${DB_USER:-postgres}
DB_PASSWORD=${DB_PASSWORD:-}

if [[ -z "$DB_PASSWORD" ]]; then
  echo "DB_PASSWORD is not defined in $ENV_FILE" >&2
  exit 1
fi

if [[ -z "$DATABASE_NAME" ]]; then
  DATABASE_NAME=${DB_NAME:-agentnomics}
fi

timestamp=$(date +"%Y%m%d-%H%M%S")
mkdir -p "$OUTPUT_DIR"
backup_file="${OUTPUT_DIR%/}/agentnomics-${timestamp}.dump"

echo "Creating backup: $backup_file"
export PGPASSWORD="$DB_PASSWORD"

pg_dump \
  -h "$DB_HOST" \
  -p "$DB_PORT" \
  -U "$DB_USER" \
  -d "$DATABASE_NAME" \
  -F c \
  --no-owner \
  --no-privileges \
  -f "$backup_file"

unset PGPASSWORD
echo "Backup completed successfully."
echo "Transfer '$backup_file' to the target machine and run restore_db.sh there."

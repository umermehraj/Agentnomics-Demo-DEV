#!/usr/bin/env bash
set -euo pipefail

ENV_FILE="../../.env"
PATCH_SQL="./post_restore_patch.sql"
DATABASE_NAME=""

usage() {
  cat <<'USAGE'
Usage: ./restore_db.sh --backup-file PATH [--env-file PATH] [--patch PATH] [--db-name NAME]

Drops and recreates the target database, restores from the provided dump, and
applies post_restore_patch.sql to normalise data.

Options:
  --backup-file PATH  (required) Path to pg_dump custom-format file
  --env-file PATH     Path to .env file (default: ../../.env)
  --patch PATH        SQL patch to apply after restore (default: ./post_restore_patch.sql)
  --db-name NAME      Override DB_NAME from .env
  -h, --help          Show this help
USAGE
}

BACKUP_FILE=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --backup-file)
      BACKUP_FILE="$2"
      shift 2
      ;;
    --env-file)
      ENV_FILE="$2"
      shift 2
      ;;
    --patch)
      PATCH_SQL="$2"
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

if [[ -z "$BACKUP_FILE" ]]; then
  echo "--backup-file is required." >&2
  usage
  exit 1
fi

if [[ ! -f "$BACKUP_FILE" ]]; then
  echo "Backup file '$BACKUP_FILE' not found." >&2
  exit 1
fi

if [[ ! -f "$ENV_FILE" ]]; then
  echo "Unable to locate .env file at '$ENV_FILE'." >&2
  exit 1
fi

if ! command -v pg_restore >/dev/null 2>&1; then
  echo "pg_restore is not available on PATH. Install PostgreSQL client utilities and retry." >&2
  exit 1
fi

if ! command -v psql >/dev/null 2>&1; then
  echo "psql is not available on PATH. Install PostgreSQL client utilities and retry." >&2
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

export PGPASSWORD="$DB_PASSWORD"

echo "Terminating existing connections to $DATABASE_NAME..."
psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d postgres -v ON_ERROR_STOP=1 \
  -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$DATABASE_NAME' AND pid <> pg_backend_pid();" >/dev/null

echo "Dropping existing database (if any)..."
psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d postgres -v ON_ERROR_STOP=1 \
  -c "DROP DATABASE IF EXISTS $DATABASE_NAME;" >/dev/null

echo "Creating database..."
psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d postgres -v ON_ERROR_STOP=1 \
  -c "CREATE DATABASE $DATABASE_NAME WITH TEMPLATE template0 ENCODING 'UTF8';" >/dev/null

echo "Restoring from $BACKUP_FILE..."
pg_restore \
  -h "$DB_HOST" \
  -p "$DB_PORT" \
  -U "$DB_USER" \
  -d "$DATABASE_NAME" \
  --clean \
  --if-exists \
  --no-owner \
  --no-privileges \
  "$BACKUP_FILE"

if [[ -f "$PATCH_SQL" ]]; then
  echo "Applying post-restore patch $PATCH_SQL..."
  psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DATABASE_NAME" -v ON_ERROR_STOP=1 -f "$PATCH_SQL"
else
  echo "Patch file '$PATCH_SQL' not found; skipping post-restore adjustments."
fi

unset PGPASSWORD
echo "Restore complete."

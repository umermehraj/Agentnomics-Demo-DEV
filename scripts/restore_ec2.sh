#!/usr/bin/env bash
# Interactive restore helper for EC2 (run on the EC2 host as ec2-user)
#
# What it does:
# - prompts for the dump path and db name (defaults provided)
# - creates a backup of the current DB (pg_dump -Fc)
# - stops app services if found (docker-compose, systemd, pm2) -- optional
# - restores using pg_restore (object-level clean by default)
# - restarts services and runs basic smoke checks
#
set -euo pipefail

echo "EC2 restore helper"

# defaults
DEFAULT_DUMP="/home/ec2-user/agentnomics_20251102_194836.dump"
DEFAULT_DB="agentnomics"
DEFAULT_APP_DIR="/home/ec2-user/Agentnomics-Demo"

read -r -p "Dump file path [${DEFAULT_DUMP}]: " DUMP_PATH
DUMP_PATH=${DUMP_PATH:-$DEFAULT_DUMP}
read -r -p "Target DB name [${DEFAULT_DB}]: " DB_NAME
DB_NAME=${DB_NAME:-$DEFAULT_DB}
read -r -p "Project/app dir (used to find docker-compose) [${DEFAULT_APP_DIR}]: " APP_DIR
APP_DIR=${APP_DIR:-$DEFAULT_APP_DIR}

if [[ ! -f "$DUMP_PATH" ]]; then
  echo "ERROR: dump file not found at $DUMP_PATH"
  exit 2
fi

TS=$(date +%Y%m%d_%H%M)
BACKUP_PATH="/home/ec2-user/${DB_NAME}_pre_restore_${TS}.dump"

echo "About to create a backup of database '$DB_NAME' to: $BACKUP_PATH"
read -r -p "Continue? [y/N]: " yn
if [[ "${yn,,}" != "y" ]]; then
  echo "Aborted by user. No changes made."
  exit 0
fi

echo "Creating pre-restore backup..."
sudo -u postgres pg_dump -Fc -f "$BACKUP_PATH" "$DB_NAME"
echo "Backup created: $BACKUP_PATH"

echo "Detecting and stopping app services (if any). This script will try docker-compose, systemd (agentnomics), and pm2."
read -r -p "Stop app services now? (recommended) [y/N]: " stopyn
if [[ "${stopyn,,}" == "y" ]]; then
  if [[ -f "${APP_DIR}/docker-compose.yml" ]]; then
    echo "Stopping docker-compose in $APP_DIR"
    (cd "$APP_DIR" && sudo docker-compose down) || echo "docker-compose down failed or not applicable"
  fi

  if systemctl --version >/dev/null 2>&1; then
    if systemctl list-units --type=service --all | grep -qi agentnomics; then
      echo "Stopping systemd service 'agentnomics'"
      sudo systemctl stop agentnomics || echo "Failed to stop agentnomics service (it may not exist)"
    fi
  fi

  if command -v pm2 >/dev/null 2>&1; then
    echo "Stopping pm2 processes"
    pm2 stop all || true
  fi
fi

echo "Terminating active DB connections to allow clean restore..."
sudo -u postgres psql -v ON_ERROR_STOP=1 -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='$DB_NAME' AND pid <> pg_backend_pid();"

echo "Choose restore mode: 1) object-level clean (safe) 2) drop & recreate DB (aggressive)"
read -r -p "Enter 1 or 2 (default 1): " mode
mode=${mode:-1}

if [[ "$mode" == "2" ]]; then
  echo "DROP & RECREATE selected. This will DROP the database and recreate it."
  read -r -p "Are you SURE you want to drop database '$DB_NAME'? This is destructive. [type DROP to confirm]: " confirm
  if [[ "$confirm" != "DROP" ]]; then
    echo "Confirmation failed. Exiting."
    exit 3
  fi

  # Drop and recreate
  sudo -u postgres psql -v ON_ERROR_STOP=1 -c "REVOKE CONNECT ON DATABASE \"${DB_NAME}\" FROM public;"
  sudo -u postgres psql -v ON_ERROR_STOP=1 -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='${DB_NAME}';"
  sudo -u postgres psql -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS \"${DB_NAME}\";"
  sudo -u postgres psql -v ON_ERROR_STOP=1 -c "CREATE DATABASE \"${DB_NAME}\" OWNER postgres;"

  echo "Restoring dump into newly created database $DB_NAME"
  sudo -u postgres pg_restore -d "$DB_NAME" --no-owner --no-acl "$DUMP_PATH" -v
else
  echo "Object-level clean & restore selected (recommended)."
  sudo -u postgres pg_restore -d "$DB_NAME" --clean --if-exists --no-owner --no-acl "$DUMP_PATH" -v
fi

echo "Restore finished. Starting app services that were stopped..."
if [[ -f "${APP_DIR}/docker-compose.yml" ]]; then
  echo "Starting docker-compose in $APP_DIR"
  (cd "$APP_DIR" && sudo docker-compose up -d) || echo "docker-compose up failed or not applicable"
fi

if systemctl --version >/dev/null 2>&1; then
  if systemctl list-units --type=service --all | grep -qi agentnomics; then
    echo "Starting systemd service 'agentnomics'"
    sudo systemctl start agentnomics || echo "Failed to start agentnomics service"
  fi
fi

if command -v pm2 >/dev/null 2>&1; then
  echo "Starting pm2 processes (if any were previously stopped)"
  pm2 start all || true
fi

echo "Running basic verification queries..."
sudo -u postgres psql -d "$DB_NAME" -c "SELECT now();"
sudo -u postgres psql -d "$DB_NAME" -c "SELECT count(*) FROM information_schema.tables WHERE table_schema='public';"

echo "If you see errors, you can roll back using the backup created at: $BACKUP_PATH"
echo "Rollback example: sudo -u postgres pg_restore -d $DB_NAME --clean --no-owner --no-acl $BACKUP_PATH -v"

echo "Done. Please check application logs and run further smoke tests."

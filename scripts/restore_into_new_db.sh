#!/usr/bin/env bash
set -euo pipefail

# Restore a dump into a new database on the EC2 host.
# - Detects Postgres running in Docker (preferred) or running natively.
# - Creates a new DB (default: agentnomics_staging), creates a user, and restores the provided dump.
# - Prompts for passwords securely where needed.

DEFAULT_DUMP="/home/ec2-user/agentnomics_20251102_194836.dump"
DEFAULT_DB="agentnomics_staging"
DEFAULT_USER="staging_user"

echo "Restore into a NEW database helper"

read -r -p "Dump file path [${DEFAULT_DUMP}]: " DUMP_PATH
DUMP_PATH=${DUMP_PATH:-$DEFAULT_DUMP}
if [[ ! -f "$DUMP_PATH" ]]; then
  echo "ERROR: dump file not found at $DUMP_PATH"
  exit 2
fi

read -r -p "New database name [${DEFAULT_DB}]: " NEW_DB
NEW_DB=${NEW_DB:-$DEFAULT_DB}
read -r -p "New DB user [${DEFAULT_USER}]: " NEW_USER
NEW_USER=${NEW_USER:-$DEFAULT_USER}
read -s -r -p "Password for new DB user (will be created) [enter to skip and create without password]: " NEW_USER_PWD
echo

TS=$(date +%Y%m%d_%H%M)

echo "Detecting Postgres environment..."
PG_CONTAINER=$(docker ps --format '{{.Names}} {{.Image}}' 2>/dev/null | egrep -i 'postgres|postgresql|postgis|timescale' | awk '{print $1}' | head -n1 || true)

if [[ -n "$PG_CONTAINER" ]]; then
  echo "Detected Postgres container: $PG_CONTAINER"

  # Copy dump into container
  echo "Copying dump into container /tmp/..."
  docker cp "$DUMP_PATH" "$PG_CONTAINER":/tmp/$(basename "$DUMP_PATH")
  CONTAINER_DUMP_PATH="/tmp/$(basename "$DUMP_PATH")"

  echo "Creating database and user inside container..."
  if [[ -n "$NEW_USER_PWD" ]]; then
    docker exec -u postgres -i "$PG_CONTAINER" psql -c "CREATE DATABASE \"$NEW_DB\" OWNER postgres;" || true
    docker exec -u postgres -i "$PG_CONTAINER" psql -c "CREATE USER \"$NEW_USER\" WITH PASSWORD '$NEW_USER_PWD';" || true
    docker exec -u postgres -i "$PG_CONTAINER" psql -c "GRANT ALL PRIVILEGES ON DATABASE \"$NEW_DB\" TO \"$NEW_USER\";" || true
  else
    docker exec -u postgres -i "$PG_CONTAINER" psql -c "CREATE DATABASE \"$NEW_DB\" OWNER postgres;" || true
    docker exec -u postgres -i "$PG_CONTAINER" psql -c "CREATE USER \"$NEW_USER\";" || true
    docker exec -u postgres -i "$PG_CONTAINER" psql -c "GRANT ALL PRIVILEGES ON DATABASE \"$NEW_DB\" TO \"$NEW_USER\";" || true
  fi

  echo "Restoring dump into $NEW_DB inside container (this can take a while)..."
  docker exec -u postgres -i "$PG_CONTAINER" pg_restore -d "$NEW_DB" --no-owner --no-acl "$CONTAINER_DUMP_PATH" -v

  echo "Restore completed into container database: $NEW_DB"
  echo "Connection info (from other EC2 instance inside same VPC):"
  echo "  host: <POSTGRES_HOST> (container host private IP)"
  echo "  port: 5432"
  echo "  db: $NEW_DB"
  echo "  user: $NEW_USER"
  if [[ -n "$NEW_USER_PWD" ]]; then
    echo "  password: (the password you entered)"
  else
    echo "  password: (no password set for user)"
  fi

else
  echo "No Postgres container detected; attempting native Postgres commands."

  # First try sudo -u postgres
  if sudo -n true 2>/dev/null; then
    SUDO_POSTGRES_OK=true
  else
    SUDO_POSTGRES_OK=false
  fi

  if $SUDO_POSTGRES_OK; then
    echo "Running as sudo -u postgres to create DB and user."
    if [[ -n "$NEW_USER_PWD" ]]; then
      sudo -u postgres psql -c "CREATE DATABASE \"$NEW_DB\" OWNER postgres;" || true
      sudo -u postgres psql -c "CREATE USER \"$NEW_USER\" WITH PASSWORD '$NEW_USER_PWD';" || true
      sudo -u postgres psql -c "GRANT ALL PRIVILEGES ON DATABASE \"$NEW_DB\" TO \"$NEW_USER\";" || true
    else
      sudo -u postgres psql -c "CREATE DATABASE \"$NEW_DB\" OWNER postgres;" || true
      sudo -u postgres psql -c "CREATE USER \"$NEW_USER\";" || true
      sudo -u postgres psql -c "GRANT ALL PRIVILEGES ON DATABASE \"$NEW_DB\" TO \"$NEW_USER\";" || true
    fi

    echo "Restoring dump into $NEW_DB (native Postgres)..."
    sudo -u postgres pg_restore -d "$NEW_DB" --no-owner --no-acl "$DUMP_PATH" -v

    echo "Restore completed into native DB: $NEW_DB"
  else
    echo "sudo -u postgres not available. Falling back to using provided DB superuser credentials."
    read -r -p "DB superuser name (e.g., postgres): " SUPER_USER
    read -s -r -p "Password for $SUPER_USER: " SUPER_PWD
    echo

    export PGPASSWORD="$SUPER_PWD"
    psql -U "$SUPER_USER" -c "CREATE DATABASE \"$NEW_DB\";" || true
    if [[ -n "$NEW_USER_PWD" ]]; then
      psql -U "$SUPER_USER" -c "CREATE USER \"$NEW_USER\" WITH PASSWORD '$NEW_USER_PWD';" || true
    else
      psql -U "$SUPER_USER" -c "CREATE USER \"$NEW_USER\";" || true
    fi
    psql -U "$SUPER_USER" -c "GRANT ALL PRIVILEGES ON DATABASE \"$NEW_DB\" TO \"$NEW_USER\";" || true

    pg_restore -U "$SUPER_USER" -d "$NEW_DB" --no-owner --no-acl "$DUMP_PATH" -v
    unset PGPASSWORD

    echo "Restore completed into native DB: $NEW_DB"
  fi
fi

echo "Done. Keep an eye on logs and run smoke tests."
echo "If you want me to generate an app config or connection string for the other EC2, tell me the other instance private IP and whether you opened 5432 in the security group."

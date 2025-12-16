# Database Sync Helpers

These utilities help you clone the current PostgreSQL database and apply the
same dataset on another machine (e.g., your travelling laptop) while also
patching legacy records to match the latest ingest logic.

## Prerequisites

- PostgreSQL command line tools (`pg_dump`, `pg_restore`, `psql`) installed and
  available on your `PATH`.
- A `.env` file at the project root with the standard `DB_*` variables.
- PowerShell 7+ (scripts are written for cross-platform PowerShell).

## 1. Export the current database

Run on the source machine (where the DB is up to date):

| Shell      | Command                                                                                  |
|------------|------------------------------------------------------------------------------------------|
| PowerShell | `pwsh scripts/db/export_db.ps1`                                                          |
| Bash/Zsh   | `bash scripts/db/export_db.sh`                                                           |

Both versions read `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, and
`DB_NAME` from the root `.env`, then create a timestamped dump under
`./backups/`. Copy the generated `.dump` file to your laptop.

Customising locations (PowerShell example shown, use `--env-file` / `--output-dir` for Bash):

```powershell
pwsh scripts/db/export_db.ps1 `
  -EnvFile "C:\path\to\.env" `
  -OutputDir "D:\backups"
```

```bash
bash scripts/db/export_db.sh \
  --env-file "/path/to/.env" \
  --output-dir "/safe/backups"
```

## 2. Restore on the laptop

On the target machine:

| Shell      | Command                                                                                                  |
|------------|----------------------------------------------------------------------------------------------------------|
| PowerShell | `pwsh scripts/db/restore_db.ps1 -BackupFile "C:\path\to\agentnomics-YYYYMMDD-HHMMSS.dump"`               |
| Bash/Zsh   | `bash scripts/db/restore_db.sh --backup-file "/path/to/agentnomics-YYYYMMDD-HHMMSS.dump"`                |

Features:

- Uses the laptop’s `.env` to connect.
- Drops and recreates `DB_NAME`.
- Restores from the dump via `pg_restore`.
- Applies `post_restore_patch.sql` automatically to normalise local file
  metadata, ensure the pgvector schema is in place, and tidy up legacy
  `agent_reports`.

Optional overrides (PowerShell vs. Bash):

```powershell
pwsh scripts/db/restore_db.ps1 `
  -BackupFile "C:\tmp\agentnomics.dump" `
  -EnvFile "C:\workspace\.env.local" `
  -PatchSql "scripts/db/post_restore_patch.sql" `
  -DatabaseName "agentnomics"
```

```bash
bash scripts/db/restore_db.sh \
  --backup-file "/tmp/agentnomics.dump" \
  --env-file "/workspace/.env.local" \
  --patch "scripts/db/post_restore_patch.sql" \
  --db-name "agentnomics"
```

## 3. Don’t forget the CSVs!

The SAP and manual uploads store CSV artefacts in `frontend/public/reports/`.
Copy that directory (or at least the relevant files) alongside the database
dump so previews and ingestion behave exactly the same on the laptop.

## Troubleshooting

- **pg_dump / pg_restore not found**: Add PostgreSQL’s `bin` directory to the
  `PATH` or use the full executable path in the scripts.
- **Authentication errors**: Confirm `DB_PASSWORD` is correct in the `.env`.
- **pgvector column complaints**: The patch script adds the `embedding` column
  and extension automatically, but ensure the target instance has the pgvector
  extension installed (`CREATE EXTENSION vector;`).

After running these steps, your laptop database should mirror the desktop copy,
with report metadata pointing at local CSVs and `agent_reports` cleaned up to
match the current ingestion flow.

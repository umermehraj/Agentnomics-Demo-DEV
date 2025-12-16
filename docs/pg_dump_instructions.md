# Creating a PostgreSQL dump and restoring to AWS (EC2 or RDS)

This document shows how to create a pg_dump locally (Windows PowerShell), transfer it to an EC2 instance or upload to S3, and restore it to a Postgres server (including RDS).

Prereqs
- `pg_dump` and `pg_restore` (Postgres client tools) in PATH.
- PowerShell (Windows) — this repo includes `create_pg_dump.ps1` to help.
- Optional: `scp` (OpenSSH) for copying to EC2, or AWS CLI for S3 uploads.

Create the dump (recommended: custom format)

Run the helper script in this repo which will prompt for values and the DB password:

```powershell
.\create_pg_dump.ps1
```

Example manual command if you prefer to run pg_dump directly (custom format):

```powershell

$env:PGPASSWORD = 'YourPassword'
pg_dump -h localhost -p 5432 -U myuser -Fc -f C:\temp\mydb_20251102.dump mydb
Remove-Item env:PGPASSWORD

```

Why custom format (-Fc)?
- `-Fc` produces a compressed, flexible dump that `pg_restore` can parallelize. It's generally better for large DBs.

Transfer options
- SCP to EC2 (example):

```powershell
# if using PEM key
scp -i .\agentpem.pem C:\temp\mydb_20251102.dump ec2-user@ec2-1-2-3-4.compute-1.amazonaws.com:/tmp/
```

- Upload to S3 (example):

```powershell
# Requires AWS CLI configured
aws s3 cp C:\temp\mydb_20251102.dump s3://my-bucket/backups/mydb_20251102.dump
```

Restore to Postgres / RDS

If you used custom format (`-Fc`), use `pg_restore` against your target server. For RDS you restore into a database already created.

```powershell

$env:PGPASSWORD = 'TargetPassword'
pg_restore -h my-rds-endpoint.rds.amazonaws.com -p 5432 -U rdsuser -d targetdb -v --clean --no-owner C:\temp\mydb_20251102.dump
Remove-Item env:PGPASSWORD

```

Notes & troubleshooting
- If you have permission or owner problems on RDS, consider `--no-owner` and `--no-acl` flags.
- For plain SQL dumps (`.sql`), restore with `psql -h host -U user -d db -f dump.sql`.
- If `pg_dump` is not found, install the PostgreSQL client tools or ensure the `bin` folder is in PATH.
- For very large databases, consider the `-j` (jobs) option with `pg_restore` when restoring a directory-format dump (`-Fd`), e.g. `pg_restore -j 8 ...`.

Security notes
- Avoid embedding passwords in scripts; prefer `PGPASSWORD` as a short-lived env var or `.pgpass` file.
- Do not commit PEM keys or passwords into source control. The repo root contains `agentpem.pem` in your workspace — keep it secure and never publish it.

If you want, I can:
- Add an option to the script to automatically run `pg_restore` against an RDS endpoint from an EC2 instance.
- Create a small PowerShell wrapper to upload directly to S3 using multipart upload for large dumps.

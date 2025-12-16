Param(
    [Parameter(Mandatory = $true)]
    [string]$BackupFile,
    [string]$EnvFile = "../../.env",
    [string]$PatchSql = "./post_restore_patch.sql",
    [string]$DatabaseName = ""
)

function Read-DotEnv {
    param([string]$Path)
    $map = @{}
    if (-not (Test-Path $Path)) {
        throw "Unable to locate .env file at '$Path'. Update the -EnvFile parameter."
    }
    Get-Content $Path | ForEach-Object {
        if ($_ -match '^\s*#') { return }
        if ($_ -match '^\s*$') { return }
        if ($_ -match '^\s*([^=]+?)\s*=\s*(.*)\s*$') {
            $key = $matches[1].Trim()
            $value = $matches[2]
            if ($value.StartsWith('"') -and $value.EndsWith('"')) {
                $value = $value.Substring(1, $value.Length - 2)
            } elseif ($value.StartsWith("'") -and $value.EndsWith("'")) {
                $value = $value.Substring(1, $value.Length - 2)
            }
            $map[$key] = $value
        }
    }
    return $map
}

if (-not (Test-Path $BackupFile)) {
    throw "Backup file '$BackupFile' not found."
}

try {
    $envVars = Read-DotEnv -Path $EnvFile

    $dbHost = $envVars["DB_HOST"]; if (-not $dbHost) { $dbHost = "localhost" }
    $dbPort = $envVars["DB_PORT"]; if (-not $dbPort) { $dbPort = "5432" }
    $dbUser = $envVars["DB_USER"]; if (-not $dbUser) { $dbUser = "postgres" }
    $dbPassword = $envVars["DB_PASSWORD"]; if (-not $dbPassword) { throw "DB_PASSWORD is not defined in $EnvFile" }
    if ([string]::IsNullOrWhiteSpace($DatabaseName)) {
        $DatabaseName = $envVars["DB_NAME"]
    }
    if (-not $DatabaseName) { $DatabaseName = "agentnomics" }

    if (-not (Get-Command pg_restore -ErrorAction SilentlyContinue)) {
        throw "pg_restore is not available on PATH. Install PostgreSQL client utilities and retry."
    }
    if (-not (Get-Command psql -ErrorAction SilentlyContinue)) {
        throw "psql is not available on PATH. Install PostgreSQL client utilities and retry."
    }

    Write-Host "Restoring database '$DatabaseName' from '$BackupFile'"
    $originalPassword = $env:PGPASSWORD
    $env:PGPASSWORD = $dbPassword

    # Drop and recreate database
    & psql -h $dbHost -p $dbPort -U $dbUser -d postgres -v ON_ERROR_STOP=1 -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$DatabaseName' AND pid <> pg_backend_pid();" | Out-Null
    & psql -h $dbHost -p $dbPort -U $dbUser -d postgres -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS $DatabaseName;" | Out-Null
    & psql -h $dbHost -p $dbPort -U $dbUser -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE $DatabaseName WITH TEMPLATE template0 ENCODING 'UTF8';" | Out-Null

    $restoreArgs = @(
        "-h", $dbHost,
        "-p", $dbPort,
        "-U", $dbUser,
        "-d", $DatabaseName,
        "--clean",
        "--if-exists",
        "--no-owner",
        "--no-privileges",
        $BackupFile
    )
    & pg_restore @restoreArgs
    if ($LASTEXITCODE -ne 0) {
        throw "pg_restore failed with exit code $LASTEXITCODE."
    }

    if (Test-Path $PatchSql) {
        Write-Host "Applying post-restore patch '$PatchSql'"
        & psql -h $dbHost -p $dbPort -U $dbUser -d $DatabaseName -v ON_ERROR_STOP=1 -f $PatchSql
        if ($LASTEXITCODE -ne 0) {
            throw "psql failed while applying $PatchSql (exit code $LASTEXITCODE)."
        }
    }
    else {
        Write-Warning "Patch file '$PatchSql' not found; skipping post-restore adjustments."
    }

    Write-Host "Restore complete." -ForegroundColor Green
}
catch {
    Write-Error $_.Exception.Message
    exit 1
}
finally {
    $env:PGPASSWORD = $originalPassword
}

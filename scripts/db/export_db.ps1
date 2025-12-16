Param(
    [string]$EnvFile = "../../.env",
    [string]$OutputDir = "../../backups",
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
            # Strip optional quotes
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

try {
    $envVars = Read-DotEnv -Path $EnvFile

    $dbHost = $envVars["DB_HOST"]
    if (-not $dbHost) { $dbHost = "localhost" }

    $dbPort = $envVars["DB_PORT"]
    if (-not $dbPort) { $dbPort = "5432" }

    $dbUser = $envVars["DB_USER"]
    if (-not $dbUser) { $dbUser = "postgres" }

    $dbPassword = $envVars["DB_PASSWORD"]
    if (-not $dbPassword) { throw "DB_PASSWORD is not defined in $EnvFile" }

    if ([string]::IsNullOrWhiteSpace($DatabaseName)) {
        $DatabaseName = $envVars["DB_NAME"]
    }
    if (-not $DatabaseName) { $DatabaseName = "agentnomics" }

    if (-not (Get-Command pg_dump -ErrorAction SilentlyContinue)) {
        throw "pg_dump is not available on PATH. Install PostgreSQL client utilities and retry."
    }

    $timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $resolvedOutput = Resolve-Path -LiteralPath $OutputDir -ErrorAction SilentlyContinue
    if (-not $resolvedOutput) {
        New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null
        $resolvedOutput = Resolve-Path -LiteralPath $OutputDir
    }

    $backupFile = Join-Path $resolvedOutput "agentnomics-$timestamp.dump"
    Write-Host "Creating backup: $backupFile"

    $pgArgs = @(
        "-h", $dbHost,
        "-p", $dbPort,
        "-U", $dbUser,
        "-d", $DatabaseName,
        "-F", "c",          # custom format
        "--no-owner",
        "--no-privileges",
        "-f", $backupFile
    )

    $originalPassword = $env:PGPASSWORD
    $env:PGPASSWORD = $dbPassword
    & pg_dump @pgArgs
    $exit = $LASTEXITCODE
    $env:PGPASSWORD = $originalPassword

    if ($exit -ne 0) {
        throw "pg_dump exited with code $exit. Check the output above for details."
    }

    Write-Host "Backup completed successfully." -ForegroundColor Green
    Write-Host "Transfer '$backupFile' to your laptop and use restore_db.ps1 to load it."
}
catch {
    Write-Error $_.Exception.Message
    exit 1
}

<#
PowerShell helper to create a PostgreSQL dump and optionally transfer it to an EC2 host or S3.

Usage: run this script from PowerShell. It will prompt for DB connection info and password.

Notes:
- Requires `pg_dump` (Postgres client) available in PATH.
- For SCP to EC2, requires `scp` (OpenSSH) available and a PEM file for the EC2 key.
- For S3 upload, requires AWS CLI configured (`aws` in PATH).
#>

function Prompt-SecurePasswordToEnv {
    param(
        [string]$EnvVarName = 'PGPASSWORD'
    )
    Write-Host "Enter database password (hidden):"
    $secure = Read-Host -AsSecureString
    $ptr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try {
        $plain = [System.Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
    } finally {
        [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
    }
    if (-not $plain) { throw "No password entered." }
    $env:$EnvVarName = $plain
}

Write-Host "--- pg_dump helper (PowerShell) ---"

$host = Read-Host -Prompt "Postgres host (default: localhost)"
if (-not $host) { $host = 'localhost' }

$port = Read-Host -Prompt "Postgres port (default: 5432)"
if (-not $port) { $port = '5432' }

$dbname = Read-Host -Prompt "Database name"
if (-not $dbname) { Write-Error 'Database name is required.'; exit 1 }

$dbuser = Read-Host -Prompt "DB user (default: current user)"
if (-not $dbuser) { $dbuser = $env:USERNAME }

Write-Host "Choose dump format: 1) custom (recommended) 2) plain SQL 3) directory"
$fmt = Read-Host -Prompt "Enter 1, 2, or 3 (default 1)"
switch ($fmt) {
    '2' { $formatFlag = '-Fp'; $ext = 'sql' }
    '3' { $formatFlag = '-Fd'; $ext = 'dir' }
    default { $formatFlag = '-Fc'; $ext = 'dump' }
}

$timestamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$defaultOut = "${env:USERPROFILE}\${dbname}_${timestamp}.$ext"
$outfile = Read-Host -Prompt "Output file (full path)" -Default $defaultOut
if (-not $outfile) { $outfile = $defaultOut }

Prompt-SecurePasswordToEnv -EnvVarName 'PGPASSWORD'

Write-Host "Running pg_dump..."

$pgDumpArgs = @()
$pgDumpArgs += "-h"; $pgDumpArgs += $host
$pgDumpArgs += "-p"; $pgDumpArgs += $port
$pgDumpArgs += "-U"; $pgDumpArgs += $dbuser
$pgDumpArgs += $formatFlag
if ($formatFlag -eq '-Fd') {
    # directory format needs a directory path
    $pgDumpArgs += "-f"; $pgDumpArgs += $outfile
    $pgDumpArgs += $dbname
} else {
    $pgDumpArgs += "-f"; $pgDumpArgs += $outfile
    $pgDumpArgs += $dbname
}

Write-Host "Command: pg_dump $($pgDumpArgs -join ' ')"

try {
    $proc = Start-Process -FilePath 'pg_dump' -ArgumentList $pgDumpArgs -NoNewWindow -Wait -PassThru -RedirectStandardOutput "${outfile}.pg_dump_stdout.log" -RedirectStandardError "${outfile}.pg_dump_stderr.log"
    if ($proc.ExitCode -ne 0) {
        Write-Error "pg_dump failed with exit code $($proc.ExitCode). See logs: ${outfile}.pg_dump_stderr.log"
        exit $proc.ExitCode
    }
} catch {
    Write-Error "Failed to run pg_dump: $_"
    exit 1
}

Write-Host "pg_dump finished. Output: $outfile"

# Optionally transfer the dump
$doScp = Read-Host -Prompt "Do you want to SCP the dump to an EC2 host? (y/N)"
if ($doScp -and $doScp.ToLower().StartsWith('y')) {
    $ec2User = Read-Host -Prompt "EC2 user (e.g. ec2-user)"
    $ec2Host = Read-Host -Prompt "EC2 host or IP"
    $remotePath = Read-Host -Prompt "Remote path on EC2 (default: /tmp)"
    if (-not $remotePath) { $remotePath = '/tmp' }
    $pemDefault = Join-Path (Get-Location) 'agentpem.pem'
    $pem = Read-Host -Prompt "Path to PEM file for SSH key (default: $pemDefault)"
    if (-not $pem) { $pem = $pemDefault }

    if (-not (Test-Path $pem)) { Write-Warning "PEM file not found at $pem. Attempting SCP without -i."; $scpCmd = "scp $outfile $ec2User@$ec2Host:`$remotePath`" } else { $scpCmd = "scp -i `"$pem`" `"$outfile`" $ec2User@$ec2Host:`"$remotePath`"" }
    Write-Host "Running: $scpCmd"
    try {
        iex $scpCmd
        Write-Host "SCP finished. Uploaded to $ec2Host:$remotePath"
    } catch {
        Write-Warning "SCP failed: $_"
    }
}

# Optionally upload to S3
$doS3 = Read-Host -Prompt "Do you want to upload the dump to S3 (requires AWS CLI)? (y/N)"
if ($doS3 -and $doS3.ToLower().StartsWith('y')) {
    $aws = Get-Command aws -ErrorAction SilentlyContinue
    if (-not $aws) { Write-Warning "AWS CLI not found in PATH. Skipping S3 upload." } else {
        $bucket = Read-Host -Prompt "S3 bucket (e.g. my-bucket/path)"
        if ($bucket) {
            $s3uri = "s3://$bucket/$(Split-Path -Leaf $outfile)"
            Write-Host "Uploading to $s3uri ..."
            try {
                & aws s3 cp $outfile $s3uri
                Write-Host "Upload to S3 completed: $s3uri"
            } catch {
                Write-Warning "aws s3 cp failed: $_"
            }
        }
    }
}

# Clean sensitive env var
Remove-Item env:PGPASSWORD -ErrorAction SilentlyContinue

Write-Host "Done. Logs: ${outfile}.pg_dump_stdout.log and ${outfile}.pg_dump_stderr.log (if created)."

exit 0

<#
.SYNOPSIS
  Creates the local Imboni development database and application role.

.DESCRIPTION
  Reads DB_NAME, DB_USER and DB_PASSWORD from backend\.env, then connects to
  the local PostgreSQL server as the superuser (you will be asked for the
  'postgres' password you chose during installation) and:
    * creates the application role (LOGIN, CREATEDB so tests can create test_imboni)
    * creates the database owned by that role
  Safe to run more than once. Development only.
#>
param(
    [string]$PsqlPath = "C:\Program Files\PostgreSQL\18\bin\psql.exe",
    [string]$Superuser = "postgres",
    [string]$DbHost = "localhost",
    [int]$Port = 5432
)
$ErrorActionPreference = "Stop"

$envFile = Join-Path $PSScriptRoot "..\backend\.env"
if (-not (Test-Path $envFile)) { throw "backend\.env not found. Copy backend\.env.example first." }
$cfg = @{}
Get-Content $envFile | Where-Object { $_ -match '^\s*([A-Z_]+)\s*=\s*(.*)\s*$' } | ForEach-Object {
    $cfg[$Matches[1]] = $Matches[2]
}
foreach ($k in 'DB_NAME', 'DB_USER', 'DB_PASSWORD') {
    if (-not $cfg[$k]) { throw "$k missing in backend\.env" }
    if ($cfg[$k] -notmatch '^[A-Za-z0-9_]+$') { throw "$k must contain only letters, digits and underscores." }
}
if (-not (Test-Path $PsqlPath)) { throw "psql not found at $PsqlPath. Pass -PsqlPath." }

$secure = Read-Host -AsSecureString "Password for PostgreSQL superuser '$Superuser'"
$env:PGPASSWORD = [Runtime.InteropServices.Marshal]::PtrToStringAuto(
    [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))

function Invoke-Psql([string]$Sql, [string]$Db = "postgres") {
    & $PsqlPath -X -q -t -A -v ON_ERROR_STOP=1 -h $DbHost -p $Port -U $Superuser -d $Db -c $Sql
    if ($LASTEXITCODE -ne 0) { throw "psql failed: $Sql" }
}

try {
    $user = $cfg.DB_USER; $name = $cfg.DB_NAME; $pw = $cfg.DB_PASSWORD

    $roleExists = Invoke-Psql "SELECT 1 FROM pg_roles WHERE rolname = '$user'"
    if ($roleExists -eq "1") {
        Invoke-Psql "ALTER ROLE $user WITH LOGIN CREATEDB PASSWORD '$pw'"
        Write-Host "Role '$user' existed; password and privileges refreshed."
    } else {
        Invoke-Psql "CREATE ROLE $user WITH LOGIN CREATEDB PASSWORD '$pw'"
        Write-Host "Role '$user' created."
    }

    $dbExists = Invoke-Psql "SELECT 1 FROM pg_database WHERE datname = '$name'"
    if ($dbExists -eq "1") {
        Write-Host "Database '$name' already exists."
    } else {
        Invoke-Psql "CREATE DATABASE $name OWNER $user ENCODING 'UTF8' TEMPLATE template0"
        Write-Host "Database '$name' created."
    }
    Write-Host "Done. Next: cd backend; .\.venv\Scripts\python.exe manage.py migrate" -ForegroundColor Green
}
finally {
    Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
}

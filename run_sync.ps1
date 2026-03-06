# ERP to Luminovo Stock Sync - PowerShell launcher
# Use with Task Scheduler for daily runs on Windows Server.
# Loads .env from project root if present (variables override .env).

# Project root = directory containing erp_luminovo_sync package
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ScriptDir

# Load .env file if it exists (simple key=value parsing)
$envPath = Join-Path $ScriptDir ".env"
if (Test-Path $envPath) {
    Get-Content $envPath | ForEach-Object {
        if ($_ -match '^\s*([^#][^=]+)=(.*)$') {
            $key = $matches[1].Trim()
            $value = $matches[2].Trim().Trim('"').Trim("'")
            [Environment]::SetEnvironmentVariable($key, $value, "Process")
        }
    }
}

# Activate virtual environment if it exists
$venvActivate = Join-Path $ScriptDir ".venv\Scripts\Activate.ps1"
if (Test-Path $venvActivate) {
    & $venvActivate
}

# Run the sync
python -m erp_luminovo_sync.main
exit $LASTEXITCODE

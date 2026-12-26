param([Parameter(Mandatory=$true)][string]$Python, [string]$Destination)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
if (-not $Destination) { $Destination = Join-Path $projectRoot ('backups/core_' + (Get-Date -Format 'yyyyMMdd_HHmmss')) }
if (Test-Path -LiteralPath $Destination) { throw 'Backup destination already exists.' }
Push-Location $projectRoot
$previouslyRunning = @()
try {
    $running = @(& docker compose ps --services --status running)
    if ($LASTEXITCODE -ne 0) { throw 'Cannot determine running services.' }
    $previouslyRunning = @($running | Where-Object { $_ -in @('mes_erp','simulator') })
    # Stop both, including a service which may be between automatic restarts.
    & docker compose stop --timeout 30 mes_erp simulator
    if ($LASTEXITCODE -ne 0) { throw 'Could not quiesce both services; no backup created.' }
    & $Python (Join-Path $PSScriptRoot 'recovery.py') create $projectRoot --destination $Destination --quiesced
    if ($LASTEXITCODE -ne 0) { throw 'Recovery bundle verification failed.' }
} finally {
    if ($previouslyRunning.Count) {
        & docker compose start @previouslyRunning
        if ($LASTEXITCODE -ne 0) { Write-Error 'Services could not restart. Inspect docker compose ps.' }
    }
    Pop-Location
}

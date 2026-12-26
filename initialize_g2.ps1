$ErrorActionPreference = 'Stop'
$keyFolder = Join-Path $PSScriptRoot 'runtime'
$keyPath = Join-Path $keyFolder 'mqtt-signing.key'
New-Item -ItemType Directory -Force -Path $keyFolder | Out-Null
if (-not (Test-Path -LiteralPath $keyPath)) {
    $randomBytes = New-Object byte[] 48
    $generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $generator.GetBytes($randomBytes) } finally { $generator.Dispose() }
    [System.IO.File]::WriteAllText($keyPath, [Convert]::ToBase64String($randomBytes))
}

$influxData = Join-Path $PSScriptRoot 'influxdb\data'
$influxConfig = Join-Path $PSScriptRoot 'influxdb\config'
$boltPath = Join-Path $influxData 'influxd.bolt'
New-Item -ItemType Directory -Force -Path $influxData, $influxConfig | Out-Null
if (-not (Test-Path -LiteralPath $boltPath)) {
    Remove-Item -LiteralPath (Join-Path $influxConfig 'influx-configs') -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath (Join-Path $influxData 'influxd.sqlite') -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath (Join-Path $influxData 'engine') -Recurse -Force -ErrorAction SilentlyContinue
}

$fuxaScript = Join-Path $PSScriptRoot 'fuxa\setup_fuxa.py'
if ((Test-Path -LiteralPath $fuxaScript) -and (Get-Command python -ErrorAction SilentlyContinue)) {
    & python $fuxaScript --seed-only --quiet
}

Write-Output 'G2 signing key is ready (existing key preserved).'

@echo off
setlocal
cd /d "%~dp0"
title Smart Factory G4 Launcher
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0initialize_g2.ps1"
if errorlevel 1 goto failed
echo Starting Smart Factory services...
docker compose up -d
if errorlevel 1 goto failed
echo Waiting for MES and simulator data...
powershell -NoProfile -Command "$ready = $false; for ($attempt = 0; $attempt -lt 30; $attempt++) { try { $status = Invoke-RestMethod 'http://localhost:8050/api/health' -TimeoutSec 2; if ($status.data_quality -eq 'GOOD') { $ready = $true; break } } catch {}; Start-Sleep -Seconds 1 }; if (-not $ready) { exit 1 }"
if errorlevel 1 goto failed
echo Ensuring FUXA SCADA HMI view and UNS tags are configured...
powershell -NoProfile -Command "for ($i = 0; $i -lt 10; $i++) { try { $p = Invoke-RestMethod 'http://localhost:1881/api/project' -TimeoutSec 2; if ($p.hmi.views | Where-Object { $_.id -eq 'v_pet_line1_scada' }) { break }; if (Get-Command python -ErrorAction SilentlyContinue) { & python '%~dp0fuxa\setup_fuxa.py' --quiet }; break } catch { Start-Sleep -Seconds 1 } }"
echo MES, FUXA SCADA (:1881) and simulator are ready. Open http://localhost:8050
start "" http://localhost:8050
exit /b 0
:failed
echo Startup incomplete. Run: docker compose logs --tail 50 mes_erp simulator
echo For a fresh build, run: docker compose up -d --build
pause
exit /b 1

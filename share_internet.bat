@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Chia se Hệ Thống Smart Factory qua Internet (Cloudflare Tunnel)

echo ============================================================================
echo   ĐANG KÍCH HOẠT ĐƯỜNG TRUYỀN CLOUDFLARE TUNNEL CHO SMART FACTORY MES/ERP
echo ============================================================================

docker compose up -d mes_erp cloudflared
if errorlevel 1 (
    echo [LỖI] Không thể khởi chạy container. Hãy kiểm tra Docker Desktop.
    pause
    exit /b 1
)

echo Đang lấy đường dẫn HTTPS công khai (vui lòng đợi vài giây)...
powershell -NoProfile -Command "$url = $null; for ($i=0; $i -lt 20; $i++) { $logs = docker logs industrial_cloudflared 2>&1 | Out-String; if ($logs -match 'https://[a-zA-Z0-9-]+\.trycloudflare\.com') { $url = $Matches[0]; break }; Start-Sleep -Seconds 1 }; if ($url) { Write-Host ''; Write-Host '============================================================================' -ForegroundColor Green; Write-Host ('  LINK CHIA SẺ INTERNET (HTTPS): ' + $url) -ForegroundColor Yellow; Write-Host '============================================================================' -ForegroundColor Green; Set-Clipboard -Value $url; Write-Host '  (Đường dẫn đã được tự động COPY vào Clipboard của bạn!)' -ForegroundColor Cyan } else { Write-Host 'Chưa lấy được URL. Hãy chạy: docker logs industrial_cloudflared' -ForegroundColor Red }"

echo.
echo [THÔNG TIN ĐĂNG NHẬP QUẢN TRỊ VIÊN]
type "%~dp0mes_erp\bootstrap-admin.txt"
echo.
pause

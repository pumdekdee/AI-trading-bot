@echo off
chcp 65001 >nul
title AI Trading Fund - Launcher
color 0E

echo ============================================
echo    AI TRADING FUND - กำลังเริ่มระบบ
echo ============================================
echo.

cd /d "%~dp0"

REM --- เช็ค Ollama รันอยู่ไหม ---
echo [1/4] ตรวจสอบ Ollama...
tasklist /FI "IMAGENAME eq ollama.exe" 2>nul | find /I "ollama.exe" >nul
if errorlevel 1 (
    echo       Ollama ยังไม่รัน - กำลังเริ่ม...
    start "" /min ollama serve
    timeout /t 5 /nobreak >nul
) else (
    echo       Ollama รันอยู่แล้ว
)

REM --- เริ่ม Web Dashboard ---
echo [2/4] เริ่ม Dashboard...
start "ATF Dashboard" /min cmd /c "python web\app.py"
timeout /t 3 /nobreak >nul

REM --- เริ่ม Monitor (บอทเบื้องหลัง) ---
echo [3/4] เริ่ม Monitor...
start "ATF Monitor" /min cmd /c "python main.py"
timeout /t 2 /nobreak >nul

REM --- เปิด Cloudflare Tunnel (ดูจากนอกบ้านได้) ---
echo [4/4] เปิด Tunnel (ถ้ามี cloudflared)...
where cloudflared >nul 2>nul
if errorlevel 1 (
    echo       ยังไม่มี cloudflared - ข้าม (ดูได้เฉพาะในเครื่อง)
    echo       ติดตั้ง: ดู start_tunnel.bat
) else (
    start "ATF Tunnel" cmd /c "cloudflared tunnel --url http://localhost:5000"
    echo       Tunnel เปิดแล้ว - URL จะแสดงในหน้าต่าง Tunnel
)

echo.
echo ============================================
echo    ระบบพร้อม! เปิดเบราว์เซอร์ที่:
echo    http://localhost:5000
echo ============================================
echo.

REM --- เปิดเบราว์เซอร์อัตโนมัติ ---
timeout /t 3 /nobreak >nul
start http://localhost:5000

echo กด Enter เพื่อปิดหน้าต่างนี้ (ระบบยังรันอยู่เบื้องหลัง)
pause >nul

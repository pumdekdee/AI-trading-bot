@echo off
chcp 65001 >nul
title Cloudflare Tunnel Setup
echo ============================================
echo    ติดตั้ง Cloudflare Tunnel (ฟรี)
echo ============================================
echo.
echo Tunnel ทำให้ดู Dashboard จากที่ไหนก็ได้ผ่านมือถือ/คอมเครื่องอื่น
echo โดยไม่ต้องตั้งค่า router หรือจ่ายเงิน
echo.
echo วิธีติดตั้ง:
echo 1. ดาวน์โหลด cloudflared.exe จาก:
echo    https://github.com/cloudflare/cloudflared/releases/latest
echo    เลือกไฟล์ cloudflared-windows-amd64.exe
echo.
echo 2. เปลี่ยนชื่อเป็น cloudflared.exe
echo.
echo 3. วางไว้ในโฟลเดอร์นี้ หรือใน C:\Windows\System32
echo.
echo 4. รัน start.bat ใหม่ - tunnel จะเปิดอัตโนมัติ
echo    URL สาธารณะจะแสดงในหน้าต่าง Tunnel
echo    (รูปแบบ: https://xxxx-xxxx.trycloudflare.com)
echo.
echo หมายเหตุ: URL เปลี่ยนทุกครั้งที่เปิด (เวอร์ชันฟรี)
echo ถ้าต้องการ URL ถาวร ต้องสมัคร Cloudflare (ฟรี) + มี domain
echo.
pause

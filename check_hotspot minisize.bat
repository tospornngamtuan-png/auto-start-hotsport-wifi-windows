@echo off
title Mobile Hotspot Monitor
setlocal EnableDelayedExpansion

:: ===== ย่อหน้าต่างครั้งเดียว =====
if "%~1"=="" (
    start "" /min "%~f0" min
    exit
)



@echo off
title Mobile Hotspot Monitor
setlocal EnableDelayedExpansion

set MAXLINES=5

:CHECK
cls
echo ==============================
echo   Mobile Hotspot Monitor
echo ==============================
echo [%date% %time%]

powershell -NoProfile -ExecutionPolicy Bypass -Command "if (Get-NetAdapter | Where-Object { $_.InterfaceDescription -like '*Wi-Fi Direct*' -and $_.Status -eq 'Up' }) { exit 0 } else { exit 1 }"

if !errorlevel! EQU 0 (
    echo Status : Hotspot ON
) else (
    echo Status : Hotspot OFF
    echo Action : Restarting...
    start "" "C:\hotspot\start_hotspot.bat"
)

echo ==============================
timeout /t 5 /nobreak >nul
goto CHECK

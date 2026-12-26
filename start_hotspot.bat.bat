@echo off
title Mobile Hotspot Monitor
setlocal EnableDelayedExpansion

:: ===== ย่อหน้าต่างครั้งเดียว =====
if "%~1"=="" (
    start "" /min "%~f0" min
    exit
)



@echo off
net session >nul 2>&1
if %errorlevel% neq 0 (
    powershell -Command "Start-Process '%~f0' -Verb RunAs"
    exit
)


@echo off
chcp 65001 >nul
title Mobile Hotspot - Stable Mode

:: ==========================
:: ตรวจสอบสิทธิ์ Admin
:: ==========================
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo ❌ กรุณาคลิกขวา Run as Administrator
    pause
    exit
)

:: ==========================
:: ค่า Default
:: ==========================
set "DEF_SSID=TPLINK"
set "DEF_PASS=admin11377"

set "WIFI_NAME=%DEF_SSID%"
set "WIFI_PASS=%DEF_PASS%"

echo.
echo ===== ตั้งค่า Mobile Hotspot =====
echo SSID เริ่มต้น : %DEF_SSID%
echo PASS เริ่มต้น : %DEF_PASS%
echo.
echo ⏳ กด Y เพื่อแก้ไขค่า

choice /C YN /N /T 1 /D N /M "เลือก: "

if errorlevel 2 goto START
if errorlevel 1 goto CUSTOM

:CUSTOM
echo.
set /p WIFI_NAME=ชื่อ Wi-Fi (Enter = %DEF_SSID%): 
if "%WIFI_NAME%"=="" set "WIFI_NAME=%DEF_SSID%"

:ASKPASS
set /p WIFI_PASS=รหัสผ่าน (อย่างน้อย 8 ตัว / Enter = default): 
if "%WIFI_PASS%"=="" set "WIFI_PASS=%DEF_PASS%"

call :strlen PASSLEN "%WIFI_PASS%"
if %PASSLEN% LSS 8 (
    echo ❌ รหัสผ่านต้องมีอย่างน้อย 8 ตัวอักษร
    goto ASKPASS
)

:START
echo.
echo 🔄 กำลังเปิด Mobile Hotspot...
echo    SSID : %WIFI_NAME%
echo    PASS : ********

:: ==========================
:: เรียก PowerShell (เสถียร)
:: ==========================
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
"try { ^
 Add-Type -AssemblyName System.Runtime.WindowsRuntime; ^
 $cp=[Windows.Networking.Connectivity.NetworkInformation,Windows,ContentType=WindowsRuntime]::GetInternetConnectionProfile(); ^
 if($cp -eq $null){ Write-Host '❌ ไม่พบการเชื่อมต่ออินเทอร์เน็ต'; exit 1 }; ^
 $tm=[Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager,Windows,ContentType=WindowsRuntime]::CreateFromConnectionProfile($cp); ^
 if($tm.TetheringOperationalState -eq 'On'){ Write-Host '✅ Mobile Hotspot เปิดอยู่แล้ว'; exit 0 }; ^
 $cfg=$tm.GetCurrentAccessPointConfiguration(); ^
 $cfg.Ssid='%WIFI_NAME%'; ^
 $cfg.Passphrase='%WIFI_PASS%'; ^
 $tm.ConfigureAccessPointAsync($cfg); ^
 $tm.StartTetheringAsync(); ^
 $wait=30; ^
 while($wait -gt 0){ ^
   if($tm.TetheringOperationalState -eq 'On'){ ^
     Write-Host '✅ เปิด Mobile Hotspot สำเร็จ'; exit 0 ^
   }; ^
   Start-Sleep -Milliseconds 500; ^
   $wait-- ^
 }; ^
 Write-Host '❌ เปิด Mobile Hotspot ไม่สำเร็จ (Timeout)' ^
} catch { ^
 Write-Host '❌ เกิดข้อผิดพลาด:'; ^
 Write-Host $_.Exception.Message ^
}"

echo.
echo เสร็จสิ้น
timeout /t 0 >nul
exit

:: ==========================
:: ฟังก์ชันวัดความยาว string
:: ==========================
:strlen
setlocal EnableDelayedExpansion
set "s=%~2"
set len=0
for %%A in (0 1 2 3 4 5 6 7 8 9) do (
  if not "!s!"=="" (
    set "s=!s:~1!"
    set /a len+=1
  )
)
endlocal & set "%~1=%len%"
exit /b

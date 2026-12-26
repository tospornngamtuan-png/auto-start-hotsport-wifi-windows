# Auto Start Mobile Hotspot for Windows

เครื่องมือสำหรับ Windows เพื่อเปิดและตรวจสอบ Mobile Hotspot แบบอัตโนมัติ โดยรองรับทั้งไฟล์ปฏิบัติการ `.exe` และสคริปต์แบบ `.bat`

## ฟีเจอร์

- ตั้งชื่อ Wi-Fi (SSID) และรหัสผ่านของ Hotspot
- เปิดหรือแก้ไขการตั้งค่า Mobile Hotspot ผ่าน Windows
- ตรวจสอบสถานะ Hotspot ตามช่วงเวลาที่กำหนด
- เปิดโปรแกรมพร้อม Windows
- ย่อโปรแกรมไปที่ System Tray
- บันทึกพาสเวิร์ดอย่างปลอดภัยด้วย Windows Data Protection API (DPAPI)

## ไฟล์ในโปรเจกต์

| ไฟล์ | รายละเอียด |
| --- | --- |
| `dist/MobileHotspotManager.exe` | โปรแกรมพร้อมใช้งานที่ Build แล้ว |
| `mobile_hotspot_manager.py` | โปรแกรมหลักแบบ GUI สำหรับตัวพัฒนา |
| `start_hotspot.bat.bat` | สคริปต์สำหรับตั้งค่าและเปิด Mobile Hotspot |
| `check_hotspot minisize.bat` | สคริปต์ตรวจสอบและเริ่ม Hotspot ใหม่เมื่อปิด |

## การใช้งานโปรแกรม EXE

1. เปิดโฟลเดอร์ `dist`
2. ดับเบิลคลิก `MobileHotspotManager.exe`
3. กรอก `ชื่อ Wi-Fi (SSID)` และ `รหัสผ่าน`
4. กำหนดช่วงเวลาตรวจสอบตั้งแต่ 5 ถึง 3600 วินาที
5. กดปุ่ม **เริ่ม** เพื่อเริ่มการตรวจสอบ

เมื่อเปิดใช้ตัวเลือก **เปิดใช้ System Tray** โปรแกรมจะย่อไปที่ถาดระบบ Windows แทนการปิดหน้าต่าง สามารถกลับมาเปิดหน้าต่างหรือออกจากโปรแกรมผ่านเมนูไอคอนได้

### เริ่มพร้อม Windows

เลือก **เริ่มตรวจสอบอัตโนมัติเมื่อเข้า Windows** จากหน้าจอโปรแกรม

โปรแกรมจะเพิ่มหรือลบตัวเลือกเริ่มอัตโนมัติใน Windows Registry ภายใต้:

```text
HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run
```

## การใช้งานสคริปต์ BAT

### `start_hotspot.bat.bat`

สคริปต์นี้ตั้งค่า SSID และรหัสผ่านเริ่มต้นเป็น:

- SSID: `TPLINK`
- Password: `admin11377`

รันสคริปต์และกด `Y` เพื่อกำหนดค่าเอง หรือกด `N` เพื่อใช้ค่าดีฟอลต์ รหัสผ่านต้องมีอย่างน้อย 8 ตัวอักษร

เนื่องจากสคริปต์ขอสิทธิ์ Administrator อาจมีหน้าต่าง User Account Control ขึ้นมาให้ยืนยัน

### `check_hotspot minisize.bat`

สคริปต์นี้จะตรวจสอบสถานะ Mobile Hotspot ทุก 5 วินาที และเรียก `C:\hotspot\start_hotspot.bat` เมื่อพบว่า Hotspot ปิดอยู่

> หมายเหตุ: สคริปต์นี้มีพาธเริ่ม Hotspot แบบคงที่ ต้องปรับพาธให้ตรงกับตำแหน่งไฟล์ `start_hotspot.bat.bat` บนเครื่องก่อนใช้งาน

ตัวอย่างในส่วนของคำสั่งตรวจสอบและเริ่มใหม่:

```bat
start "" "C:\hotspot\start_hotspot.bat"
```

## รันจากซอร์สโค้ด

### ความต้องการ

- Windows 10 หรือ Windows 11
- Python 3.10 หรือใหม่กว่า
- ต้องรองรับ Windows Mobile Hotspot
- อินเทอร์เน็ต Wi-Fi หรืออุปกรณ์เครือข่ายที่ใช้งานได้

ติดตั้งไลบรารี:

```powershell
python -m pip install pystray Pillow
```

รันโปรแกรม:

```powershell
python .\mobile_hotspot_manager.py
```

รันในโหมดเริ่มตรวจสอบอัตโนมัติ:

```powershell
python .\mobile_hotspot_manager.py --autostart
```

## การ Build EXE

ติดตั้ง PyInstaller:

```powershell
python -m pip install pyinstaller
```

จากนั้น Build แบบหน้าต่างโปรแกรมธรรมดา:

```powershell
pyinstaller --noconsole --onefile --name MobileHotspotManager mobile_hotspot_manager.py
```

ไฟล์ผลลัพธ์จะอยู่ในโฟลเดอร์ `dist`

## ที่เก็บการตั้งค่า

โปรแกรมบันทึกการตั้งค่าที่:

```text
%APPDATA%\MobileHotspotManager\settings.json
```

รหัสผ่านจะถูกเข้ารหัสด้วยบัญชีผู้ใช้ Windows ปัจจุบัน จึงคาดว่าไม่สามารถถอดรหัสได้บนบัญชีหรือเครื่องอื่น

## ข้อควรทราบ

- อุปกรณ์หรือไดรเวอร์ Wi-Fi ต้องรองรับ Hosted Network/Mobile Hotspot
- ต้องเปิด Internet Sharing ของ Windows ให้ใช้งานได้
- หาก Windows หรืออุปกรณ์เครือข่ายไม่รองรับ Mobile Hotspot จะมีข้อความแจ้งข้อผิดพลาดจาก PowerShell
- การหยุดการตรวจสอบใน GUI จะไม่ปิด Hotspot ที่เปิดอยู่

import argparse
import base64
import ctypes
import json
import queue
import subprocess
import sys
import threading
import tkinter as tk
from ctypes import wintypes
from pathlib import Path
from tkinter import messagebox, ttk

import winreg
import pystray
from PIL import Image, ImageDraw


APP_NAME = "MobileHotspotManager"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
SETTINGS_PATH = (
    Path.home()
    / "AppData"
    / "Roaming"
    / APP_NAME
    / "settings.json"
)
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class DataBlob(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_byte)),
    ]


def _protect_data(data: bytes, decrypt: bool = False) -> bytes:
    buffer = ctypes.create_string_buffer(data)
    input_blob = DataBlob(
        len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte))
    )
    output_blob = DataBlob()
    if decrypt:
        succeeded = ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(input_blob),
            None,
            None,
            None,
            None,
            0,
            ctypes.byref(output_blob),
        )
    else:
        succeeded = ctypes.windll.crypt32.CryptProtectData(
            ctypes.byref(input_blob),
            None,
            None,
            None,
            None,
            1,
            ctypes.byref(output_blob),
        )
    if not succeeded:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(output_blob.pbData, output_blob.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(output_blob.pbData)


def load_settings() -> dict:
    defaults = {
        "ssid": "TPLINK",
        "password": "",
        "interval": 5,
        "autostart": False,
        "minimize_to_tray": True,
    }
    try:
        stored = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return defaults

    protected_password = stored.get("password_protected", "")
    password = ""
    if protected_password:
        password = _protect_data(
            base64.b64decode(protected_password, validate=True), decrypt=True
        ).decode("utf-8")
    return {
        "ssid": stored.get("ssid", defaults["ssid"]),
        "password": password,
        "interval": stored.get("interval", defaults["interval"]),
        "autostart": stored.get("autostart", defaults["autostart"]),
        "minimize_to_tray": stored.get(
            "minimize_to_tray", defaults["minimize_to_tray"]
        ),
    }


def save_settings(settings: dict) -> None:
    protected_password = base64.b64encode(
        _protect_data(settings["password"].encode("utf-8"))
    ).decode("ascii")
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_PATH.write_text(
        json.dumps(
            {
                "ssid": settings["ssid"],
                "password_protected": protected_password,
                "interval": settings["interval"],
                "autostart": settings["autostart"],
                "minimize_to_tray": settings["minimize_to_tray"],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def configure_startup(enabled: bool) -> None:
    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE
    ) as key:
        if enabled:
            if getattr(sys, "frozen", False):
                command = subprocess.list2cmdline(
                    [sys.executable, "--autostart"]
                )
            else:
                command = subprocess.list2cmdline(
                    [
                        sys.executable,
                        str(Path(__file__).resolve()),
                        "--autostart",
                    ]
                )
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass


def run_powershell(action: str, ssid: str = "", password: str = "") -> str:
    ssid_b64 = base64.b64encode(ssid.encode("utf-8")).decode("ascii")
    password_b64 = base64.b64encode(password.encode("utf-8")).decode("ascii")
    script = f"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try {{
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    $profile = [Windows.Networking.Connectivity.NetworkInformation,Windows,ContentType=WindowsRuntime]::GetInternetConnectionProfile()
    if ($null -eq $profile) {{ throw 'No active internet connection profile was found.' }}
    $manager = [Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager,Windows,ContentType=WindowsRuntime]::CreateFromConnectionProfile($profile)
    if ('{action}' -eq 'status') {{
        Write-Output ("STATE=" + $manager.TetheringOperationalState.ToString())
        exit 0
    }}
    $ssid = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{ssid_b64}'))
    $password = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{password_b64}'))
    $config = $manager.GetCurrentAccessPointConfiguration()
    if ($manager.TetheringOperationalState.ToString() -eq 'On') {{
        if ($config.Ssid -ceq $ssid -and $config.Passphrase -ceq $password) {{
            Write-Output 'STATE=On;UPDATED=0'
            exit 0
        }}
        $stopOperation = $manager.StopTetheringAsync()
        $stopped = $false
        for ($i = 0; $i -lt 60; $i++) {{
            Start-Sleep -Milliseconds 500
            if ($manager.TetheringOperationalState.ToString() -eq 'Off') {{
                $stopped = $true
                break
            }}
        }}
        if (-not $stopped) {{ throw 'Timed out while stopping Mobile Hotspot before changing its settings.' }}
    }}
    $config.Ssid = $ssid
    $config.Passphrase = $password
    $configureOperation = $manager.ConfigureAccessPointAsync($config)
    Start-Sleep -Milliseconds 1000
    $startOperation = $manager.StartTetheringAsync()
    for ($i = 0; $i -lt 60; $i++) {{
        Start-Sleep -Milliseconds 500
        if ($manager.TetheringOperationalState.ToString() -eq 'On') {{
            Write-Output 'STATE=On;UPDATED=1'
            exit 0
        }}
    }}
    throw 'Timed out while starting Mobile Hotspot.'
}} catch {{
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}}
"""
    encoded_script = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-EncodedCommand",
            encoded_script,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=75,
        creationflags=CREATE_NO_WINDOW,
        check=False,
    )
    if result.returncode:
        details = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(details or "PowerShell failed to control Mobile Hotspot.")
    return result.stdout.strip()


class HotspotMonitor:
    def __init__(self, ssid: str, password: str, interval: int, events: queue.Queue):
        self.ssid = ssid
        self.password = password
        self.interval = interval
        self.events = events
        self.stop_event = threading.Event()
        self.wake_event = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        self.wake_event.set()

    def update(self, ssid: str, password: str, interval: int) -> None:
        self.ssid = ssid
        self.password = password
        self.interval = interval
        self.wake_event.set()

    def _run(self) -> None:
        while not self.stop_event.is_set():
            try:
                output = run_powershell("start", self.ssid, self.password)
                if "UPDATED=1" in output:
                    self.events.put(("status", "ปรับการตั้งค่าและเปิดฮอตสปอตแล้ว"))
                else:
                    self.events.put(("status", "ฮอตสปอตกำลังทำงาน"))
            except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
                self.events.put(("error", str(error)))
            self.wake_event.wait(self.interval)
            self.wake_event.clear()
        self.events.put(("stopped", "หยุดการตรวจสอบแล้ว (ฮอตสปอตที่เปิดอยู่จะยังทำงานต่อ)"))


class HotspotApp:
    def __init__(self, root: tk.Tk, start_automatically: bool):
        self.root = root
        self.events: queue.Queue = queue.Queue()
        self.monitor = None
        self.tray_icon = None
        self.closing = False

        try:
            settings = load_settings()
            self.settings_error = None
        except (OSError, ValueError, TypeError) as error:
            settings = {
                "ssid": "TPLINK",
                "password": "",
                "interval": 5,
                "autostart": False,
            }
            self.settings_error = f"อ่านค่าที่บันทึกไว้ไม่ได้: {error}"

        self.ssid_var = tk.StringVar(value=settings["ssid"])
        self.password_var = tk.StringVar(value=settings["password"])
        self.interval_var = tk.StringVar(value=str(settings["interval"]))
        self.autostart_var = tk.BooleanVar(value=settings["autostart"])
        self.minimize_to_tray_var = tk.BooleanVar(
            value=settings["minimize_to_tray"]
        )

        root.title("Mobile Hotspot Manager")
        root.geometry("470x370")
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Unmap>", self._on_minimize)
        self._build_ui()
        root.after(100, self._process_events)
        if self.minimize_to_tray_var.get():
            root.after(200, self._hide_to_tray)
        if self.settings_error:
            root.after(350, lambda: messagebox.showerror("ข้อผิดพลาด", self.settings_error))
        if start_automatically:
            root.after(400, self.start_monitoring)

    def _build_ui(self) -> None:
        frame = ttk.Frame(self.root, padding=16)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)

        ttk.Label(frame, text="ชื่อ Wi-Fi (SSID)").grid(row=0, column=0, sticky="w", pady=5)
        ttk.Entry(frame, textvariable=self.ssid_var, width=34).grid(
            row=0, column=1, sticky="ew", pady=5
        )
        ttk.Label(frame, text="รหัสผ่าน").grid(row=1, column=0, sticky="w", pady=5)
        ttk.Entry(frame, textvariable=self.password_var, show="*", width=34).grid(
            row=1, column=1, sticky="ew", pady=5
        )
        ttk.Label(frame, text="ตรวจสอบทุก (วินาที)").grid(
            row=2, column=0, sticky="w", pady=5
        )
        ttk.Spinbox(
            frame, from_=5, to=3600, textvariable=self.interval_var, width=8
        ).grid(row=2, column=1, sticky="w", pady=5)

        ttk.Checkbutton(
            frame,
            text="เริ่มตรวจสอบอัตโนมัติเมื่อเข้า Windows",
            variable=self.autostart_var,
            command=self._autostart_changed,
        ).grid(row=3, column=0, columnspan=2, sticky="w", pady=(12, 8))

        ttk.Checkbutton(
            frame,
            text="เปิดใช้ System Tray (เปิดโปรแกรมแบบย่อ)",
            variable=self.minimize_to_tray_var,
            command=self._tray_setting_changed,
        ).grid(row=4, column=0, columnspan=2, sticky="w", pady=4)

        buttons = ttk.Frame(frame)
        buttons.grid(row=5, column=0, columnspan=2, pady=10)
        self.start_button = ttk.Button(buttons, text="เริ่ม", command=self.start_monitoring)
        self.start_button.pack(side="left", padx=5)
        self.stop_button = ttk.Button(
            buttons, text="หยุดตรวจสอบ", command=self.stop_monitoring, state="disabled"
        )
        self.stop_button.pack(side="left", padx=5)

        ttk.Separator(frame).grid(row=6, column=0, columnspan=2, sticky="ew", pady=8)
        ttk.Label(frame, text="สถานะ:").grid(row=7, column=0, sticky="nw")
        self.status_label = ttk.Label(
            frame, text="พร้อมใช้งาน", wraplength=330, justify="left"
        )
        self.status_label.grid(row=7, column=1, sticky="w")
        ttk.Label(
            frame,
            text="คลิกไอคอน System Tray เพื่อเปิดหน้าต่างหรือออกจากโปรแกรม",
            wraplength=420,
        ).grid(row=8, column=0, columnspan=2, sticky="w", pady=(14, 0))

    def _read_settings(self) -> dict:
        ssid = self.ssid_var.get().strip()
        password = self.password_var.get()
        try:
            interval = int(self.interval_var.get())
        except ValueError as error:
            raise ValueError("ช่วงเวลาตรวจสอบต้องเป็นตัวเลข") from error
        if not ssid or len(ssid.encode("utf-8")) > 32:
            raise ValueError("ชื่อ Wi-Fi ต้องมีความยาว 1–32 ไบต์")
        if not 8 <= len(password.encode("utf-8")) <= 63:
            raise ValueError("รหัสผ่านต้องมีความยาว 8–63 ไบต์")
        if not 5 <= interval <= 3600:
            raise ValueError("ช่วงเวลาตรวจสอบต้องอยู่ระหว่าง 5–3600 วินาที")
        return {
            "ssid": ssid,
            "password": password,
            "interval": interval,
            "autostart": self.autostart_var.get(),
            "minimize_to_tray": self.minimize_to_tray_var.get(),
        }

    @staticmethod
    def _create_tray_image() -> Image.Image:
        image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((7, 18, 57, 55), radius=7, fill="#1677c8")
        draw.arc((18, 5, 46, 34), start=200, end=340, fill="white", width=4)
        draw.arc((12, 1, 52, 42), start=205, end=335, fill="white", width=3)
        draw.ellipse((29, 42, 35, 48), fill="white")
        return image

    def _ensure_tray_icon(self) -> None:
        if self.tray_icon is not None:
            return
        menu = pystray.Menu(
            pystray.MenuItem(
                "เปิดหน้าต่าง",
                self._tray_show,
                default=True,
            ),
            pystray.MenuItem("ออกจากโปรแกรม", self._tray_exit),
        )
        self.tray_icon = pystray.Icon(
            APP_NAME,
            self._create_tray_image(),
            "Mobile Hotspot Manager",
            menu,
        )
        self.tray_icon.run_detached()

    def _hide_to_tray(self) -> None:
        if self.closing or not self.minimize_to_tray_var.get():
            return
        self._ensure_tray_icon()
        self.root.withdraw()

    def _on_minimize(self, _event=None) -> None:
        if (
            not self.closing
            and self.minimize_to_tray_var.get()
            and self.root.state() == "iconic"
        ):
            self.root.after_idle(self._hide_to_tray)

    def _tray_show(self, _icon=None, _item=None) -> None:
        self.root.after(0, self._show_window)

    def _show_window(self) -> None:
        if self.closing:
            return
        self.root.deiconify()
        self.root.state("normal")
        self.root.lift()

    def _tray_exit(self, _icon=None, _item=None) -> None:
        self.root.after(0, self._exit_application)

    def _stop_tray_icon(self) -> None:
        if self.tray_icon is not None:
            self.tray_icon.stop()
            self.tray_icon = None

    def _tray_setting_changed(self) -> None:
        enabled = self.minimize_to_tray_var.get()
        try:
            settings = load_settings()
            settings["minimize_to_tray"] = enabled
            save_settings(settings)
            if enabled:
                self._ensure_tray_icon()
                self.root.withdraw()
            else:
                self._stop_tray_icon()
                self._show_window()
        except (OSError, ValueError, TypeError) as error:
            self.minimize_to_tray_var.set(not enabled)
            messagebox.showerror("บันทึกการตั้งค่าไม่สำเร็จ", str(error))

    def _save_current_settings(self) -> dict:
        settings = self._read_settings()
        save_settings(settings)
        return settings

    def _autostart_changed(self) -> None:
        enabled = self.autostart_var.get()
        try:
            settings = self._save_current_settings()
            configure_startup(enabled)
        except (OSError, ValueError, TypeError) as error:
            self.autostart_var.set(not enabled)
            messagebox.showerror("บันทึกการตั้งค่าไม่สำเร็จ", str(error))
            return
        self.status_label.config(
            text="ตั้งค่าเริ่มพร้อม Windows แล้ว"
            if settings["autostart"]
            else "ปิดการเริ่มพร้อม Windows แล้ว"
        )

    def start_monitoring(self) -> None:
        try:
            settings = self._save_current_settings()
        except (OSError, ValueError, TypeError) as error:
            messagebox.showerror("ตรวจสอบการตั้งค่า", str(error))
            return
        if self.monitor is not None and self.monitor.thread.is_alive():
            self.monitor.update(
                settings["ssid"], settings["password"], settings["interval"]
            )
            self.status_label.config(text="กำลังใช้การตั้งค่าใหม่...")
            return
        self.monitor = HotspotMonitor(
            settings["ssid"],
            settings["password"],
            settings["interval"],
            self.events,
        )
        self.start_button.config(text="บันทึกและเริ่มใหม่", state="normal")
        self.stop_button.config(state="normal")
        self.status_label.config(text="เริ่มตรวจสอบฮอตสปอต...")
        self.monitor.start()

    def stop_monitoring(self) -> None:
        if self.monitor is not None:
            self.monitor.stop()
            self.stop_button.config(state="disabled")
            self.status_label.config(text="กำลังหยุดตรวจสอบ...")

    def _process_events(self) -> None:
        try:
            while True:
                event, message = self.events.get_nowait()
                self.status_label.config(text=message)
                if event == "error":
                    self.status_label.config(text=f"เกิดข้อผิดพลาด: {message}")
                elif event == "stopped":
                    self.start_button.config(text="เริ่ม", state="normal")
                    self.stop_button.config(state="disabled")
        except queue.Empty:
            pass
        if self.root.winfo_exists():
            self.root.after(200, self._process_events)

    def close(self) -> None:
        if self.minimize_to_tray_var.get():
            self._hide_to_tray()
            return
        self._exit_application()

    def _exit_application(self) -> None:
        self.closing = True
        self._stop_tray_icon()
        if self.monitor is not None:
            self.monitor.stop()
        self.root.destroy()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--autostart", action="store_true")
    args = parser.parse_args()
    root = tk.Tk()
    HotspotApp(root, start_automatically=args.autostart)
    root.mainloop()


if __name__ == "__main__":
    main()

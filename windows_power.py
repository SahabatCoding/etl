"""Jaga Windows tetap aktif selama jendela ETL. Tidak menjalankan ETL sendiri."""
import ctypes
from ctypes import wintypes
from datetime import datetime, timedelta
import logging
from pathlib import Path
import subprocess
import os
import sys
import time


ROOT = Path(__file__).resolve().parent
PS = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
CONTINUOUS = 0x80000000
SYSTEM_REQUIRED = 1


def powershell(command):
    result = subprocess.run([str(PS), "-NoProfile", "-NonInteractive", "-Command",
                             "$ErrorActionPreference='Stop'; " + command],
                            creationflags=subprocess.CREATE_NO_WINDOW,
                            capture_output=True, text=True, timeout=45, check=True)
    return result.stdout.strip()


def etl_state():
    return powershell(r"""
        $task = Get-ScheduledTask -TaskName 'ETL Outstanding H-1' -TaskPath '\'
        $info = $task | Get-ScheduledTaskInfo
        if ($task.State -in 'Running','Queued') { 'BUSY'; exit 0 }
        $active = Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" |
            Where-Object { $_.CommandLine -match '(?i)(scheduled_etl|main)\.py\b' }
        if ($active) { 'BUSY'; exit 0 }
        if ($task.State -eq 'Ready' -and $info.LastRunTime -ge [datetime]::Today.AddHours(1) -and
            $info.LastTaskResult -eq 0) { 'DONE' } else { 'UNCONFIRMED' }
    """)


def idle_seconds():
    class LastInput(ctypes.Structure):
        _fields_ = [('size', wintypes.UINT), ('ticks', wintypes.DWORD)]

    event = LastInput(ctypes.sizeof(LastInput), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(event)):
        raise ctypes.WinError()
    return ((ctypes.windll.kernel32.GetTickCount() - event.ticks) & 0xffffffff) / 1000


def sleep_allowed(now, deadline, status, idle):
    return (deadline <= now < deadline + timedelta(minutes=1)
            and status == "DONE" and idle >= 600)


def run(check=False):
    start = datetime.now()
    deadline = start.replace(hour=4, minute=0, second=0, microsecond=0)
    if not check and not (start.replace(hour=0, minute=55, second=0, microsecond=0)
                          <= start < deadline):
        logging.info("Di luar jadwal. Tidak melakukan Sleep.")
        return
    power = ctypes.windll.kernel32.SetThreadExecutionState
    power.argtypes = [wintypes.DWORD]
    power.restype = wintypes.DWORD
    if not power(CONTINUOUS | SYSTEM_REQUIRED):
        raise ctypes.WinError()
    try:
        if check:
            logging.info("TEST status=%s idle=%ds. Tanpa Sleep.", etl_state(), idle_seconds())
            return
        logging.info("Menjaga komputer tetap aktif sampai 04.00")
        while (remaining := (deadline - datetime.now()).total_seconds()) > 0:
            time.sleep(min(30, remaining))
        state = etl_state()
        if state == "BUSY":
            logging.info("ETL masih aktif pada 04.00. Lewati Sleep dan tunggu proses selesai.")
            while state == "BUSY":
                time.sleep(60)
                state = etl_state()
            return
        if not sleep_allowed(datetime.now(), deadline, state, idle_seconds()):
            logging.info("Sleep dilewati. Status=%s atau pengguna aktif atau waktu terlewat.", state)
            return
    finally:
        power(CONTINUOUS)
    logging.info("ETL selesai. Meminta Windows Sleep.")
    powershell("""
        Add-Type -AssemblyName System.Windows.Forms
        if (-not [System.Windows.Forms.Application]::SetSuspendState(
            [System.Windows.Forms.PowerState]::Suspend, $false, $false)) { exit 1 }
    """)


if __name__ == "__main__":
    logs = ROOT / "logs"
    logs.mkdir(exist_ok=True)
    logging.basicConfig(filename=logs / "windows_power.log", format="%(asctime)s %(message)s",
                        level=logging.INFO, encoding="utf-8")
    try:
        if sys.argv[1:] not in ([], ["--check"]):
            raise ValueError()
        run(check=bool(sys.argv[1:]))
    except Exception as exc:
        logging.error("Kontrol daya gagal (%s)", type(exc).__name__)
        raise SystemExit(1)

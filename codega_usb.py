import ctypes as c
from ctypes import wintypes as wt
import hashlib, time, sys, subprocess, os
from pathlib import Path

HOME = Path(__file__).resolve().parent
from config import DATA, PAIR, read
import win32event, win32api, winerror

CM = c.WinDLL("cfgmgr32")
GUID = "{eec5ad98-8080-425f-922a-dabf3de3f69a}"


def connected():
    n = wt.ULONG()
    flags = 0x100 | 0x200
    if CM.CM_Get_Device_ID_List_SizeW(c.byref(n), GUID, flags):
        raise OSError("WPD listesi alınamadı")
    buf = c.create_unicode_buffer(n.value)
    if CM.CM_Get_Device_ID_ListW(GUID, buf, n, flags):
        raise OSError("WPD listesi değişti")
    result = set()
    for identifier in buf[:].split("\0"):
        if not identifier.upper().startswith("USB\\VID_05AC&"):
            continue
        dev = wt.ULONG()
        parent = wt.ULONG()
        name = c.create_unicode_buffer(512)
        if (
            CM.CM_Locate_DevNodeW(c.byref(dev), identifier, 0)
            or CM.CM_Get_Parent(c.byref(parent), dev, 0)
            or CM.CM_Get_Device_IDW(parent, name, len(name), 0)
        ):
            raise OSError("USB aygıtı değişti")
        parts = name.value.upper().split("\\")
        if len(parts) == 3 and parts[1].startswith("VID_05AC&"):
            result.add(hashlib.sha256(parts[2].encode()).hexdigest())
    return result


class Edge:
    def __init__(self, active=False):
        self.active = active
        self.samples = 0

    def tick(self, present):
        if not present:
            self.active = False
            self.samples = 0
            return False
        self.samples += 1
        return not self.active and self.samples >= 2


def launch():
    subprocess.Popen(
        [sys.executable, "--app"],
        cwd=DATA,
        env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1"),
    )


def watch():
    _mutex = win32event.CreateMutex(None, False, r"Local\CodegaBackupUsbWatch")
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        return
    paired = PAIR.read_text().strip()
    edge = Edge("--attached" in sys.argv)

    def status(msg):
        (DATA / "usb.txt").write_text(
            time.strftime("%Y-%m-%d %H:%M:%S ") + msg, encoding="utf8"
        )

    status("USB izleyici hazır")
    while (DATA / "settings.json").exists() and not (DATA / "stop.watch").exists():
        if not read().get("auto") or not PAIR.exists():
            return
        paired = PAIR.read_text().strip()
        try:
            if edge.tick(paired in connected()):
                launch()
                edge.active = True
                status("Kayıtlı iPhone bağlandı, tarama istendi")
        except Exception as exc:
            try:
                status(type(exc).__name__)
            except OSError:
                pass
        time.sleep(2)


if __name__ == "__main__":
    watch()

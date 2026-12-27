"""Windows device boundary. Each provider owns detection, storage queries and backup."""

from typing import Protocol
from codega_usb import connected, PAIR
from scan_worker import supervise


class Device(Protocol):
    def paired(self) -> bool: ...
    def storage(self, app) -> list[tuple[str, str, int, int]]: ...
    def backup(self, app, mode, root) -> None: ...


class IPhone:
    def paired(self):
        return PAIR.is_file() and PAIR.read_text().strip() in connected()

    def backup(self, app, mode, root):
        supervise(app, mode, root)

    def storage(self, app):
        app.pythoncom.CoInitialize()
        try:
            shell = app.win32com.client.Dispatch("Shell.Application")
            phones = app.devices(shell)
            if len(phones) != 1 or PAIR.read_text().strip() not in connected():
                return []
            result = []
            for folder in phones[0].GetFolder.Items():
                total = folder.ExtendedProperty("System.Capacity")
                free = folder.ExtendedProperty("System.FreeSpace")
                if total and free is not None and 0 <= int(free) <= int(total):
                    result.append((phones[0].Name, folder.Name, int(total), int(free)))
            return result
        finally:
            app.pythoncom.CoUninitialize()


active: Device = IPhone()

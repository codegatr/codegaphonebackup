import os, sys, time, tempfile, hashlib, json, re, shutil, threading, queue
from pathlib import Path

HOME = Path(__file__).resolve().parent
from config import DATA, read, ensure_target
import pythoncom, win32com.client, win32file, pywintypes

ROOT = Path(read().get("root", "."))
PHOTO = set(
    ".jpg .jpeg .heic .heif .png .dng .gif .tif .tiff .bmp .webp .avif .aae .hif .jxl".split()
)
VIDEO = set(".mov .mp4 .m4v .avi .3gp .mkv .mpg .mpeg .webm".split())
stop = threading.Event()
events = queue.Queue()


class Cancelled(Exception):
    pass


def check():
    if stop.is_set():
        raise Cancelled


def digest(p, dest=None):
    h = hashlib.sha256()
    with p.open("rb") as f:
        while True:
            check()
            block = f.read(4 * 1024 * 1024)
            if not block:
                break
            h.update(block)
            if dest is not None:
                dest.write(block)
    return h.hexdigest()


def prop(item, key):
    try:
        return item.ExtendedProperty("System." + key) or ""
    except pywintypes.com_error:
        return ""


def devices(shell):
    return [
        i
        for i in shell.NameSpace(17).Items()
        if not i.IsFileSystem
        and ("iphone" in i.Name.lower() or "vid_05ac" in i.Path.lower())
    ]


def walk(folder, prefix="", depth=0, notify=None):
    if depth > 15:
        raise RuntimeError("Telefon klasörleri okunamadı.")
    if notify and prefix:
        notify("USB klasörü okunuyor", prefix)
    collection = folder.Items()
    count = collection.Count
    if count == 0 and prefix:
        for _ in range(3):
            check()
            time.sleep(0.6)
            collection = folder.Items()
            count = collection.Count
            if count:
                break
    if not count:
        raise RuntimeError(
            "Boş veya okunamayan klasör. Kilidi açıp tekrar tarayın. " + prefix
        )
    for index in range(count):
        check()
        i = collection.Item(index)
        if i is None:
            raise RuntimeError("USB listesi değişti. Tekrar tarayın.")
        if i.IsFolder:
            yield from walk(i.GetFolder, prefix + i.Name + "/", depth + 1, notify)
        else:
            name = str(prop(i, "FileName") or i.Name)
            ext = str(prop(i, "FileExtension"))
            if ext and not name.lower().endswith(ext.lower()):
                name += ext
            suffix = Path(name).suffix.lower()
            group = (
                "Resimler"
                if suffix in PHOTO
                else "Videolar"
                if suffix in VIDEO
                else None
            )
            if not group:
                yield None
                continue
            size = int(prop(i, "Size") or i.Size)
            if size < 0:
                size += 2**32
            stamp = str(prop(i, "DateModified") or i.ModifyDate or "")
            yield i, prefix + name, name, group, size, stamp
    if folder.Items().Count != count:
        raise RuntimeError("USB klasörü değişti. Tekrar tarayın. " + prefix)


def fetch(shell, item, tmp, size):
    if size <= 0:
        raise ValueError("Dosya boyutu okunamadı.")
    if shutil.disk_usage(tmp).free < size + 10485760:
        raise OSError("Bilgisayarda geçici alan yetersiz.")
    target = shell.NameSpace(str(tmp))
    if target is None:
        raise OSError("Geçici klasör açılamadı.")
    target.CopyHere(item, 4 | 16 | 512 | 1024)
    last = -1
    limit = time.monotonic() + 90
    while time.monotonic() < limit:
        if stop.is_set() and not any(tmp.iterdir()):
            raise Cancelled
        pythoncom.PumpWaitingMessages()
        files = list(tmp.iterdir())
        if len(files) == 1 and files[0].is_file():
            p = files[0]
            n = p.stat().st_size
            if n != last:
                limit = time.monotonic() + 90
                last = n
            if n == size:
                try:
                    handle = win32file.CreateFile(
                        str(p), win32file.GENERIC_READ, 0, None, 3, 0, None
                    )
                    handle.Close()
                    return p
                except pywintypes.error:
                    pass
        time.sleep(0.15)
    raise RuntimeError(
        "USB aktarımı kesildi. Kilidi açıp yeniden bağlayın. Boyut değişiyorsa Özgünleri Koru seçeneğini kontrol edin."
    )


def store(root, src, group, name, size):
    folder = root / group
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    if not name or Path(name).suffix.lower() not in (
        {".vcf"} if group == "Rehber" else PHOTO if group == "Resimler" else VIDEO
    ):
        raise ValueError("Geçersiz dosya adı")
    if os.path.isreserved(name) or folder.is_symlink() or folder.is_junction():
        raise ValueError("Geçersiz hedef adı veya klasör bağlantısı.")
    out = folder / name
    if shutil.disk_usage(folder).free < size + 10485760:
        raise OSError("Yedek hedefinde boş alan yetersiz.")
    with tempfile.NamedTemporaryFile(dir=folder, suffix=".part", delete=False) as f:
        tmp = Path(f.name)
        try:
            sha = digest(src, f)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        if tmp.stat().st_size != size or digest(tmp) != sha:
            raise OSError("NAS kopyası doğrulanamadı.")
        k = 0
        while out.exists():
            if out.is_symlink() or out.is_junction():
                raise OSError("Dosya bağlantısı atlandı.")
            if out.stat().st_size == size and digest(out) == sha:
                return out, sha, False
            k += 1
            out = folder / (
                Path(name).stem
                + "_"
                + sha[:12]
                + ("" if k == 1 else "_" + str(k))
                + Path(name).suffix
            )
        tmp.rename(out)  # Windows refuses replacement
        return out, sha, True
    finally:
        tmp.unlink(missing_ok=True)


def read_index(path, invalid=None):
    records = {}
    if path.exists():
        with path.open("rb") as f:
            for number, line in enumerate(f, 1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                    if not isinstance(row, list):
                        raise ValueError
                    key, group, name, n, h = row
                    if (
                        isinstance(key, str)
                        and key
                        and type(n) is int
                        and n >= 0
                        and isinstance(name, str)
                        and name not in ("", ".", "..")
                        and not os.path.isreserved(name)
                        and group in ("Resimler", "Videolar")
                        and Path(name).name == name
                        and ":" not in name
                        and re.fullmatch("[0-9a-f]{64}", h)
                    ):
                        records[key] = (group, name, n, h)
                    else:
                        raise ValueError
                except (ValueError, TypeError):
                    if invalid is not None:
                        invalid.append(number)
    return records


def transfer(root, idx, db, key, group, name, size, get_source, fast=True, damaged=()):
    if fast and key in db:
        g, old, n, h = db[key]
        p = root / g / old
        if (
            group == g
            and n == size
            and not p.is_symlink()
            and p.is_file()
            and p.stat().st_size == n
            and (g, old) not in damaged
        ):
            return False
    ensure_target(root)
    if shutil.disk_usage(root).free < size + 10485760:
        raise OSError("Hedefte yeterli alan yok. Alan açıp yeniden deneyin.")
    source = get_source()
    ensure_target(root)
    out, h, new = store(root, source, group, name, size)
    row = (group, out.name, size, h)
    if db.get(key) == row:
        return new
    with idx.open("ab") as f:
        f.write(("\n" + json.dumps([key, *row], ensure_ascii=False) + "\n").encode())
        f.flush()
        os.fsync(f.fileno())
    db[key] = row
    return new


def retry_transient(attempt, notify, attached):
    try:
        return attempt()
    except (RuntimeError, pywintypes.com_error):
        if not attached():
            raise ConnectionError("Telefon bağlantısı kesildi.")
        notify()
        if stop.wait(1.5):
            raise Cancelled
        return attempt()


def run(verify=False, root=ROOT):
    import ctypes

    power = ctypes.windll.kernel32.SetThreadExecutionState
    pythoncom.CoInitialize()
    lock = None
    counts = [0, 0, 0, 0]
    last = [None]

    def report(title, detail):
        last[0] = (title, detail, counts.copy())
        events.put(last[0])
        try:
            (DATA / "durum.txt").write_text(
                time.strftime("%H:%M:%S ") + title + " " + str(counts), encoding="utf-8"
            )
        except OSError:
            pass

    try:
        report("Hedef kontrol ediliyor", str(root))
        ensure_target(root)
        if not root.is_dir():
            raise OSError(
                "Yedek klasörüne erişilemiyor. Hedef bağlantısını kontrol edin."
            )
        for group in ("Resimler", "Videolar", ".kayit"):
            folder = root / group
            if folder.is_symlink() or folder.is_junction():
                raise OSError("Hedef klasörü bir bağlantı.")
            folder.mkdir(exist_ok=True)
        try:
            lock = win32file.CreateFile(
                str(root / ".kayit" / "sync.lock"),
                win32file.GENERIC_WRITE,
                0,
                None,
                4,
                0,
                None,
            )
        except pywintypes.error as e:
            if e.winerror == 32:
                raise RuntimeError("Başka bir eşitleme açık.")
            raise
        idx = root / ".kayit" / "dosyalar.jsonl"
        invalid = []
        db = read_index(idx, invalid)
        repair = root / ".kayit" / "repair.json"
        damaged = set()
        if repair.is_file():
            damaged = {tuple(x) for x in json.loads(repair.read_text(encoding="utf8"))}
        if invalid:
            counts[3] += len(invalid)
            (root / ".kayit" / "okunamayan-satirlar.txt").write_text(
                "\n".join(map(str, invalid)), encoding="utf8"
            )
            report(
                "Arşiv kaydı eksik",
                f"{len(invalid)} satır okunamadı. Geçerli kayıtlar korunuyor.",
            )
        if isinstance(verify, tuple):
            if verify[0] == "export":
                from apple_export import send

                power(0x80000001)
                send(sys.modules[__name__], root, verify[1], db, idx, report, counts)
                return
            from vault import extra

            extra(verify, root, report, counts, check, digest, store)
            return
        if verify:
            unique = {(g, name): (n, h) for g, name, n, h in db.values()}
            errors = []
            broken = []
            for pos, ((g, name), (n, h)) in enumerate(unique.items(), 1):
                check()
                report("Arşiv doğrulanıyor", f"{pos} / {len(unique)}    {name}")
                p = root / g / name
                if (
                    p.is_symlink()
                    or not p.is_file()
                    or p.stat().st_size != n
                    or digest(p) != h
                ):
                    errors.append(g + "/" + name)
                    broken.append((g, name))
                    counts[3] += 1
                else:
                    counts[2] += 1
            ensure_target(root)
            temp = repair.with_suffix(".new")
            temp.write_text(json.dumps(broken), encoding="utf8")
            temp.replace(repair)
            if invalid:
                errors.append(f"Okunamayan kayıt satırı sayısı {len(invalid)}")
            if errors:
                (root / ".kayit" / "sorunlar.txt").write_text(
                    "\n".join(errors), encoding="utf-8"
                )
                report(
                    "Eksik veya değişmiş dosya var",
                    "Sonraki USB taraması eksik medyayı yeniden dener.",
                )
            else:
                report(
                    "Doğrulama tamamlandı" if unique else "Kayıtlı dosya yok",
                    f"{len(unique)} dosya kontrol edildi.",
                )
            return
        shell = win32com.client.Dispatch("Shell.Application")
        report(
            "USB bağlantısı kontrol ediliyor",
            "Telefonun kilidini açın. Yanıt alınamıyorsa USB kablosunu yeniden takın.",
        )
        phones = devices(shell)
        for attempt in range(24):
            if phones and len(phones) != 1:
                break
            if phones and any(
                f.IsFolder and f.GetFolder.Items().Count
                for f in phones[0].GetFolder.Items()
            ):
                break
            report(
                "iPhone bekleniyor",
                "USB ile bağlayın, kilidi açın ve Güven’i seçin. Erişim yeniden kontrol ediliyor.",
            )
            if stop.wait(2.5):
                raise Cancelled
            phones = devices(shell)
        if not phones:
            report(
                "iPhone bekleniyor",
                "USB ile bağlayın, kilidi açın ve Güven’i seçin. Ardından Tekrar tara’ya basın.",
            )
            return
        if len(phones) > 1:
            raise RuntimeError("Yalnızca yedeklenecek iPhone bağlı kalsın.")
        from codega_usb import connected, PAIR

        if not PAIR.is_file() or PAIR.read_text().strip() not in connected():
            raise RuntimeError("Kayıtlı iPhone bağlı değil.")
        phone = phones[0]
        power(0x80000001)
        report("iPhone taranıyor", phone.Name)
        seen = 0
        failures = []

        def note_failure(path, exc):
            failures.append(path)
            counts[3] += 1
            folder = root / "Raporlar"
            folder.mkdir(exist_ok=True)
            with (folder / "USB-hatalari.txt").open("a", encoding="utf8") as log:
                log.write(
                    time.strftime("%Y-%m-%d %H:%M:%S ") + path + "  " + str(exc) + "\n"
                )

        for entry in walk(phone.GetFolder, notify=report):
            if entry is None:
                counts[3] += 1
                continue
            item, relative, name, group, size, stamp = entry
            seen += 1
            key = hashlib.sha256(
                json.dumps([phone.Path, relative, size, stamp]).encode()
            ).hexdigest()
            if seen % 20 == 1 or key not in db:
                report("Yedekleniyor", name)
            import contextlib

            if seen % 100 == 1:
                ensure_target(root)

            def attempt():
                with contextlib.ExitStack() as stack:

                    def source():
                        d = stack.enter_context(
                            tempfile.TemporaryDirectory(
                                prefix="iphone-", ignore_cleanup_errors=True
                            )
                        )
                        return fetch(shell, item, Path(d), size)

                    return transfer(
                        root,
                        idx,
                        db,
                        key,
                        group,
                        name,
                        size,
                        source,
                        bool(stamp) and verify is not None,
                        damaged,
                    )

            try:
                new = retry_transient(
                    attempt,
                    lambda: report("Tekrar deneniyor", name),
                    lambda: PAIR.read_text().strip() in connected(),
                )
            except (RuntimeError, pywintypes.com_error, ValueError) as err:
                note_failure(relative, err)
                if PAIR.read_text().strip() not in connected():
                    raise ConnectionError("Telefon bağlantısı kesildi.") from err
                if len(failures) >= 5:
                    raise RuntimeError(
                        "Beş dosya okunamadı. Raporlar / USB-hatalari.txt"
                    ) from err
                continue
            counts[(0 if group == "Resimler" else 1) if new else 2] += 1
        if not seen:
            report(
                "Medya bulunamadı",
                "Telefonun kilidini ve USB erişim iznini kontrol edin.",
            )
        elif not devices(shell) or not any(
            f.IsFolder and f.GetFolder.Items().Count for f in phone.GetFolder.Items()
        ):
            report("Bağlantı kesildi", "Telefonu bağlayıp tekrar tarayın.")
        elif failures or invalid:
            report(
                "Tarama eksik",
                f"{len(failures)} dosya hatası, {len(invalid)} kayıt hatası. Raporları kontrol edin.",
            )
        else:
            ensure_target(root)
            report(
                "Tarama tamamlandı",
                f"{seen} medya dosyası işlendi. Desteklenmeyen dosya sayısı {counts[3]}.",
            )
    except ConnectionError as exc:
        report("Bağlantı kesildi", str(exc))
    except Cancelled:
        report("Durduruldu", "Doğrulanmış kopyalar korundu.")
    except Exception as e:
        counts[3] += 1
        report("İşlem kesildi", str(e))
    finally:
        if lock:
            try:
                from vault import log

                log(root, verify, last[0])
            finally:
                lock.Close()
        power(0x80000000)
        pythoncom.CoUninitialize()


if __name__ == "__main__":
    from dashboard import gui

    gui(sys.modules[__name__])

"""One-way import of user-selected Apple export packages. No account or sync service."""

from pathlib import Path
import os, zipfile, hashlib, json, re, stat, tempfile, shutil, time
from config import ensure_target


def parts(info):
    s = info.filename.replace("\\", "/")
    tokens = s.rstrip("/").split("/")
    if (
        info.flag_bits & 1
        or stat.S_ISLNK(info.external_attr >> 16)
        or any(x in ("", ".", "..") or ":" in x or "\0" in x for x in tokens)
    ):
        raise ValueError("Güvensiz veya şifreli ZIP girdisi.")

    def safe(x):
        result = re.sub(r'[<>:"|?*\x00-\x1f]', "_", x).rstrip(" .")
        if not result or os.path.isreserved(result):
            result = "_" + result
        return result

    return [safe(x) for x in tokens]


def child(parent, name):
    p = parent / name
    if p.is_symlink() or p.is_junction():
        raise OSError("Hedefte klasör bağlantısı var.")
    p.mkdir(exist_ok=True)
    return p


def send(app, root, archives, db, idx, report, c):
    known = {}
    for g, n, sz, h in db.values():
        known[(g, h)] = root / g / n
    checked = set()
    tag = time.strftime("%Y%m%d-%H%M%S")
    logs = child(root, "Raporlar")
    logfile = logs / ("Apple-" + tag + ".jsonl")

    def journal(row):
        with logfile.open("a", encoding="utf8") as log:
            log.write(json.dumps(row, ensure_ascii=False) + "\n")

    ensure_target(root)
    failures = 0
    count = 0
    for archive in map(Path, archives):
        app.check()
        report("Apple paketi açılıyor", archive.name)
        try:
            with zipfile.ZipFile(archive) as z:
                for member in z.infolist():
                    app.check()
                    if member.is_dir():
                        continue
                    count += 1
                    try:
                        if count % 20 == 1:
                            ensure_target(root)
                        path = parts(member)
                        name = path[-1]
                        suffix = Path(name).suffix.lower()
                        media = suffix in app.PHOTO | app.VIDEO
                        if media:
                            group = "Resimler" if suffix in app.PHOTO else "Videolar"
                            folder = child(root, group)
                            if member.file_size == 0:
                                raise ValueError("Boş medya dosyası")
                        else:
                            folder = child(root, "Apple Verileri")
                            for part in [archive.stem, *path[:-1]]:
                                folder = child(folder, part)
                        report("Apple verileri aktarılıyor", f"{count}   ·   {name}")
                        if member.file_size + 10485760 > shutil.disk_usage(root).free:
                            raise OSError("Hedefte yeterli alan yok.")
                        with tempfile.NamedTemporaryFile(
                            dir=folder, suffix=".part", delete=False
                        ) as f:
                            tmp = Path(f.name)
                        try:
                            sha = hashlib.sha256()
                            with z.open(member) as src, tmp.open("wb") as dst:
                                while block := src.read(4194304):
                                    app.check()
                                    sha.update(block)
                                    dst.write(block)
                                dst.flush()
                                os.fsync(dst.fileno())
                            h = sha.hexdigest()
                            if (
                                tmp.stat().st_size != member.file_size
                                or app.digest(tmp) != h
                            ):
                                raise OSError("Kopya doğrulanamadı.")
                            same = known.get((group, h)) if media else None
                            out = folder / name
                            new = False
                            if (
                                same
                                and same.is_file()
                                and not same.is_symlink()
                                and (same in checked or app.digest(same) == h)
                            ):
                                out = same
                            else:
                                number = 0
                                while out.exists():
                                    if out.is_symlink() or out.is_junction():
                                        raise OSError("Hedefte bağlantı var.")
                                    if out.is_file() and app.digest(out) == h:
                                        break
                                    number += 1
                                    out = folder / (
                                        Path(name).stem
                                        + "_"
                                        + h[:12]
                                        + "_"
                                        + str(number)
                                        + suffix
                                    )
                                else:
                                    tmp.rename(out)
                                    new = True
                            if media:
                                checked.add(out)
                                known[(group, h)] = out
                                key = hashlib.sha256(
                                    ("apple-export:" + h).encode()
                                ).hexdigest()
                                row = (group, out.name, member.file_size, h)
                                if db.get(key) != row:
                                    with idx.open("ab") as f:
                                        f.write(
                                            (
                                                "\n" + json.dumps([key, *row]) + "\n"
                                            ).encode()
                                        )
                                    db[key] = row
                            c[(1 if suffix in app.VIDEO else 0) if new else 2] += 1
                            journal(
                                [
                                    archive.name,
                                    member.filename,
                                    str(out.relative_to(root)),
                                    member.file_size,
                                    h,
                                    "yeni" if new else "mevcut",
                                ]
                            )
                        finally:
                            tmp.unlink(missing_ok=True)
                    except (
                        OSError,
                        ValueError,
                        zipfile.BadZipFile,
                        NotImplementedError,
                    ) as exc:
                        failures += 1
                        c[3] += 1
                        journal([archive.name, member.filename, "hata", str(exc)])
                        if failures >= 20:
                            raise RuntimeError(
                                "Çok sayıda hata. Apple aktarım raporunu kontrol edin."
                            )
        except (OSError, zipfile.BadZipFile) as exc:
            c[3] += 1
            failures += 1
            journal([archive.name, "hata", str(exc)])
    if not count and not failures:
        report("Paket boş", "ZIP içinde dosya yok.")
    else:
        report(
            "Aktarım eksik" if failures else "Apple aktarımı tamamlandı",
            f"{count} dosya   ·   Raporlar / {logfile.name}",
        )


def dialog(w, root, start, busy):
    import tkinter as tk
    from tkinter import filedialog
    import webbrowser

    box = tk.Toplevel(w)
    box.title("CODEGA   /   Apple arşivi")
    box.transient(w)
    box.resizable(False, False)
    box.grab_set()
    body = tk.Frame(box, bg="white", padx=28, pady=22)
    body.pack()

    def text(s, sz=15, b=False):
        tk.Label(
            body,
            text=s,
            anchor="w",
            justify="left",
            wraplength=515,
            font=("Segoe UI", -sz, "bold" if b else "normal"),
            bg="white",
            fg="#16263A",
        ).pack(anchor="w", pady=6)

    def button(s, fn):
        tk.Button(
            body,
            text=s,
            command=fn,
            cursor="hand2",
            bg="#0066CC",
            fg="white",
            font=("Segoe UI", -14, "bold"),
            relief="flat",
            padx=14,
            pady=6,
        ).pack(anchor="w", pady=5)

    text("iCloud’dan tek seferlik aktarım", 23, True)
    text("1   Apple’dan verilerinin bir kopyasını iste", 16, True)
    text(
        "Fotoğraflar, iCloud Drive ve diğer istediğin kategorileri seç. Apple paketleri hazırladığında ZIP dosyalarını indir. Eşzamanlama gerekmez."
    )
    button(
        "Apple Veri ve Gizlilik sayfası  ↗",
        lambda: webbrowser.open("https://privacy.apple.com/"),
    )
    text("2   İndirdiğin ZIP dosyalarını seç", 16, True)
    text(
        "Medya Resimler ve Videolar’a, kalan dosyalar Apple Verileri’ne kaydedilir. Dosyalar ayrıca şifrelenmez. Apple hesabındaki içerikler değişmez."
    )

    def choose():
        files = filedialog.askopenfilenames(
            parent=box,
            title="Apple dışa aktarım paketleri",
            filetypes=[("ZIP", "*.zip")],
        )
        if files:
            box.destroy()
            start(("export", files))

    if busy:
        text("ZIP aktarımı için devam eden işlemin bitmesini bekle.", 14, True)
    else:
        button("ZIP paketlerini seç ve aktar", choose)
    text("iCloud aygıt yedeği bu paketlere dahil değildir.", 13)
    w.wait_window(box)

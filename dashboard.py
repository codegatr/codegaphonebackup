import tkinter as tk
from tkinter import filedialog, messagebox
import time, threading, queue, os, sys, shutil
from pathlib import Path
import win32event, win32api, winerror
import apple_export, updates
from config import EXE, DATA
from version import VERSION
from vault import history, apple_sources
from device import active

BRAND = "CODEGA iPhone Backup Solutions"
INK = "#191A1E"
GRAY = "#60636D"
BLUE = "#0066CC"
BG = "#F5F5F7"


def size(n):
    for u in ["B", "KB", "MB", "GB", "TB"]:
        if n < 1000 or u == "TB":
            return f"{n:.1f} {u}".replace(".", ",")
        n /= 1000


def stats(root):
    from config import ensure_target

    ensure_target(root)
    if not root.is_dir():
        raise OSError("Hedef erişilemiyor")
    result = []
    for folder in ("Resimler", "Videolar", "Rehber", "Cihaz-Yedekleri"):
        p = root / folder
        count = n = aae = 0
        if p.is_dir():
            for f in os.scandir(p):
                if not f.is_file() or Path(f.name).suffix.lower() == ".part":
                    continue
                if Path(f.name).suffix.lower() == ".aae":
                    aae += 1
                else:
                    count += 1
                n += f.stat().st_size
        result.append((count, n, aae))
    return result, shutil.disk_usage(root), history(root)


def gui(app, test=False):
    request = win32event.CreateEvent(
        None, False, False, r"Local\CodegaBackupScanRequest" + ("TEST" if test else "")
    )
    _mutex = win32event.CreateMutex(
        None, False, r"Local\CodegaBackupWindow" + ("TEST" if test else "")
    )
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        win32event.SetEvent(request)
        return
    w = tk.Tk()
    w.title(BRAND)
    w.iconbitmap(str(app.HOME / "codega.ico"))
    w.configure(bg=BG)
    w.resizable(False, False)
    c = tk.Canvas(w, width=1004, height=686, bg=BG, highlightthickness=0)
    c.pack()
    imgs = {
        p.stem: tk.PhotoImage(file=str(p))
        for p in app.HOME.glob("*.png")
        if p.stem in ["hero", "logo"]
        or p.stem.endswith(("230", "472", "956", "146", "124"))
    }
    root = app.ROOT
    changes = queue.Queue()
    state = dict(
        busy=False,
        title="Arşiv hazır",
        detail="iPhone bağlandığında otomatik tarama başlar.",
        counts=None,
        page=0,
        data=None,
        usb=False,
        loading=False,
        nas="Kontrol ediliyor",
        offset=0,
        phone=[],
        reading=False,
        at=0,
    )
    state.update(
        release=None,
        updating=False,
        checking=False,
        status="Güncellemeler denetleniyor",
    )

    def check_release():
        if state["checking"] or state["updating"]:
            return
        state.update(checking=True, status="Güncellemeler denetleniyor…")

        def task():
            try:
                changes.put(("release", updates.latest()))
            except Exception:
                changes.put(("offline", None))

        threading.Thread(target=task, daemon=True).start()
        draw()

    def show_panel():
        from update_panel import UpdatePanel

        existing = state.get("panel")
        if existing and existing.alive():
            existing.w.lift()
            return
        if not state["release"]:
            return
        state["panel"] = UpdatePanel(
            w, state["release"], lambda: state["busy"], begin_update
        )

    def upgrade():
        if state["updating"]:
            return
        if not state["release"]:
            return check_release()
        show_panel()

    def begin_update():
        release = state["release"]
        if state["updating"] or state["busy"] or not release:
            return
        if not getattr(sys, "frozen", False) or Path(sys.executable) != EXE:
            import webbrowser

            state["panel"].close()
            return webbrowser.open(updates.SITE)
        state.update(updating=True, status="Güncelleme indiriliyor…")
        draw()

        def task():
            try:
                package = updates.download(
                    release, DATA, lambda n: changes.put(("bytes", n))
                )
                changes.put(("verifying", None))
                try:
                    updates.replace(EXE, package, release[2])
                finally:
                    package.unlink(missing_ok=True)
                changes.put(("installed", release[0]))
            except Exception as e:
                changes.put(("failed", str(e)))

        threading.Thread(target=task).start()

    def image(x, y, key):
        c.create_image(x, y, image=imgs[key], anchor="nw")

    def txt(x, y, s, sz=14, col=INK, bold=False, anchor="w", font="Segoe UI"):
        return c.create_text(
            x,
            y,
            text=s,
            font=(font, -sz, "bold" if bold else "normal"),
            fill=col,
            anchor=anchor,
        )

    def line(x, y, x2, y2, col="#E4EAF3", width=1):
        c.create_line(x, y, x2, y2, fill=col, width=width)

    def dot(x, y, r, col):
        c.create_oval(x - r, y - r, x + r, y + r, outline="", fill=col)

    zones = []

    def action(x, y, a, b, fn):
        zones.append((x, y, x + a, y + b, fn))

    def hit(event):
        return next(
            (
                f
                for x, y, a, b, f in reversed(zones)
                if x <= event.x <= a and y <= event.y <= b
            ),
            None,
        )

    def click(e):
        f = hit(e)
        if f:
            f()

    c.bind("<Button-1>", click)
    c.bind("<Motion>", lambda e: c.configure(cursor="hand2" if hit(e) else ""))

    def pill(x, y, width, h, bg):
        c.create_oval(x, y, x + h, y + h, fill=bg, outline="")
        c.create_oval(x + width - h, y, x + width, y + h, fill=bg, outline="")
        c.create_rectangle(x + h / 2, y, x + width - h / 2, y + h, fill=bg, outline="")

    def btn(x, y, s, fn, color="dim", n=124):
        if n != 146:
            image(x, y, color + str(n))
        h = 34 if n == 124 else 38
        if n == 146:
            pill(x, y, n, h, "#FBFBFD" if color == "mint" else "#412530")
        txt(
            x + n / 2,
            y + h / 2,
            s,
            14,
            {"blue": "white", "red": "#FFB8BD", "mint": "#111218"}.get(color, BLUE),
            True,
            "center",
        )
        action(x, y, n, h, fn)

    def openpath(group):
        try:
            from config import ensure_target

            ensure_target(root)
            p = root / group
            if not p.exists():
                return messagebox.showinfo(
                    BRAND, "Bu klasör ilk arşivleme sırasında oluşturulur."
                )
            os.startfile(p)
        except OSError as exc:
            messagebox.showerror(BRAND, str(exc))

    def page(n, off=0):
        state.update(page=n, offset=off)
        draw()

    def contacts():
        p = filedialog.askopenfilename(
            title="Kişiler’den dışa aktardığınız vCard dosyasını seçin",
            filetypes=[("vCard", "*.vcf")],
        )
        if p and messagebox.askokcancel(
            "Rehber arşivi",
            "VCF dosyası hedefte şifresiz saklanacak. Devam edilsin mi?",
        ):
            start(("contacts", Path(p)))

    def apple():
        folders = list(apple_sources())
        if not folders:
            return messagebox.showinfo(
                "Şifreli cihaz yedeği",
                "Yerel Apple yedeği bulunamadı.\n\nApple Aygıtları uygulamasında iPhone’u seçin. Yerel yedeklemeyi şifrele seçeneğini açıp bir parola belirleyin ve yedeği alın. Parolayı güvenli bir yerde saklayın.\n\nİşlem tamamlandıktan sonra Apple Aygıtları’nı kapatıp buraya dönün. CODEGA mevcut yedeği hedefe kopyalar.",
            )
        p = filedialog.askdirectory(
            title="Manifest.plist içeren tamamlanmış yedek klasörünü seçin",
            initialdir=str(folders[0].parent),
        )
        if p:
            if Path(p) not in folders:
                return messagebox.showerror(
                    BRAND, "MobileSync altında bir cihaz yedeği seçin."
                )
            if messagebox.askokcancel(
                "Cihaz arşivi",
                "Apple Aygıtları kapalı olmalı. Yedek parolasını saklayın. Apple’ın şifrelediği veriler korunur, ZIP ayrıca şifrelenmez. Devam edilsin mi?",
            ):
                start(("apple", Path(p)))

    def refresh():
        if state["loading"]:
            state["again"] = True
            return
        state["loading"] = True

        def task():
            try:
                changes.put(("data", stats(root)))
            except Exception as exc:
                changes.put(("error", str(exc)))

        threading.Thread(target=task, daemon=True).start()

    def start(mode=False):
        if state["busy"] or state["updating"]:
            return
        if state.get("installed"):
            return messagebox.showinfo(
                BRAND, "Güncelleme kuruldu. Yeni işlem için uygulamayı yeniden açın."
            )
        state.update(
            mode=mode,
            busy=True,
            title="İşlem başlıyor",
            detail="Hedef bağlantısı kontrol ediliyor.",
            counts=None,
            page=0,
        )
        app.stop.clear()

        def worker():
            try:
                if mode is False or mode is None:
                    active.backup(app, mode, root)
                else:
                    app.run(mode, root)
            except Exception as exc:
                app.events.put(("İşlem hatası", str(exc), [0, 0, 0, 1]))
            finally:
                app.events.put(None)

        draw()
        threading.Thread(target=worker).start()

    def settings():
        import subprocess

        subprocess.Popen([sys.executable, "--settings"])
        w.destroy()

    def halt():
        state.pop("reconnect", None)
        app.stop.set()
        state.update(
            title="Durduruluyor", detail="Devam eden USB işleminin bitmesi bekleniyor."
        )
        draw()

    def draw():
        zones.clear()
        c.delete("all")
        c.configure(cursor="")
        c.create_rectangle(0, 0, 1005, 74, fill="white", outline="")
        image(25, 17, "logo")
        txt(77, 26, "CODEGA", 21, INK, True)
        txt(77, 49, "iPhone Backup Solutions", 13, GRAY)
        pill(298, 17, 390, 40, "#EFF1F5")
        for i, label in enumerate(("Yedekleme", "Araçlar", "Geçmiş")):
            x = 301 + i * 128
            active = state["page"] == i
            if active:
                pill(x, 20, 128, 34, "white")
            txt(x + 64, 37, label, 14, INK if active else GRAY, active, "center")
            action(x, 17, 128, 40, lambda n=i: page(n))
        dot(752, 37, 5, "#0EAC83" if state["usb"] else "#91A3BC")
        txt(
            765, 37, "iPhone bağlı" if state["usb"] else "USB bekleniyor", 13, INK, True
        )
        txt(977, 37, "Ayarlar", 14, BLUE if not state["busy"] else GRAY, True, "e")
        if not state["busy"] and not state["updating"] and not state.get("installed"):
            action(899, 14, 79, 46, settings)
        data = state["data"]
        rows = data[2] if data else []
        version_text = "v" + VERSION + "   ·   " + state["status"]
        txt(
            25,
            656,
            version_text,
            13,
            BLUE if state["release"] else GRAY,
            bool(state["release"]),
        )
        if not state.get("installed"):
            action(23, 636, 496, 40, upgrade)
        txt(978, 656, "Arşiv klasörünü aç   ↗", 14, BLUE, True, "e")
        action(787, 636, 195, 40, lambda: openpath(""))
        if state["page"] != 0:
            image(24, 93, "card956")
            if state["page"] == 1:
                txt(49, 130, "Arşiv araçları", 22, INK, True)
                tools = [
                    (
                        "iCloud’dan aktar",
                        "Apple’dan indirdiğiniz ZIP paketlerini içe alın.",
                        lambda: apple_export.dialog(w, root, start, state["busy"]),
                    ),
                    ("Rehber ekle", "Bir VCF dosyasını arşivleyin.", contacts),
                    (
                        "Cihaz yedeği",
                        "Apple Aygıtları ile oluşturulan şifreli yedeği saklayın.",
                        apple,
                    ),
                    (
                        "Medyayı doğrula",
                        "Kayıtlı dosyaları SHA-256 ile kontrol edin.",
                        lambda: start(True),
                    ),
                    (
                        "Kopyaları bul",
                        "Aynı içeriği taşıyanları silmeden raporlayın.",
                        lambda: start(("duplicates", None)),
                    ),
                    (
                        "Derin tara",
                        "Telefondaki tüm medyayı tekrar okuyun.",
                        lambda: start(None),
                    ),
                    (
                        "Raporları aç",
                        "Kontrol ve aktarım kayıtlarını görüntüleyin.",
                        lambda: openpath("Raporlar"),
                    ),
                ]
                for i, (name, desc, fn) in enumerate(tools):
                    y = 180 + i * 45
                    enabled = (i in (0, 6) or not state["busy"]) and not state[
                        "updating"
                    ]
                    line(49, y - 22, 952, y - 22)
                    txt(51, y, name, 15, INK if enabled else GRAY, True)
                    txt(284, y, desc, 14, GRAY)
                    txt(
                        949,
                        y,
                        "→" if enabled else "Bekliyor",
                        15,
                        BLUE if enabled else GRAY,
                        True,
                        "e",
                    )
                    if enabled:
                        action(45, y - 21, 914, 43, fn)
            else:
                txt(49, 130, "İşlem geçmişi", 22, INK, True)
                off = state["offset"]
                if off:
                    btn(698, 112, "Önceki", lambda: page(2, max(0, off - 7)))
                if off + 7 < len(rows):
                    btn(835, 112, "Sonraki", lambda: page(2, off + 7))
                for x, label in [
                    (50, "TARİH"),
                    (242, "İŞLEM"),
                    (435, "SONUÇ"),
                    (785, "YENİ   /   AYNI   /   UYARI"),
                ]:
                    txt(x, 174, label, 12, GRAY, True)
                if not rows:
                    txt(50, 228, "Henüz kayıt yok.", 14, GRAY)
                for i, (d, m, t, counts) in enumerate(rows[off : off + 7]):
                    y = 208 + 40 * i
                    line(49, y - 19, 954, y - 19)
                    for x, label in [
                        (50, d),
                        (242, m),
                        (435, t),
                        (
                            795,
                            f"{sum(counts[:2])}     /     {counts[2]}     /     {counts[3]}",
                        ),
                    ]:
                        txt(x, y, label, 14)
            txt(45, 541, state["title"], 17, INK, True)
            txt(45, 576, state["detail"][:92], 14, GRAY)
            if state["busy"]:
                btn(806, 529, "Durdur", halt, "red", 146)
            else:
                btn(806, 529, "Ana ekran", lambda: page(0))
            return
        image(24, 92, "hero")
        txt(52, 120, "iPhone    /    USB yedekleme", 14, "#9BCBFF", True)
        headline = state["title"]
        txt(51, 157, headline[:35], 31 if len(headline) < 27 else 23, "white", True)
        detail = state["detail"].replace("\n", " ")
        if len(detail) > 53:
            action(
                46,
                171,
                452,
                40,
                lambda: messagebox.showinfo(state["title"], state["detail"]),
            )
        txt(52, 192, detail[:53] + ("…" if len(detail) > 53 else ""), 14, "#D3DFF9")
        if state["busy"]:
            btn(52, 227, "Durdur", halt, "red", 146)
            c.create_rectangle(52, 279, 491, 282, fill="#344E7A", outline="")
            x = 52 + int(time.monotonic() * 190) % 355
            c.create_rectangle(
                x, 279, x + 82, 282, fill="#66BDFF", outline="", tags="pulse"
            )
        elif state.get("installed"):
            btn(52, 227, "Uygulamayı kapat", w.destroy, "mint", 146)
        else:
            btn(52, 227, "Şimdi yedekle", start, "mint", 146)
        if state["counts"] is not None:
            a, b, k, e = state["counts"]
            txt(
                217,
                246,
                f"{a + b} yeni     ·     {k} aynı / doğrulandı     ·     {e} uyarı",
                13,
                "#E4ECFF",
            )
        else:
            txt(218, 246, "Telefondan dosya silinmez", 13, "#DBE7FF")
        for i, (label, g, col, icon) in enumerate(
            [
                ("Resimler", "Resimler", "#2B6BF3", "\ue91b"),
                ("Videolar", "Videolar", "#8651E4", "\ue714"),
                ("Rehber", "Rehber", "#058873", "\ue716"),
                ("Cihaz yedekleri", "Cihaz-Yedekleri", "#CE7626", "\ue8d7"),
            ]
        ):
            x = 24 + i * 242
            image(x, 310, "card230")
            txt(x + 17, 334, icon, 18, col, font="Segoe MDL2 Assets")
            txt(x + 45, 334, label, 14, GRAY, True)
            txt(x + 209, 334, "↗", 16, GRAY, False, "e")
            n, b, aae = data[0][i] if data else (0, 0, 0)
            txt(x + 16, 375, str(n) if data else "—", 29, INK, True)
            txt(
                x + 210,
                376,
                size(b) if n or b else ("VCF" if i == 2 else "ZIP" if i == 3 else "—"),
                13,
                GRAY,
                False,
                "e",
            )
            if aae:
                txt(x + 17, 402, f"+ {aae} düzenleme dosyası", 11, GRAY)
            action(x, 310, 230, 106, lambda name=g: openpath(name))

        def meter(x, title, tag, total, free, accent, caption, footer):
            image(x, 430, "card472")
            txt(x + 20, 456, title[:30], 17, INK, True)
            txt(x + 450, 456, tag, 13, "#008361" if total else GRAY, True, "e")
            if total:
                pct = (total - free) / total
                txt(x + 20, 490, size(free) + " boş", 20, INK, True)
                txt(x + 450, 490, size(total) + " toplam", 14, GRAY, False, "e")
                line(x + 21, 516, x + 450, 516, "#E4EAF6", 8)
                if pct:
                    line(x + 21, 516, x + 21 + 429 * pct, 516, accent, 8)
                txt(x + 20, 542, size(total - free) + " kullanılıyor", 14, GRAY)
                txt(
                    x + 450,
                    542,
                    f"%{pct * 100:.1f} dolu".replace(".", ","),
                    14,
                    INK,
                    True,
                    "e",
                )
            else:
                txt(
                    x + 20,
                    511,
                    "Kapasite bilgisi alınamadı"
                    if tag != "Bağlı değil"
                    else "USB ile kayıtlı iPhone’u bağlayın.",
                    14,
                    GRAY,
                )
            line(x + 20, 562, x + 450, 562)
            txt(x + 20, 592, caption, 13, GRAY)
            txt(x + 450, 592, footer, 13, INK, True, "e")

        current = state["phone"]
        name, kind, total, free = current[0] if current else ("iPhone", "", None, None)
        last = next((r for r in rows if r[2] == "Tarama tamamlandı"), None)
        meter(
            24,
            name,
            "USB   •   Bağlı" if state["usb"] else "Bağlı değil",
            total,
            free,
            "#2085F5",
            "Son başarılı tarama",
            last[0] if last else "Henüz kayıt yok",
        )
        disk = data[1] if data else None
        meter(
            508,
            "Yedek hedefi",
            state["nas"],
            disk.total if disk else None,
            disk.free if disk else None,
            "#7655D9",
            "Arşiv  /  " + root.name[:24],
            size(sum(r[1] for r in data[0])) if data else "—",
        )

    def poll():
        update = False
        while not changes.empty():
            what, v = changes.get()
            panel = state.get("panel")
            if what in ("bytes", "verifying"):
                if panel and panel.alive():
                    if what == "bytes":
                        panel.received = v
                    else:
                        panel.stage = "checking"
                state["status"] = (
                    "Paket doğrulanıyor…"
                    if what == "verifying"
                    else f"İndiriliyor   %{int(v * 100 / state['release'][3])}"
                )
                update = True
                continue
            if what in ("release", "offline", "installed", "failed"):
                state.update(checking=False, updating=False)
                if what == "release":
                    state.update(
                        release=v,
                        status=(v[0] + " hazır   ·   Güncelle →")
                        if v
                        else "Güncel   ·   Tekrar denetle",
                    )
                    if v:
                        w.after_idle(show_panel)
                elif what == "installed":
                    if panel and panel.alive():
                        panel.stage = "done"
                    state.update(
                        release=None,
                        installed=True,
                        status=v + " kuruldu   ·   Yeniden açın",
                    )
                elif what == "failed":
                    state.update(status="Güncelleme başarısız   ·   Yeniden dene")
                    if panel and panel.alive():
                        panel.stage = "error"
                    else:
                        messagebox.showerror("Güncelleme", v)
                else:
                    state.update(status="Sürüm kontrol edilemedi   ·   Yeniden dene")
                update = True
                continue
            if what == "phone":
                state.update(phone=v if state["usb"] else [], reading=False)
                update = True
                continue
            state.update(
                data=v if what == "data" else None,
                nas="Bağlı" if what == "data" else "Erişim yok",
                loading=False,
            )
            if state.pop("again", False):
                refresh()
            update = True
        while not app.events.empty():
            e = app.events.get()
            if e is None:
                state["busy"] = False
                state["at"] = 0
                refresh()
                if state.pop("reconnect", False) and state["title"] in (
                    "İşlem kesildi",
                    "Bağlantı kesildi",
                    "USB işlemi kesildi",
                ):
                    w.after(750, start)
            else:
                state.update(title=e[0], detail=e[1], counts=e[2])
            update = True
        if win32event.WaitForSingleObject(request, 0) == 0:
            w.deiconify()
            w.lift()
            if not state["busy"]:
                start()
            elif state["mode"] is False:
                state["reconnect"] = True
        if update:
            draw()
        if state["busy"] and not state["page"]:
            x = 52 + int(time.monotonic() * 190) % 355
            c.coords("pulse", x, 279, x + 82, 282)
        w.after(85, poll)

    def usb():
        try:
            attached = active.paired()
        except Exception:
            attached = False
        if attached != state["usb"]:
            if not attached:
                state["phone"] = []
            state["usb"] = attached
            draw()
        if not attached:
            state.update(phone=[], at=0)
        if attached and not state["reading"] and time.monotonic() >= state["at"]:
            state.update(reading=True, at=time.monotonic() + 60)

            def getinfo():
                try:
                    result = active.storage(app)
                except Exception:
                    result = []
                changes.put(("phone", result))

            threading.Thread(target=getinfo, daemon=True).start()
        w.after(3000, usb)

    w.protocol(
        "WM_DELETE_WINDOW",
        lambda: None if state["updating"] else halt() if state["busy"] else w.destroy(),
    )
    draw()
    usb()
    refresh()
    poll()
    if test:
        w.after(400, lambda: page(1))
        w.after(750, lambda: page(0))
        w.after(3600, w.destroy)
    else:
        w.after(50, check_release)
        if state["usb"]:
            start()
    w.mainloop()

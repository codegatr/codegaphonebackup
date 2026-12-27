import tkinter as tk
from tkinter import filedialog, messagebox
import time, threading, queue, os, sys, shutil
from pathlib import Path
import win32event, win32api, winerror
import apple_export, updates
from config import EXE, DATA
from interface import W, H, BG, render
from PIL import Image, ImageTk
from vault import history, apple_sources
from device import active

BRAND = "CODEGA iPhone Backup Solutions"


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
    scale = min(
        1.08, (w.winfo_screenwidth() - 32) / W, (w.winfo_screenheight() - 100) / H
    )
    w.minsize(min(795, int(scale * W)), min(585, int(scale * H)))
    c = tk.Canvas(
        w, width=int(W * scale), height=int(H * scale), bg=BG, highlightthickness=0
    )
    c.pack(fill="both", expand=True)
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
        zones.clear()
        pointer[:] = ["", ""]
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
        if state["busy"] or state["updating"] or state.get("installed"):
            return
        import subprocess

        subprocess.Popen([sys.executable, "--settings"])
        w.destroy()

    def halt():
        if not state["busy"]:
            return
        state.pop("reconnect", None)
        app.stop.set()
        state.update(
            title="Durduruluyor", detail="Devam eden USB işleminin bitmesi bekleniyor."
        )
        draw()

    zones = {}
    view = [1, 0, 0]
    pointer = ["", ""]
    pending = [None]

    def hit(event):
        scale, left, top = view
        x, y = (event.x - left) / scale, (event.y - top) / scale
        return next(
            (k for k, (a, b, u, v) in zones.items() if a <= x <= u and b <= y <= v), ""
        )

    def invoke(k):
        if not k or k not in zones:
            return
        if k.startswith("page"):
            return page(int(k[-1]))
        if k.startswith("group"):
            return openpath(
                ("Resimler", "Videolar", "Rehber", "Cihaz-Yedekleri")[int(k[-1])]
            )
        if k.startswith("tool"):
            return (
                lambda: apple_export.dialog(w, root, start, state["busy"]),
                contacts,
                apple,
                lambda: start(True),
                lambda: start(("duplicates", None)),
                lambda: start(None),
                lambda: openpath("Raporlar"),
            )[int(k[-1])]()
        if k.startswith("log"):
            if not state["data"] or state["offset"] + int(k[-1]) >= len(
                state["data"][2]
            ):
                return
            date, mode, title, counts = state["data"][2][state["offset"] + int(k[-1])]
            return messagebox.showinfo(
                mode,
                f"{date}\n{title}\n\n{sum(counts[:2])} yeni   ·   {counts[2]} aynı   ·   {counts[3]} uyarı",
                parent=w,
            )
        if k == "detail":
            return messagebox.showinfo(
                state["title"],
                state["detail"]
                + ("\n\n" + state["error"] if state.get("error") else ""),
                parent=w,
            )
        if k in ("retry", "refresh"):
            refresh()
            draw()
            return
        if k == "phone":
            state["at"] = 0
            if not state["usb"]:
                messagebox.showinfo(
                    "iPhone",
                    "Kayıtlı iPhone’u USB ile bağlayıp ekran kilidini açın. Aygıtı değiştirmek için Ayarlar’ı kullanın.",
                    parent=w,
                )
            return
        return {
            "settings": settings,
            "update": upgrade,
            "folder": lambda: openpath(""),
            "home": lambda: page(0),
            "next": lambda: page(2, state["offset"] + 7),
            "prev": lambda: page(2, max(0, state["offset"] - 7)),
            "start": start,
            "stop": halt,
            "close": w.destroy,
        }[k]()

    def motion(e):
        key = hit(e) if e.type != tk.EventType.Leave else ""
        if key != pointer[0] or pointer[1]:
            pointer[:] = [key, ""]
            c.configure(cursor="hand2" if key else "")
            draw()

    def cycle(e):
        keys = list(zones)
        if keys:
            delta = -1 if e.state & 1 else 1
            i = (
                keys.index(pointer[1])
                if pointer[1] in keys
                else (-1 if delta == 1 else 0)
            )
            pointer[:] = ["", keys[(i + delta) % len(keys)]]
            draw()
        return "break"

    c.bind("<Motion>", motion)
    c.bind("<Leave>", motion)
    c.bind("<Button-1>", lambda e: invoke(hit(e)))
    w.bind("<Tab>", cycle)
    w.bind("<Return>", lambda e: invoke(pointer[1]))
    w.bind("<space>", lambda e: invoke(pointer[1]))
    c.bind("<Configure>", lambda e: draw())

    def draw():
        if pending[0] is None:
            pending[0] = w.after(16, paint)

    def paint():
        pending[0] = None
        width, height = c.winfo_width(), c.winfo_height()
        if min(width, height) < 2:
            return
        scale = min(width / W, height / H)
        dims = (round(W * scale), round(H * scale))
        left, top = (width - dims[0]) // 2, (height - dims[1]) // 2
        view[:] = scale, left, top
        art, targets = render(state, root, *pointer)
        zones.clear()
        zones.update(targets)
        if pointer[1] not in zones:
            pointer[1] = ""
        photo = ImageTk.PhotoImage(art.resize(dims, Image.Resampling.LANCZOS))
        c.delete("all")
        c.create_image(left, top, anchor="nw", image=photo)
        c.photo = photo
        if state["busy"] and not state["page"]:
            c.create_rectangle(0, 0, 0, 0, fill="#63CFFF", outline="", tags="pulse")
            animate()

    def animate():
        scale, left, top = view
        x = 57 + 356 * abs((time.monotonic() * 0.55) % 2 - 1)
        c.coords(
            "pulse",
            left + x * scale,
            top + 283 * scale,
            left + (x + 82) * scale,
            top + 286 * scale,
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
                error=v if what == "error" else "",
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
            animate()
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

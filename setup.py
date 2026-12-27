if __name__ == "__main__":
    from multiprocessing import freeze_support

    freeze_support()
import sys, shutil, subprocess, threading, queue
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, filedialog
import win32com.client, win32event, win32api, winerror
from config import CFG, DATA, EXE, PAIR, configure, probe, read
from version import VERSION
from codega_usb import connected, watch

BASE = Path(__file__).resolve().parent
NAME = "CODEGA iPhone Backup Solutions"
NAVY = "#102342"
GRAY = "#52637E"
BLUE = "#165FEA"


def shortcuts(remove=False):
    shell = win32com.client.Dispatch("WScript.Shell")
    for location, name, args in [
        ("Desktop", NAME, "--app"),
        ("Programs", NAME, "--app"),
        ("Programs", "CODEGA Ayarlar", "--settings"),
        ("Startup", "CODEGA USB", "--watch"),
    ]:
        p = Path(shell.SpecialFolders(location)) / (name + ".lnk")
        if remove or (location == "Startup" and not read()["auto"]):
            if p.exists() and Path(shell.CreateShortcut(str(p)).TargetPath) == EXE:
                p.unlink()
            continue
        link = shell.CreateShortcut(str(p))
        link.TargetPath = str(EXE)
        link.WorkingDirectory = str(DATA)
        link.Arguments = args
        link.IconLocation = str(EXE) + ",0"
        link.Save()


def wizard():
    _lock = win32event.CreateMutex(None, False, r"Local\CodegaSetup")
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        return
    w = tk.Tk()
    w.title(NAME + "   |   Kurulum ve ayarlar")
    w.resizable(False, False)
    w.iconbitmap(str(BASE / "codega.ico"))
    w.configure(bg="white")
    from PIL import Image, ImageTk, ImageDraw

    with Image.open(BASE / "setup.png") as art:
        hero = ImageTk.PhotoImage(art.resize((342, 512), Image.Resampling.LANCZOS))
    logo = tk.PhotoImage(file=str(BASE / "logo.png"))
    c = tk.Canvas(w, width=342, height=512, highlightthickness=0, bg="#020925")
    c.pack(side="left")
    c.create_image(0, 0, image=hero, anchor="nw")
    c.create_image(28, 35, image=logo, anchor="nw")
    for x, y, s, sz, col in [
        (78, 54, "CODEGA", 24, "white"),
        (29, 99, "iPhone Backup Solutions", 18, "#B3D6FF"),
        (29, 472, "WINDOWS     /     " + VERSION, 12, "#77F4D8"),
    ]:
        c.create_text(
            x, y, text=s, font=("Segoe UI", -sz, "bold"), fill=col, anchor="w"
        )
    panel = tk.Frame(w, width=482, height=512, bg="white")
    panel.pack(side="left")
    cfg = read()
    folder = tk.StringVar(value=cfg.get("root", ""))
    auto = tk.BooleanVar(value=cfg.get("auto", True))
    identity = PAIR.read_text().strip() if PAIR.exists() else ""
    q = queue.Queue()
    state = {"step": 0, "busy": False, "root": None, "identity": identity}

    def label(x, y, s, n=15, col=NAVY, b=False, width=410):
        l = tk.Label(
            panel,
            text=s,
            anchor="w",
            justify="left",
            wraplength=width,
            bg="white",
            fg=col,
            font=("Segoe UI", -n, "bold" if b else "normal"),
        )
        l.place(x=x, y=y)
        return l

    def button(x, y, s, fn, main=False, width=130):
        def face(color):
            img = Image.new("RGB", (width * 2, 78), "white")
            ImageDraw.Draw(img).rounded_rectangle((0, 0, width * 2 - 1, 77), 22, color)
            return ImageTk.PhotoImage(img.resize((width, 39), Image.Resampling.LANCZOS))

        normal = face(BLUE if main else "#EAF1FF")
        hover = face("#124AC4" if main else "#D5E6FF")
        z = tk.Button(
            panel,
            text=s,
            image=normal,
            compound="center",
            command=fn,
            font=("Segoe UI", -14, "bold"),
            relief="flat",
            overrelief="flat",
            bg="white",
            activebackground="white",
            fg="white" if main else BLUE,
            activeforeground="white" if main else BLUE,
            cursor="hand2",
            bd=0,
            highlightthickness=0,
            padx=0,
            pady=0,
        )
        z.bind("<Enter>", lambda e: z.configure(image=hover))
        z.bind("<Leave>", lambda e: z.configure(image=normal))
        z.bind("<Return>", lambda e: z.invoke())
        z.place(x=x, y=y, width=width, height=39)
        return z

    def browse():
        v = filedialog.askdirectory(
            title="Yedeklerin kaydedileceği klasörü seçin", mustexist=True
        )
        if v:
            folder.set(v)

    def test():
        if state["busy"]:
            return
        state["busy"] = True
        text = folder.get()
        status.config(text="Yazma izni ve boş alan kontrol ediliyor…", fg=BLUE)

        def work():
            try:
                q.put((text, probe(text), None))
            except Exception as exc:
                q.put((text, None, str(exc)))

        threading.Thread(target=work, daemon=True).start()

    def poll():
        if not q.empty():
            text, ans, error = q.get()
            state["busy"] = False
            if text != folder.get():
                status.config(text="Hedef değişti. Tekrar kontrol edin.")
            elif error:
                status.config(text=error[:115], fg="#AE324B")
            else:
                state["root"], state["free"] = ans
                show(1)
        w.after(120, poll)

    def pair():
        try:
            phones = connected()
            if len(phones) != 1:
                raise ValueError(
                    "USB ile yalnızca bir iPhone bağlayın, kilidini açın ve Güven’i seçin."
                )
            state["identity"] = next(iter(phones))
            show(1)
        except Exception as e:
            messagebox.showwarning(NAME, str(e))

    def install():
        if not state["identity"]:
            return pair()
        try:
            if not getattr(sys, "frozen", False):
                raise ValueError("Kurulum paketini çalıştırın.")
            src = Path(sys.executable)
            DATA.mkdir(parents=True, exist_ok=True)
            if not EXE.exists():
                temp = DATA / "CODEGA.install"
                shutil.copyfile(src, temp)
                temp.replace(EXE)
            elif src != EXE and not __import__("filecmp").cmp(src, EXE, shallow=False):
                if not messagebox.askyesno(
                    NAME,
                    "Mevcut uygulama bu paketle değiştirilsin mi? Yedekler korunur.",
                ):
                    return
                import hashlib, updates

                temp = DATA / "CODEGA.install"
                shutil.copyfile(src, temp)
                with src.open("rb") as f:
                    sha = hashlib.file_digest(f, "sha256").hexdigest()
                updates.replace(EXE, temp, sha)
            configure(state["root"], state["identity"], auto.get())
            shortcuts()
            if auto.get():
                subprocess.Popen([str(EXE), "--watch", "--attached"], cwd=DATA)
            show(2)
        except Exception as e:
            messagebox.showerror(NAME, str(e))

    def launch():
        subprocess.Popen([str(EXE), "--app"], cwd=DATA)
        w.destroy()

    def remove():
        if Path(sys.executable) == EXE:
            return messagebox.showinfo(
                NAME, "Kaldırmak için indirilen kurulum dosyasını açın."
            )
        if not messagebox.askyesno(
            NAME,
            "CODEGA ve yerel ayarları kaldırılsın mı? Yedek dosyalarınız korunur. Önce ana pencereyi kapatın.",
        ):
            return
        try:
            (DATA / "stop.watch").touch()
            w.after(3900, finish_remove)
        except Exception as e:
            messagebox.showerror(NAME, str(e))

    def finish_remove():
        try:
            EXE.unlink(missing_ok=True)
            shortcuts(True)
            for path in [
                CFG,
                PAIR,
                DATA / "CODEGA-previous.bak",
                DATA / "icloud.json",
                DATA / "durum.txt",
                DATA / "usb.txt",
                DATA / "stop.watch",
            ]:
                path.unlink(missing_ok=True)
            messagebox.showinfo(NAME, "Uygulama kaldırıldı. Arşiv korundu.")
            w.destroy()
        except OSError as exc:
            (DATA / "stop.watch").unlink(missing_ok=True)
            messagebox.showerror(NAME, str(exc))

    def show(step):
        nonlocal status
        for v in panel.winfo_children():
            v.destroy()
        tk.Frame(panel, bg="#E1E9F4").place(x=34, y=419, width=412, height=1)
        label(358, 57, f"Adım {step + 1} / 3", 13, GRAY, True, 92)
        for i in range(3):
            tk.Frame(panel, bg=BLUE if i <= step else "#E2E9F5").place(
                x=34 + 140 * i, y=33, width=133, height=4
            )
        label(
            32,
            57,
            ["01    YEDEK KONUMU", "02    AYGIT VE BAŞLANGIÇ", "03    HAZIR"][step],
            13,
            BLUE,
            True,
        )
        if step == 0:
            label(32, 91, "Yedekler nereye kaydedilsin?", 26, NAVY, True)
            label(
                32,
                144,
                "NAS, harici disk veya bilgisayarınızda bir klasör seçin. Ağ klasörünün yolunu da yazabilirsiniz.",
                15,
                GRAY,
            )
            label(32, 220, "Hedef klasör", 14, NAVY, True)
            entry = tk.Entry(
                panel,
                textvariable=folder,
                font=("Segoe UI", -15),
                relief="flat",
                bd=6,
                bg="#F3F6FB",
                fg=NAVY,
                highlightthickness=1,
                highlightbackground="#CFDAED",
                highlightcolor=BLUE,
            )
            entry.place(x=34, y=250, width=306, height=39)
            entry.xview_moveto(1)
            button(348, 250, "Gözat…", browse, width=98)
            label(32, 301, r"Örnek    \\NAS\Arsiv\iPhone   veya   D:\iPhone", 13, GRAY)
            status = label(
                32,
                344,
                "Resimler ve Videolar doğrudan bu klasörün içine kaydedilir. Medya dosyaları ayrıca şifrelenmez.",
                14,
                GRAY,
            )
            button(261, 441, "Kontrol et ve ilerle  →", test, True, 185)
            if EXE.exists():
                button(34, 441, "Kaldır", remove, width=90)
        elif step == 1:
            label(32, 89, "iPhone’unuzu eşleştirin", 26, NAVY, True)
            label(
                32,
                137,
                f"Yazma testi başarılı   •   {state['free'] / 1024**3:.1f} GiB boş",
                15,
                "#007B68",
                True,
            )
            t = tk.Entry(
                panel,
                font=("Segoe UI", -14),
                fg=NAVY,
                relief="flat",
                readonlybackground="#EEF3FD",
            )
            t.insert(0, str(state["root"]))
            t.configure(state="readonly")
            t.place(x=34, y=173, width=412, height=32)
            label(
                32,
                218,
                "Kayıtlı aygıt seçildi."
                if state["identity"]
                else "iPhone’u USB ile bağlayın. Kilidini açıp Güven’i seçin.",
                14,
                GRAY,
            )
            button(
                34,
                269,
                "Aygıtı değiştir" if state["identity"] else "iPhone’u eşleştir",
                pair,
                width=161,
            )
            tk.Checkbutton(
                panel,
                variable=auto,
                text="USB ile bağlandığında otomatik başlat",
                font=("Segoe UI", -15),
                bg="white",
                fg=NAVY,
                activebackground="white",
            ).place(x=30, y=324)
            label(
                32,
                366,
                "Program bu Windows hesabına kurulur. Önceki hedefteki yedekler taşınmaz veya silinmez.",
                14,
                GRAY,
            )
            button(34, 441, "←  Geri", lambda: show(0), width=99)
            button(
                273,
                441,
                "Kaydet" if EXE.exists() else "Kurulumu başlat",
                install,
                True,
                173,
            )
        else:
            label(32, 108, "CODEGA hazır", 28, NAVY, True)
            label(
                32,
                178,
                "Fotoğraf ve videolar seçtiğiniz klasöre tek yönlü aktarılacak. Telefondan silinenler arşivde kalır.",
                16,
                GRAY,
            )
            label(
                32,
                267,
                "Hedefi daha sonra Ayarlar üzerinden değiştirebilirsiniz. Şifreli Apple yedeği ve rehber aktarımı ayrı işlemlerdir.",
                15,
                GRAY,
            )
            button(253, 441, "Uygulamayı aç  →", launch, True, 193)

    status = None
    show(0)
    poll()
    w.mainloop()


if __name__ == "__main__":
    if "--watch" in sys.argv and CFG.is_file():
        watch()
    elif "--app" in sys.argv and CFG.is_file():
        import iphone, dashboard

        if Path(sys.executable) == EXE:
            from updates import cleanup_retired

            cleanup_retired(EXE)
        dashboard.gui(iphone)
    else:
        wizard()

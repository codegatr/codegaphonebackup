"""CODEGA's update panel. Animation time never determines download progress."""

import math
import os
import random
import time
import tkinter as tk
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageTk
from version import VERSION

W, H, S = 472, 446, 2


def pts(*values):
    return tuple(round(i * S) for i in values)


@lru_cache(maxsize=18)
def font(size, bold):
    folder = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    for name in (
        ("segoeuib.ttf", "arialbd.ttf") if bold else ("segoeui.ttf", "arial.ttf")
    ):
        try:
            return ImageFont.truetype(str(folder / name), size * S)
        except OSError:
            pass
    return ImageFont.load_default(size=size * S)


def label(d, x, y, s, n, col, b=False, anchor="mm"):
    d.text(pts(x, y), s, font=font(n, b), fill=col, anchor=anchor)


@lru_cache(maxsize=1)
def backdrop():
    img = Image.new("RGB", (W, 188))
    px = img.load()
    for y in range(188):
        for x in range(W):
            r = math.exp(-(((x - 236) / 139) ** 2) - ((y - 100) / 105) ** 2)
            b = math.exp(-(((x - 388) / 130) ** 2) - ((y - 194) / 60) ** 2)
            px[x, y] = (
                int(6 + 12 * r + 17 * b),
                int(14 + 45 * r + 26 * b),
                int(36 + 112 * r + 69 * b),
            )
    img = img.resize(pts(W, 188), Image.Resampling.BICUBIC)
    d = ImageDraw.Draw(img, "RGBA")
    rng = random.Random(39)
    for _ in range(95):
        x, y = rng.randrange(W), rng.randrange(188)
        d.ellipse(pts(x, y, x + 1, y + 1), fill=(163, 212, 255, rng.randrange(40, 160)))
    for i in range(7):
        d.line(
            [
                pts(x, 128 + i * 6 + 22 * math.sin(x / 65 + i * 0.22))
                for x in range(-3, W + 5, 3)
            ],
            fill=(84, 144, 255, 33),
            width=2,
        )
    return img


def arc(d, x, y, r, start, length, col, width):
    d.arc(
        pts(x - r, y - r, x + r, y + r),
        start,
        start + length,
        fill=col,
        width=max(1, int(S * width)),
    )


def banner(t, stage, fraction):
    im = backdrop().copy()
    d = ImageDraw.Draw(im, "RGBA")
    x, y = W / 2, 94
    good = stage == "done"
    color = "#7FF5D8" if good else "#73D8FF" if stage != "error" else "#FFA588"
    for j in range(3):
        a = 2 * math.pi * (t / (4 + j) + j / 3)
        r = 83 + j * 24

        def orbit(v):
            u = r * math.cos(v)
            return pts(x + u, y + (42 + j * 5) * math.sin(v) + (j - 1) * 0.35 * u)

        d.line(
            [orbit(i * math.pi / 64) for i in range(129)],
            fill=(138, 201, 255, 65),
            width=2,
        )
        for k in range(14):
            px, py = orbit(a - k * 0.027)
            d.ellipse(
                (px - 3, py - 3, px + 3, py + 3), fill=(135, 231, 255, 220 - 15 * k)
            )
        px, py = orbit(a)
        d.ellipse((px - 5, py - 5, px + 5, py + 5), fill="white")
    d.ellipse(
        pts(x - 59, y - 59, x + 59, y + 59), fill="#102D65", outline="#598DE2", width=2
    )
    arc(d, x, y, 57, -90, 360, "#254889", 4)
    if stage in ("ready", "checking", "waiting"):
        arc(d, x, y, 57, t * 100, 98, color, 4)
        arc(d, x, y, 57, t * 100 + 180, 44, "#6194FF", 4)
    else:
        arc(d, x, y, 57, -90, 360 * fraction, color, 4)
    d.ellipse(
        pts(x - 46, y - 46, x + 46, y + 46),
        fill="#155CE2" if not good else "#097761",
        outline="#8CBFFF",
        width=2,
    )

    def stroke(coords):
        d.line(pts(*coords), fill="white", width=5 * S, joint="curve")
        for a, b in (coords[:2], coords[-2:]):
            d.ellipse(pts(a - 2.3, b - 2.3, a + 2.3, b + 2.3), fill="white")

    if good:
        stroke([x - 19, y, x - 5, y + 14, x + 21, y - 14])
    elif stage == "error":
        label(d, x, y - 1, "!", 41, "white", True)
    elif stage == "downloading":
        label(d, x, y - 1, f"{int(fraction * 100)}%", 22, "white", True)
    else:
        dy = 4 * math.sin(t * 4)
        stroke([x, y - 22 + dy, x, y + 7 + dy])
        stroke([x - 12, y - 4 + dy, x, y + 8 + dy, x + 12, y - 4 + dy])
        stroke([x - 18, y + 12, x - 18, y + 20, x + 18, y + 20, x + 18, y + 12])
    return im


def frame(t, stage, tag, total, received=0, busy=False, current=VERSION, hover=""):
    ratio = min(1, received / max(total, 1)) if stage != "done" else 1
    im = Image.new("RGB", pts(W, H), "white")
    im.paste(banner(t, stage, ratio), (0, 0))
    d = ImageDraw.Draw(im)
    titles = {
        "ready": "Yeni sürüm hazır",
        "waiting": "Yedekleme bekleniyor",
        "downloading": "Güncelleme indiriliyor",
        "checking": "Paket doğrulanıyor",
        "done": "Güncelleme tamamlandı",
        "error": "Güncelleme kurulamadı",
    }
    label(d, 236, 217, "C O D E G A     /     G Ü N C E L L E M E", 11, "#2862C4", True)
    label(d, 236, 252, titles[stage], 25, "#10233F", True)
    detail = f"v{current}   →   {tag}     ·     " + f"{total / 1e6:.1f} MB".replace(
        ".", ","
    )
    if stage == "downloading":
        detail = f"{received / 1e6:.1f} MB  /  {total / 1e6:.1f} MB".replace(".", ",")
    if stage == "done":
        detail = f"{tag} kuruldu. Yeni sürüm sonraki açılışta çalışır."
    label(d, 236, 290, detail, 15, "#465D7D")
    if stage == "downloading":
        d.rounded_rectangle(pts(42, 325, 430, 332), 7, fill="#E2EBF9")
        if ratio > 0:
            d.rounded_rectangle(pts(42, 325, 42 + 388 * ratio, 332), 7, fill="#1473E9")
    else:
        note = {
            "ready": (
                "İşlem bitince kurulabilir. Yedekleme kesilmez."
                if busy
                else "Ayarlarınız ve mevcut yedekleriniz korunur."
            ),
            "waiting": "İşlem bittiğinde indirme otomatik başlayacak.",
            "checking": "Boyut ve SHA-256 kontrol ediliyor.",
            "done": "Ayarlarınız ve yedekleriniz korundu.",
            "error": "Bağlantınızı kontrol edip tekrar deneyin.",
        }[stage]
        label(d, 236, 329, note, 14, "#536780")

    def button(x1, x2, s, primary):
        over = hover == ("right" if primary else "left")
        d.rounded_rectangle(
            pts(x1, 374, x2, 419),
            14 * S,
            fill=("#004FC9" if over else "#165FEA")
            if primary
            else ("#DCE6F8" if over else "#ECF1FA"),
        )
        label(d, (x1 + x2) / 2, 396, s, 15, "white" if primary else "#234675", True)

    if stage in ("ready", "error"):
        button(34, 190, "Daha sonra", False)
        button(
            204,
            438,
            "İşlem bitince güncelle"
            if busy
            else ("Tekrar dene" if stage == "error" else "Şimdi güncelle"),
            True,
        )
    elif stage == "done":
        button(108, 364, "Tamam", True)
    elif stage == "waiting":
        button(108, 364, "Beklemeyi iptal et", False)
    else:
        label(d, 236, 394, "Pencereyi kapatırsanız işlem devam eder.", 13, "#586984")
    return im.resize((W, H), Image.Resampling.LANCZOS)


class UpdatePanel:
    def __init__(self, parent, release, busy, begin):
        self.release = release
        self.busy = busy
        self.begin = begin
        self.stage = "ready"
        self.received = 0
        self.hover = ""
        self.created = time.monotonic()
        self.w = tk.Toplevel(parent)
        self.w.title("CODEGA  •  Güncelleme")
        self.w.transient(parent)
        self.w.resizable(False, False)
        self.w.geometry(
            f"{W}x{H}+{max(0, parent.winfo_rootx() + (parent.winfo_width() - W) // 2)}+{max(0, parent.winfo_rooty() + (parent.winfo_height() - H) // 2)}"
        )
        self.c = tk.Canvas(self.w, width=W, height=H, highlightthickness=0)
        self.c.pack()
        self.item = self.c.create_image(0, 0, anchor="nw")
        self.c.bind("<Motion>", self.motion)
        self.c.bind("<Button-1>", self.click)
        self.w.bind("<Escape>", lambda e: self.close())
        self.w.bind("<Tab>", self.switch_focus)
        self.w.bind("<Return>", self.choose)
        self.w.bind("<space>", self.choose)
        self.w.protocol("WM_DELETE_WINDOW", self.close)
        self.w.lift()
        self.tick()

    def alive(self):
        return bool(self.w.winfo_exists())

    def close(self):
        if self.stage == "waiting":
            self.stage = "ready"
        self.w.destroy()

    def hit(self, e):
        if not 374 <= e.y <= 419:
            return ""
        if self.stage in ("ready", "error"):
            if 34 <= e.x <= 190:
                return "left"
            if 204 <= e.x <= 438:
                return "right"
        if 108 <= e.x <= 364:
            if self.stage == "done":
                return "right"
            if self.stage == "waiting":
                return "left"
        return ""

    def motion(self, e):
        self.hover = self.hit(e)
        self.c.configure(cursor="hand2" if self.hover else "")

    def switch_focus(self, e):
        self.hover = "left" if self.hover == "right" else "right"
        return "break"

    def choose(self, e):
        if self.stage in ("done", "waiting") or self.hover == "left":
            self.close()
        elif self.stage in ("ready", "error") and self.hover == "right":
            self.stage = "waiting"
            self.advance()

    def click(self, e):
        hit = self.hit(e)
        if not hit:
            return
        if hit == "left" or self.stage == "done":
            self.close()
        else:
            self.stage = "waiting"
            self.advance()

    def advance(self):
        if self.stage == "waiting" and not self.busy():
            self.stage = "downloading"
            self.received = 0
            self.begin()

    def tick(self):
        self.advance()
        if self.alive() and self.w.state() != "iconic":
            pic = frame(
                time.monotonic() - self.created,
                self.stage,
                self.release[0],
                self.release[3],
                self.received,
                self.busy(),
                hover=self.hover,
            )
            self.img = ImageTk.PhotoImage(pic, master=self.w)
            self.c.itemconfigure(self.item, image=self.img)
        if self.alive():
            self.w.after(
                75 if self.stage in ("ready", "done", "waiting") else 50, self.tick
            )

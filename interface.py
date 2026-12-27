"""Resolution-independent dashboard artwork and matching interaction bounds."""

from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from update_panel import font, pts, S
from version import VERSION
import os, math

W, H = 1012, 744
BG = "#F3F6FB"
INK = "#10213C"
GRAY = "#526680"
BLUE = "#165FEA"
LINE = "#DFE7F1"
GREEN = "#00785F"
RED = "#BC354B"
COLORS = [
    (BLUE, "#E9F1FF"),
    ("#7146D9", "#F2EDFF"),
    (GREEN, "#DFF8EF"),
    ("#B45B0B", "#FFF1DC"),
]


@lru_cache(maxsize=2)
def asset(name):
    with Image.open(Path(__file__).with_name(name + ".png")) as im:
        return im.convert("RGBA").resize(pts(*im.size), Image.Resampling.LANCZOS)


@lru_cache(maxsize=10)
def symbols(n):
    try:
        return ImageFont.truetype(
            str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "segmdl2.ttf"),
            n * S,
        )
    except OSError:
        return font(n, False)


def size(n):
    for u in ["B", "KB", "MB", "GB", "TB"]:
        if n < 1000 or u == "TB":
            return (f"{n:.1f}".removesuffix(".0") + " " + u).replace(".", ",")
        n /= 1000


def fit(s, f, width):
    s = " ".join(str(s).split())
    if width is None or f.getlength(s) <= width * S:
        return s
    a, b = 0, len(s)
    while a < b:
        m = (a + b + 1) // 2
        if f.getlength(s[:m] + "…") <= width * S:
            a = m
        else:
            b = m - 1
    return s[:a] + "…"


def render(s, root, hover="", focus=""):
    im = Image.new("RGB", pts(W, H), BG)
    d = ImageDraw.Draw(im)
    zones = {}

    def box(x, y, w, h, r=15, color="white", edge=None):
        d.rounded_rectangle(pts(x, y, x + w, y + h), r * S, color, edge, S)

    def text(x, y, t, n=14, col=INK, b=False, align="l", limit=None):
        f = font(n, b)
        d.text(pts(x, y), fit(t, f, limit), fill=col, font=f, anchor=align + "m")

    def icon(x, y, code, col=GRAY, n=18):
        f = symbols(n)
        a, b, c, e = f.getbbox(chr(code))
        d.text((x * S - (a + c) / 2, y * S - (b + e) / 2), chr(code), fill=col, font=f)

    def tile(x, y, code, i):
        color, bg = COLORS[i]
        box(x, y, 36, 36, 11, bg)
        icon(x + 18, y + 18, code, color, 19)

    def hit(k, x, y, w, h, ok=True):
        if ok:
            zones[k] = (x, y, x + w, y + h)
        return ok and k in (hover, focus)

    def card(x, y, w, h, hot=False):
        box(x, y + 2, w, h, 17, "#E8EEF7")
        box(x, y, w, h, 17, "#FAFCFF" if hot else "white", "#79A8FF" if hot else LINE)

    def rule(x, y, to):
        d.line(pts(x, y, to, y), LINE, S)

    def badge(x, y, t, ok):
        fg, bg = (
            (GREEN, "#E1F8F0")
            if ok
            else (RED, "#FFEBEF")
            if ok is False
            else (GRAY, "#EEF2F8")
        )
        l = font(12, True).getlength(t) / S + 34
        box(x - l, y - 12, l, 24, 12, bg)
        box(x - l + 11, y - 3, 6, 6, 3, fg)
        text(x - 11, y, t, 12, fg, True, "r")

    p = s["page"]
    data = s["data"]
    rows = data[2] if data else []
    busy = s["busy"]
    ready = not (s["updating"] or s.get("installed"))
    box(0, 0, W, 75, 0)
    rule(0, 75, W)
    logo = asset("logo")
    im.paste(logo, pts(28, 17), logo)
    text(80, 26, "CODEGA", 21, INK, True)
    text(81, 49, "iPhone Backup Solutions", 13, GRAY)
    box(306, 14, 400, 46, 15, "#F0F4FA")
    for i, (label, code) in enumerate(
        [("Yedekleme", 0xE80F), ("Araçlar", 0xE90F), ("Geçmiş", 0xE81C)]
    ):
        x = 310 + 132 * i
        hot = hit("page" + str(i), x, 18, 128, 38)
        if p == i or hot:
            box(
                x,
                18,
                128,
                38,
                12,
                "white" if p == i else "#E3EDFF",
                LINE if p == i else None,
            )
        col = BLUE if hot or i == p else GRAY
        icon(x + 22, 37, code, col, 16)
        text(x + 40, 37, label, 14, col, True)
    hot = hit("settings", 880, 17, 104, 40, ready and not busy)
    box(880, 17, 104, 40, 12, "#EAF1FF" if hot else "white", LINE)
    icon(901, 37, 0xE713, BLUE if hot else GRAY)
    text(920, 37, "Ayarlar", 14, INK if ready and not busy else GRAY, True)
    if hit("update", 28, 697, 490, 40, ready and not s["checking"]):
        box(24, 698, 490, 38, 11, "#E5EDFC")
    icon(40, 717, 0xE895, BLUE, 15)
    text(
        58,
        717,
        "v" + VERSION + "    ·    " + s["status"],
        13,
        BLUE if s["release"] else GRAY,
        bool(s["release"]),
        limit=445,
    )
    hot = hit("folder", 803, 697, 181, 40)
    icon(827, 717, 0xE8DA, BLUE, 17)
    text(846, 717, "Arşiv klasörünü aç", 14, INK if hot else BLUE, True)

    def control(x, y):
        key, label = (
            ("stop", "Durdur")
            if busy
            else ("close", "Kapat")
            if s.get("installed")
            else ("home", "Ana ekrana dön")
            if p
            else ("retry", "Tekrar dene")
            if s["nas"] == "Erişim yok"
            else ("start", "Şimdi yedekle")
        )
        hot = hit(key, x, y, 176, 44, not s["updating"])
        box(
            x,
            y,
            176,
            44,
            14,
            ("#B92342" if hot else "#DF3551")
            if busy
            else ("#124AC4" if hot else BLUE)
            if not s["updating"]
            else GRAY,
        )
        icon(
            x + 26,
            y + 22,
            0xE71A
            if busy
            else 0xE711
            if key == "close"
            else 0xE72B
            if p
            else 0xE895
            if key == "retry"
            else 0xE898,
            "white",
            16,
        )
        text(
            x + 100,
            y + 22,
            label if not s["updating"] else "Güncelleniyor",
            15,
            "white",
            True,
            "m",
        )

    if p:
        text(29, 114, "Arşiv araçları" if p == 1 else "İşlem geçmişi", 26, INK, True)
        card(28, 150, 956, 424)
        if p == 1:
            tools = [
                (
                    "iCloud’dan aktar",
                    "Apple’dan indirdiğiniz ZIP paketlerini arşive ekleyin.",
                    0xE753,
                    0,
                ),
                (
                    "Rehber ekle",
                    "Kişilerinizi bir vCard (.vcf) dosyasından aktarın.",
                    0xE716,
                    2,
                ),
                (
                    "Cihaz yedeği",
                    "Apple Aygıtları ile aldığınız şifreli yedeği saklayın.",
                    0xE8D7,
                    3,
                ),
                (
                    "Medyayı doğrula",
                    "Dosyaları kayıtlı SHA-256 değerleriyle karşılaştırın.",
                    0xEA18,
                    2,
                ),
                (
                    "Kopyaları bul",
                    "İçeriği aynı olan dosyaları silmeden raporlayın.",
                    0xE8C8,
                    1,
                ),
                (
                    "Derin tara",
                    "iPhone’daki tüm fotoğraf ve videoları yeniden tarayın.",
                    0xE721,
                    0,
                ),
                (
                    "Raporları aç",
                    "Kontrol ve aktarım kayıtlarını görüntüleyin.",
                    0xE8A5,
                    1,
                ),
            ]
            for i, (name, desc, code, color) in enumerate(tools):
                y = 182 + i * 60
                ok = ready and (not busy or i in (0, 6))
                if i:
                    rule(49, y - 30, 962)
                if hit("tool" + str(i), 33, y - 28, 946, 56, ok):
                    box(34, y - 28, 944, 56, 13, "#EFF5FF")
                tile(48, y - 18, code, color)
                text(101, y, name, 16, INK if ok else GRAY, True)
                text(299, y, desc, 15, GRAY)
                icon(948, y, 0xE76C if ok else 0xE823, BLUE if ok else GRAY, 15)
        else:
            off = s["offset"]
            if rows:
                text(
                    873,
                    114,
                    f"{off + 1} – {min(off + 7, len(rows))}   /   {len(rows)}",
                    14,
                    GRAY,
                    True,
                    "r",
                )
            for i, ok in enumerate([off > 0, off + 7 < len(rows)]):
                x = 895 + 49 * i
                hot = hit(("prev", "next")[i], x, 94, 40, 40, ok)
                box(x, 94, 40, 40, 12, "#DFEAFF" if hot else "white", LINE)
                icon(x + 20, 114, 0xE76B + i, BLUE if ok else "#ADBACD", 15)
            for x, label in [
                (50, "Tarih"),
                (240, "İşlem"),
                (445, "Sonuç"),
                (787, "Yeni"),
                (858, "Aynı"),
                (944, "Uyarı"),
            ]:
                text(x, 180, label, 13, GRAY, True, "r" if x > 740 else "l")
            if not rows:
                icon(506, 322, 0xE81C, BLUE, 38)
                text(
                    506,
                    376,
                    "Henüz işlem yok" if data else s["nas"],
                    19,
                    INK,
                    True,
                    "m",
                )
                text(
                    506,
                    412,
                    "Tamamlanan işlemler burada listelenir."
                    if data
                    else "Geçmiş için yedek hedefine erişim gerekiyor.",
                    15,
                    GRAY,
                    False,
                    "m",
                )
            for i, (date, mode, result, counts) in enumerate(rows[off : off + 7]):
                y = 227 + 52 * i
                rule(48, y - 26, 962)
                if hit("log" + str(i), 36, y - 24, 940, 48):
                    box(36, y - 24, 940, 48, 11, "#F0F5FF")
                text(50, y, date, 14, GRAY, limit=180)
                text(240, y, mode, 14, INK, True, limit=190)
                text(445, y, result, 14, RED if counts[3] else INK, limit=264)
                for x, v in zip([787, 858, 944], [sum(counts[:2]), *counts[2:]]):
                    text(x, y, v, 14, RED if x == 944 and v else INK, True, "r")
        card(28, 592, 956, 94, hit("detail", 28, 592, 730, 94))
        text(51, 621, s["title"], 18, INK, True, limit=690)
        text(51, 653, s["detail"], 14, GRAY, limit=690)
        control(785, 617)
    else:
        hero = asset("hero")
        im.paste(hero, pts(28, 94), hero)
        box(57, 120, 8, 8, 4, "#51F3C6" if s["usb"] else "#ABC1E1")
        text(
            75,
            123,
            "iPhone bağlı   ·   USB" if s["usb"] else "USB bağlantısı bekleniyor",
            13,
            "#B8D8FF",
            True,
        )
        title = s["title"]
        detail = s["detail"]
        if not busy and not s.get("installed") and s["nas"] == "Erişim yok":
            title = "Yedek hedefine ulaşılamadı"
            detail = "Ağ bağlantısını veya hedef klasörü kontrol edin."
        hit("detail", 48, 138, 473, 80)
        text(55, 161, title, 32 if len(title) < 26 else 24, "white", True, limit=460)
        text(57, 199, detail, 15, "#CCDDF4", limit=469)
        control(57, 228)
        counts = s["counts"]
        if counts:
            a, b, k, e = counts
            text(
                249,
                240,
                f"{a + b} yeni   ·   {k} aynı / doğrulandı",
                13,
                "#E5EFFF",
                limit=265,
            )
            text(249, 260, f"{e} uyarı", 13, "#FFAC9E" if e else "#72ECCC", True)
        else:
            icon(258, 250, 0xEA18, "#60E4C5", 16)
            text(275, 250, "Telefondan dosya silinmez", 13, "#E5EFFF")
        if busy:
            box(57, 283, 438, 3, 1, "#334467")
        text(29, 332, "Arşivim", 21, INK, True)
        text(
            982,
            333,
            ("Toplam   " + size(sum(r[1] for r in data[0]))) if data else s["nas"],
            14,
            GRAY,
            True,
            "r",
        )
        for i, (label, code) in enumerate(
            [
                ("Resimler", 0xEB9F),
                ("Videolar", 0xE714),
                ("Rehber", 0xE716),
                ("Cihaz yedekleri", 0xE8D7),
            ]
        ):
            x = 28 + i * 243
            hot = hit("group" + str(i), x, 357, 227, 116)
            card(x, 357, 227, 116, hot)
            tile(x + 15, 372, code, i)
            text(x + 62, 390, label, 15, INK, True)
            icon(x + 204, 388, 0xE8A7, BLUE if hot else GRAY, 13)
            n, b, aae = data[0][i] if data else (0, 0, 0)
            text(
                x + 16,
                433,
                f"{n:,}".replace(",", ".") if data else "—",
                27 if n < 1000000 else 21,
                INK,
                True,
                limit=123,
            )
            text(x + 210, 436, size(b) if data else "", 14, GRAY, False, "r")
            if aae:
                text(x + 17, 458, f"+ {aae} düzenleme dosyası", 12, GRAY)

        def meter(x, title, tag, total, free, i, caption, footer, connected):
            hot = hit("refresh" if i else "phone", x, 491, 470, 195)
            card(x, 491, 470, 195, hot)
            color = COLORS[i][0]
            icon(x + 30, 521, 0xEDA2 if i else 0xE8EA, color, 20)
            text(x + 50, 521, title, 17, INK, True, limit=249)
            badge(x + 449, 521, tag, connected)
            cx, cy = x + 65, 588
            bounds = pts(cx - 36, cy - 36, cx + 36, cy + 36)
            d.ellipse(bounds, outline="#E8EFF8", width=8 * S)
            if total and free is not None:
                pct = max(0, min(1, (total - free) / total))
                if pct >= 0.95:
                    color = RED
                if pct:
                    d.arc(bounds, -90, -90 + pct * 360, color, 8 * S)
                    for t in (0, pct * math.tau):
                        box(
                            cx + 32 * math.sin(t) - 4,
                            cy - 32 * math.cos(t) - 4,
                            8,
                            8,
                            4,
                            color,
                        )
                text(cx, cy, f"%{round(pct * 100)}", 15, color, True, "m")
                text(x + 122, 574, size(free) + " boş", 20, INK, True)
                text(
                    x + 122,
                    605,
                    size(total - free) + " kullanılıyor   /   " + size(total),
                    14,
                    GRAY,
                )
            else:
                icon(cx, cy, 0xE895 if i else 0xE88E, color, 25)
                text(
                    x + 122,
                    575,
                    "Hedefi yenile"
                    if i
                    else "iPhone’u bağlayın"
                    if not connected
                    else "Kapasite bekleniyor",
                    17,
                    INK,
                    True,
                )
                text(
                    x + 122,
                    604,
                    "Bağlantıyı kontrol etmek için tıklayın."
                    if i
                    else "USB kablosunu ve ekran kilidini kontrol edin.",
                    14,
                    GRAY,
                )
            rule(x + 21, 640, x + 449)
            text(x + 21, 662, "Yenile" if hot and i else caption, 13, GRAY, limit=222)
            text(x + 449, 662, footer, 13, INK, True, "r", 198)

        name, _, total, free = (
            s["phone"][0] if s["phone"] else ("iPhone", "", None, None)
        )
        last = next(
            (r[0] for r in rows if r[2] == "Tarama tamamlandı"),
            "Henüz kayıt yok" if data else "—",
        )
        meter(
            28,
            name,
            "Bağlı" if s["usb"] else "Bağlı değil",
            total,
            free,
            0,
            "Son başarılı tarama",
            last,
            True if s["usb"] else None,
        )
        disk = data[1] if data else None
        meter(
            514,
            "Yedek hedefi",
            "Yenileniyor" if s["loading"] else s["nas"],
            disk.total if disk else None,
            disk.free if disk else None,
            1,
            "Klasör",
            root.name or str(root),
            None if s["loading"] else bool(data),
        )
    if focus in zones:
        x, y, a, b = zones[focus]
        box(x - 2, y - 2, a - x + 4, b - y + 4, 13, None, "#5CA3FF")
    return im, zones

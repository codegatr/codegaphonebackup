from pathlib import Path
import time, os, plistlib, zipfile, json, shutil, tempfile, hashlib
from collections import defaultdict

NAMES = {
    "export": "Apple ZIP",
    False: "USB eşitleme",
    True: "Medya kontrolü",
    None: "Derin tarama",
    "contacts": "Rehber",
    "duplicates": "Kopya kontrolü",
    "apple": "Cihaz arşivi",
}


def log(root, mode, last):
    if not last:
        return
    title, _, counts = last
    mode = mode[0] if isinstance(mode, tuple) else mode
    row = [time.strftime("%d.%m.%Y  %H:%M"), NAMES[mode], title, counts]
    with (root / ".kayit" / "gecmis.jsonl").open("a", encoding="utf8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def history(root):
    p = root / ".kayit" / "gecmis.jsonl"
    rows = []
    if p.exists():
        for line in p.read_text(encoding="utf8", errors="replace").splitlines()[-100:]:
            try:
                d, m, t, c = json.loads(line)
                rows.append((d, m, t, c))
            except (TypeError, ValueError):
                pass
    return rows[::-1]


def apple_sources():
    for base in (
        Path.home() / "Apple/MobileSync/Backup",
        Path(os.environ["APPDATA"]) / "Apple Computer/MobileSync/Backup",
    ):
        if base.is_dir():
            for folder in base.iterdir():
                if (
                    folder.is_dir()
                    and not folder.is_junction()
                    and not folder.is_symlink()
                ):
                    yield folder


def valid(folder):
    def plist(name):
        return plistlib.loads((folder / name).read_bytes())

    if not all(
        (folder / n).is_file()
        for n in ("Manifest.db", "Manifest.plist", "Status.plist", "Info.plist")
    ):
        return False
    return (
        plist("Manifest.plist").get("IsEncrypted") is True
        and plist("Status.plist").get("SnapshotState") == "finished"
    )


def snapshot(folder, check):
    result = {}
    for p in folder.rglob("*"):
        check()
        if p.is_symlink() or p.is_junction():
            raise ValueError("Yedekte bağlantı bulundu.")
        if p.is_file():
            st = p.stat()
            result[p.relative_to(folder).as_posix()] = (st.st_size, st.st_mtime_ns)
    return result


def archive(folder, dest, report, check, digest):
    if not valid(folder):
        raise ValueError("Tamamlanmış ve şifreli bir Apple yedeği seçin.")
    report("Cihaz yedeği taranıyor", "Apple Aygıtları yedekleme işlemi kapalı olmalı.")
    files = snapshot(folder, check)
    sig = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()[:16]
    dest.mkdir(exist_ok=True)
    out = dest / (
        time.strftime(
            "%Y%m%d-%H%M%S", time.localtime((folder / "Status.plist").stat().st_mtime)
        )
        + "-"
        + sig
        + ".zip"
    )
    if out.exists():
        raise ValueError("Bu sürüm arşivde mevcut. Mevcut ZIP korunuyor.")
    if (
        shutil.disk_usage(dest).free
        < sum(n for n, _ in files.values()) + len(files) * 512 + 10485760
    ):
        raise OSError("NAS alanı yetersiz.")
    with tempfile.NamedTemporaryFile(dir=dest, suffix=".part", delete=False) as f:
        tmp = Path(f.name)
    try:
        hashes = {}
        with zipfile.ZipFile(tmp, "w", allowZip64=True) as z:
            for i, name in enumerate(files):
                check()
                if i % 50 == 0:
                    report("Cihaz yedeği kopyalanıyor", f"{i + 1} / {len(files)} dosya")
                with z.open(folder.name + "/" + name, "w", force_zip64=True) as target:
                    hashes[name] = digest(folder / name, target)
        if snapshot(folder, check) != files or not valid(folder):
            raise RuntimeError("Yedek işlem sırasında değişti. Tekrar deneyin.")
        with zipfile.ZipFile(tmp) as z:
            for i, (name, h) in enumerate(hashes.items()):
                check()
                if i % 50 == 0:
                    report("Cihaz arşivi doğrulanıyor", f"{i + 1} / {len(files)} dosya")
                result = hashlib.sha256()
                with z.open(folder.name + "/" + name) as inp:
                    while block := inp.read(4194304):
                        check()
                        result.update(block)
                if result.hexdigest() != h:
                    raise ValueError("Arşiv doğrulanamadı.")
        tmp.rename(out)
    finally:
        tmp.unlink(missing_ok=True)
    report("Cihaz yedeği arşivlendi", out.name)


def extra(mode, root, report, c, check, digest, store):
    task, value = mode
    if task == "apple":
        archive(value, root / "Cihaz-Yedekleri", report, check, digest)
    elif task == "contacts":
        if value.suffix.lower() != ".vcf" or value.stat().st_size > 104857600:
            raise ValueError("En fazla 100 MB boyutunda bir VCF seçin.")
        raw = value.read_bytes().upper()
        n = raw.count(b"BEGIN:VCARD")
        if not n or raw.count(b"END:VCARD") != n:
            raise ValueError("Geçerli bir vCard bulunamadı.")
        (root / "Rehber").mkdir(exist_ok=True)
        out, h, new = store(root, value, "Rehber", value.name, len(raw))
        report(
            "Rehber arşivlendi" if new else "Rehber zaten arşivde",
            f"{n} kişi kartı   •   {out.name}",
        )
    else:
        groups = defaultdict(list)
        for g in ("Resimler", "Videolar"):
            for p in (root / g).iterdir():
                check()
                if p.is_file() and p.suffix.lower() != ".part" and not p.is_symlink():
                    groups[p.stat().st_size].append(p)
        matches = []
        for n, paths in groups.items():
            if len(paths) < 2:
                continue
            hashed = defaultdict(list)
            for p in paths:
                report("Aynı içerikler aranıyor", p.name)
                hashed[digest(p)].append(str(p.relative_to(root)))
            for names in hashed.values():
                if len(names) > 1:
                    matches.append((n, names))
        dest = root / "Raporlar"
        dest.mkdir(exist_ok=True)
        total = sum(len(m) - 1 for _, m in matches)
        lines = [
            time.strftime("%d.%m.%Y %H:%M"),
            f"{total} fazladan kopya bulundu. Hiçbir dosya silinmedi.",
        ]
        for n, names in matches:
            lines += ["", f"{n} bayt", *names]
        (dest / "Kopyalar.txt").write_text("\n".join(lines), encoding="utf-8-sig")
        report(
            "Kopya kontrolü tamamlandı",
            f"{total} fazladan kopya   •   Raporlar / Kopyalar.txt",
        )

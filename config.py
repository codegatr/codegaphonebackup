from pathlib import Path
import os, json, tempfile, shutil, uuid

DATA = Path(os.environ["LOCALAPPDATA"]) / "CODEGA" / "iPhoneBackup"
PAIR = DATA / "telefon.sha256"
CFG = DATA / "settings.json"
EXE = DATA / "CODEGA.exe"


def read():
    return json.loads(CFG.read_text(encoding="utf8")) if CFG.is_file() else {}


def ensure_target(root):
    marker = root / ".kayit" / "codega.id"
    if not marker.is_file() or marker.read_text().strip() != read().get("marker"):
        raise OSError(
            "Kayıtlı hedef bulunamadı. Diski bağlayın veya Ayarlar’dan hedef seçin."
        )


def probe(text):
    root = Path(text.strip().strip('"'))
    if not root.is_absolute() or not root.is_dir():
        raise ValueError("Var olan bir klasör seçin.")
    root = root.resolve()
    if root == DATA or DATA in root.parents:
        raise ValueError("Program klasörü yedek hedefi olamaz.")
    token = os.urandom(40)
    with tempfile.NamedTemporaryFile(dir=root, prefix=".codega-", delete=False) as f:
        p = Path(f.name)
        try:
            f.write(token)
            f.flush()
            os.fsync(f.fileno())
        except Exception:
            f.close()
            p.unlink(missing_ok=True)
            raise
    try:
        if p.read_bytes() != token:
            raise OSError("Yazma kontrolü başarısız.")
    finally:
        p.unlink(missing_ok=True)
    return root, shutil.disk_usage(root).free


def configure(root, identity, auto):
    if not identity or len(identity) != 64:
        raise ValueError("iPhone eşleştirilmedi.")
    for sub in (".kayit", "Resimler", "Videolar", "Raporlar"):
        p = root / sub
        if p.is_symlink() or p.is_junction():
            raise ValueError("Bağlantı içermeyen bir hedef seçin.")
        p.mkdir(exist_ok=True)
    marker = root / ".kayit" / "codega.id"
    if not marker.exists():
        with marker.open("x") as f:
            f.write(str(uuid.uuid4()))
    token = str(uuid.UUID(marker.read_text().strip()))
    DATA.mkdir(parents=True, exist_ok=True)
    cfg = {"root": str(root), "auto": auto, "marker": token}
    for path, val in ((PAIR, identity), (CFG, json.dumps(cfg))):
        tmp = path.with_suffix(".new")
        tmp.write_text(val, encoding="utf8")
        tmp.replace(path)
    ensure_target(root)

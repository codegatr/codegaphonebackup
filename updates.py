"""Only install a user-approved, digest-verified release from the official repository."""

import hashlib
import json
import os
import re
import tempfile
import uuid
import urllib.error
import urllib.request
from pathlib import Path
from version import VERSION

REPO = "codegatr/codegaphonebackup"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
SITE = f"https://github.com/{REPO}/releases"
ASSET = "CODEGA-Setup.exe"
LIMIT = 160 * 1024**2


def numbers(tag):
    if not re.fullmatch(r"v?\d{1,6}\.\d{1,6}\.\d{1,6}", tag):
        raise ValueError("Sürüm numarası okunamadı.")
    return tuple(map(int, tag.removeprefix("v").split(".")))


def parse(data, current=VERSION):
    tag = data["tag_name"]
    if data.get("draft") or data.get("prerelease") or numbers(tag) <= numbers(current):
        return None
    url = f"https://github.com/{REPO}/releases/download/{tag}/{ASSET}"
    for asset in data["assets"]:
        sha = asset.get("digest") or ""
        if (
            asset["name"] == ASSET
            and asset["browser_download_url"] == url
            and re.fullmatch(r"sha256:[a-f0-9]{64}", sha)
            and 0 < asset["size"] <= LIMIT
        ):
            return tag, url, sha[7:], asset["size"]
    raise ValueError("Doğrulanabilir Windows paketi bulunamadı.")


def get(url):
    req = urllib.request.Request(
        url, headers={"User-Agent": "CODEGA-Phone-Backup/" + VERSION}
    )
    return urllib.request.urlopen(req, timeout=10)


def latest():
    with get(API) as r:
        return parse(json.loads(r.read(1048576)))


def download(release, folder, progress=None):
    tag, url, h, size = release
    if url != f"https://github.com/{REPO}/releases/download/{tag}/{ASSET}" or numbers(
        tag
    ) <= numbers(VERSION):
        raise ValueError("Geçersiz güncelleme kaynağı.")
    with tempfile.NamedTemporaryFile(dir=folder, suffix=".part", delete=False) as f:
        path = Path(f.name)
    try:
        digest = hashlib.sha256()
        with get(url) as response, path.open("wb") as f:
            while chunk := response.read(1024 * 1024):
                if f.tell() + len(chunk) > min(size, LIMIT):
                    raise ValueError("Paket beklenenden büyük.")
                digest.update(chunk)
                f.write(chunk)
                if progress:
                    progress(f.tell())
            f.flush()
            os.fsync(f.fileno())
        if path.stat().st_size != size or digest.hexdigest() != h:
            raise ValueError("İndirilen paket doğrulanamadı.")
        return path
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def replace(exe, package, expected):
    with package.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != expected:
            raise ValueError("Kurulum dosyası değişmiş.")
    old = exe.with_name("CODEGA-previous.bak")
    # A Windows watcher may still have the earlier image mapped. Rename it
    # first, keep it available until the new installation has succeeded.
    previous = exe.with_name("CODEGA-retired-" + uuid.uuid4().hex + ".bak")
    if old.exists():
        old.rename(previous)
    try:
        exe.rename(old)
        try:
            package.rename(exe)
        except OSError:
            old.rename(exe)
            raise
    except OSError:
        if previous.exists() and not old.exists():
            previous.rename(old)
        raise
    cleanup_retired(exe)


def cleanup_retired(exe):
    for retired in exe.parent.glob("CODEGA-retired-*.bak"):
        if re.fullmatch(r"CODEGA-retired-[0-9a-f]{32}\.bak", retired.name):
            try:
                retired.unlink()
            except OSError:
                pass  # Still in use, try again on a later launch.

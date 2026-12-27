from pathlib import Path
from unittest.mock import patch
import tempfile, unittest, io, hashlib
import updates as u


class Updates(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.p = Path(self.folder.name)
        self.url = f"{u.SITE}/download/v2.0.0/{u.ASSET}"
        self.a = {
            "name": u.ASSET,
            "digest": "sha256:" + hashlib.sha256(b"new").hexdigest(),
            "size": 3,
            "browser_download_url": self.url,
        }
        self.r = {"tag_name": "v2.0.0", "assets": [self.a]}

    def test_versions(self):
        self.assertGreater(u.numbers("v1.10.0"), u.numbers("1.9.9"))
        for v in ("2.0.0", "2.0.1"):
            self.assertIsNone(u.parse(self.r, v))
        self.assertIsNone(u.parse(dict(self.r, prerelease=True)))
        with self.assertRaises(ValueError):
            u.numbers("v1.0.0-rc")

    def test_reject_untrusted(self):
        for change in (
            {"digest": None},
            {"size": u.LIMIT + 1},
            {"browser_download_url": "https://example.org/x.exe"},
        ):
            with self.assertRaises(ValueError):
                u.parse(dict(self.r, assets=[dict(self.a, **change)]))

    def test_bad_download(self):
        for data in [b"bad", b"ne", b"newmore"]:
            with patch.object(u, "get", return_value=io.BytesIO(data)):
                with self.assertRaises(ValueError):
                    u.download(u.parse(self.r), self.p)
            self.assertFalse(list(self.p.iterdir()))

    def test_replace(self):
        exe = self.p / "CODEGA.exe"
        exe.write_bytes(b"old")
        release = u.parse(self.r)
        with patch.object(u, "get", return_value=io.BytesIO(b"new")):
            new = u.download(release, self.p)
        u.replace(exe, new, release[2])
        self.assertEqual(exe.read_bytes(), b"new")
        self.assertEqual((self.p / "CODEGA-previous.bak").read_bytes(), b"old")

    def test_progress(self):
        seen = []
        with patch.object(u, "get", return_value=io.BytesIO(b"new")):
            u.download(u.parse(self.r), self.p, seen.append)
        self.assertEqual(seen, [3])

    def test_rollback_on_failed_activation(self):
        exe = self.p / "CODEGA.exe"
        exe.write_bytes(b"previous")
        package = self.p / "update.part"
        package.write_bytes(b"new")
        rename = Path.rename

        def interrupt(src, dest):
            if src == package:
                raise OSError("locked")
            return rename(src, dest)

        with patch.object(Path, "rename", interrupt), self.assertRaises(OSError):
            u.replace(exe, package, u.parse(self.r)[2])
        self.assertEqual(exe.read_bytes(), b"previous")

    def test_download_mutation(self):
        exe = self.p / "CODEGA.exe"
        exe.write_bytes(b"old")
        package = self.p / "changed.part"
        package.write_bytes(b"bad")
        with self.assertRaises(ValueError):
            u.replace(exe, package, u.parse(self.r)[2])
        self.assertEqual(exe.read_bytes(), b"old")

    def test_locked_previous_watcher(self):
        exe = self.p / "CODEGA.exe"
        old = self.p / "CODEGA-previous.bak"
        package = self.p / "package.part"
        old.write_bytes(b"watcher")
        exe.write_bytes(b"current")
        package.write_bytes(b"new")
        with patch.object(Path, "unlink", side_effect=PermissionError("locked")):
            u.replace(exe, package, u.parse(self.r)[2])
        self.assertEqual(exe.read_bytes(), b"new")
        self.assertEqual(old.read_bytes(), b"current")
        self.assertEqual(
            next(self.p.glob("CODEGA-retired-*.bak")).read_bytes(), b"watcher"
        )
        u.cleanup_retired(exe)
        self.assertFalse(list(self.p.glob("CODEGA-retired-*.bak")))

    def test_failed_activation_restores_previous(self):
        exe = self.p / "CODEGA.exe"
        old = self.p / "CODEGA-previous.bak"
        package = self.p / "package.part"
        old.write_bytes(b"older")
        exe.write_bytes(b"current")
        package.write_bytes(b"new")
        rename = Path.rename

        def interrupt(src, dst):
            if src == package:
                raise OSError("locked")
            return rename(src, dst)

        with patch.object(Path, "rename", interrupt), self.assertRaises(OSError):
            u.replace(exe, package, u.parse(self.r)[2])
        self.assertEqual(exe.read_bytes(), b"current")
        self.assertEqual(old.read_bytes(), b"older")

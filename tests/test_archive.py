from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch
from types import SimpleNamespace
import json, tempfile, queue
import iphone
from codega_usb import Edge


class ArchiveTests(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ("Resimler", "Videolar", ".kayit"):
            (self.root / name).mkdir()
        self.idx = self.root / ".kayit" / "dosyalar.jsonl"
        self.src = self.root / "example.jpg"
        self.src.write_bytes(b"good")
        self.db = {}
        self.guard = Mock()
        self.enterContext(patch.object(iphone, "ensure_target", self.guard))
        self.enterContext(patch.object(iphone, "DATA", self.root))
        self.enterContext(patch.object(iphone, "events", queue.Queue()))
        self.addCleanup(iphone.stop.clear)

    def copy(self, source=None, damaged=()):
        return iphone.transfer(
            self.root,
            self.idx,
            self.db,
            "source-id",
            "Resimler",
            "photo.jpg",
            4,
            source or (lambda: self.src),
            True,
            damaged,
        )

    def test_resume_after_interruption(self):
        with self.assertRaises(OSError):
            self.copy(Mock(side_effect=OSError("disconnected")))
        self.assertFalse(self.idx.exists())
        self.assertTrue(self.copy())
        self.assertFalse(self.copy(Mock(side_effect=AssertionError("repeat transfer"))))
        self.assertEqual(iphone.read_index(self.idx), self.db)

    def test_low_space_before_usb(self):
        with patch("iphone.shutil.disk_usage", return_value=SimpleNamespace(free=2)):
            with self.assertRaises(OSError):
                self.copy(Mock(side_effect=AssertionError("unnecessary read")))
        self.assertFalse(self.idx.exists())

    def test_target_swapped(self):
        self.guard.side_effect = [None, OSError("target changed")]
        with self.assertRaises(OSError):
            self.copy()
        self.assertEqual(list((self.root / "Resimler").iterdir()), [])

    def test_cancel_does_not_commit(self):
        iphone.stop.set()
        with self.assertRaises(iphone.Cancelled):
            self.copy()
        self.assertFalse(self.idx.exists())
        self.assertFalse(list(self.root.rglob("*.part")))

    def test_same_size_repair_is_non_destructive(self):
        self.copy()
        old = self.root / "Resimler" / "photo.jpg"
        old.write_bytes(b"fail")
        iphone.run(True, self.root)
        broken = json.loads((self.root / ".kayit" / "repair.json").read_text())
        self.assertEqual(broken, [["Resimler", "photo.jpg"]])
        self.assertTrue(self.copy(damaged=set(map(tuple, broken))))
        self.assertEqual(old.read_bytes(), b"fail")
        self.assertEqual((old.parent / self.db["source-id"][1]).read_bytes(), b"good")
        iphone.run(True, self.root)
        self.assertEqual(
            json.loads((self.root / ".kayit" / "repair.json").read_text()), []
        )

    def test_damaged_catalog_detected(self):
        self.idx.write_bytes(b'["partial"')
        self.copy()
        issues = []
        self.assertEqual(iphone.read_index(self.idx, issues), self.db)
        self.assertEqual(issues, [1])
        iphone.run(True, self.root)
        self.assertIn("Eksik", list(iphone.events.queue)[-1][0])

    def test_dead_usb_is_not_retried(self):
        attempt = Mock(side_effect=RuntimeError())
        with self.assertRaises(ConnectionError):
            iphone.retry_transient(attempt, Mock(), lambda: False)
        attempt.assert_called_once()

    def test_transient_recovery(self):
        attempt = Mock(side_effect=[RuntimeError(), 42])
        with patch.object(iphone.stop, "wait", return_value=False):
            self.assertEqual(iphone.retry_transient(attempt, Mock(), lambda: True), 42)

    def test_reconnect(self):
        edge = Edge()
        hits = []
        for i, v in enumerate((False, True, True, True, False, True, True)):
            if edge.tick(v):
                edge.active = True
                hits.append(i)
        self.assertEqual(hits, [2, 6])

from pathlib import Path
from unittest import TestCase
from interface import render, W, H


class DashboardTests(TestCase):
    def controls(self, **changes):
        state = dict(
            page=0,
            data=None,
            phone=[],
            nas="Erişim yok",
            busy=False,
            updating=False,
            checking=False,
            release=None,
            status="Güncel",
            usb=False,
            loading=False,
            title="Arşiv hazır",
            detail="A" * 200,
            counts=None,
            offset=0,
        )
        state.update(changes)
        _, targets = render(state, Path("Arşiv"), focus="page0")
        for x, y, a, b in targets.values():
            self.assertTrue(0 <= x < a <= W and 0 <= y < b <= H)
        return targets

    def test_offline(self):
        keys = self.controls()
        self.assertIn("retry", keys)
        self.assertNotIn("start", keys)

    def test_running(self):
        keys = self.controls(busy=True, counts=[1, 3, 0, 0])
        self.assertIn("stop", keys)
        self.assertNotIn("settings", keys)
        self.assertNotIn("tool5", self.controls(page=1, busy=True))

    def test_history(self):
        rows = [("01.01.2026", "USB", "Tamamlandı", [2, 1, 0, 0])] * 8
        keys = self.controls(page=2, data=([], None, rows), offset=7)
        self.assertIn("prev", keys)
        self.assertIn("log0", keys)
        self.assertNotIn("log1", keys)
        self.assertNotIn("next", keys)

    def test_update(self):
        self.assertNotIn("start", self.controls(updating=True, nas="Bağlı"))
        self.assertIn("close", self.controls(installed=True))

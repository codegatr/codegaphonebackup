import unittest
from unittest.mock import Mock
from update_panel import frame, UpdatePanel, W, H


class PanelTests(unittest.TestCase):
    def test_drawing(self):
        for stage in ("ready", "waiting", "downloading", "checking", "done", "error"):
            a = frame(0, stage, "v2.0.0", 100, 50)
            self.assertEqual(a.size, (W, H))
            self.assertNotEqual(
                a.tobytes(), frame(0.6, stage, "v2.0.0", 100, 50).tobytes()
            )

    def test_waits_for_backup_then_runs_once(self):
        panel = UpdatePanel.__new__(UpdatePanel)
        panel.stage = "waiting"
        panel.busy = Mock(side_effect=[True, False])
        panel.begin = Mock()
        panel.advance()
        panel.begin.assert_not_called()
        panel.advance()
        panel.advance()
        panel.begin.assert_called_once()

    def test_defer(self):
        panel = UpdatePanel.__new__(UpdatePanel)
        panel.w = Mock()
        panel.stage = "waiting"
        panel.begin = Mock()
        panel.close()
        panel.advance()
        panel.begin.assert_not_called()

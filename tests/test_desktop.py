"""Desktop smoke tests. Use temporary data and silence all reminder sounds."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from reminder_app import ReminderApp, TimerDialog
from timer_core import ReminderTimer, load_timers


class DesktopTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "timers.json"

    def open_app(self):
        self.app = ReminderApp(self.path)
        self.app.play_sound = Mock(return_value="")
        self.addCleanup(self.app.destroy)
        self.app.update()
        return self.app

    def test_bad_file_protected(self):
        self.path.write_bytes(b"[{")
        with patch("reminder_app.messagebox.showerror") as warning:
            app = self.open_app()
        warning.assert_called_once()
        self.assertTrue(app.buttons[0].instate(["disabled"]))
        self.assertEqual(self.path.read_bytes(), b"[{")

    def test_empty_state_and_table_alternate(self):
        app = self.open_app()
        self.assertTrue(app.empty.winfo_ismapped())
        timer = ReminderTimer("喝水", "", 20, 1)
        timer.reset()
        app.timers.append(timer)
        app.changed(timer.id)
        app.update()
        self.assertTrue(app.tree.winfo_ismapped())
        self.assertFalse(app.empty.winfo_ismapped())
        self.assertEqual(app.tree.set(timer.id, "segment"), "20 分钟")
        with patch("reminder_app.messagebox.askyesno", return_value=True):
            app.delete_selected()
        app.update()
        self.assertTrue(app.empty.winfo_ismapped())
        self.assertFalse(app.tree.winfo_ismapped())

    def test_dial_tracks_selection_and_pause(self):
        app = self.open_app()
        active = ReminderTimer("学习", "", 40, 1)
        active.reset()
        paused = ReminderTimer.from_dict(
            {"title": "喝水", "interval_minutes": 20, "enabled": False, "paused_seconds": 600}
        )
        app.timers = [active, paused]
        app.refresh_list(active.id)
        self.assertEqual(app.dial_state[0], 60)
        app.tree.selection_set(paused.id)
        app.update()
        self.assertEqual(app.dial_state[0], 30)
        paused_color = app.dial_state[1]
        app.toggle_selected()
        self.assertEqual(app.dial_state[0], 30)
        self.assertNotEqual(app.dial_state[1], paused_color)

    def test_dialog_and_selection(self):
        app = self.open_app()
        self.assertIsNone(app.tick_id)
        dialog = TimerDialog(app)
        dialog.title_var.set("期末复习")
        dialog.segments_text.insert("1.0", "学习，40\n休息,15")
        app.update()
        self.assertTrue(dialog.interval_spin.instate(["disabled"]))
        dialog.save()
        timer = dialog.result
        app.timers.append(timer)
        app.changed(timer.id)
        app.toggle_selected()
        self.assertIsNone(app.tick_id)
        self.assertFalse(load_timers(self.path)[0].enabled)
        app.toggle_selected()
        self.assertTrue(timer.enabled)
        app.geometry("900x530")
        app.update()
        app.layout(900, 530)
        self.assertLessEqual(sum(app.widths), app.tree.winfo_width())
        self.assertEqual(app.tree.selection(), (timer.id,))
        self.assertEqual(app.canvas.itemcget(app.fields["focus"][0], "text"), "期末复习")
        with patch("reminder_app.messagebox.askyesno", return_value=True):
            app.delete_selected()
        self.assertIsNone(app.selected)
        self.assertIsNone(app.tick_id)
        self.assertEqual(load_timers(self.path), [])

    def test_simultaneous_notifications_during_edit(self):
        app = self.open_app()
        app.timers = [ReminderTimer(name, "", 0, 1) for name in ("A", "B")]
        for timer in app.timers:
            timer.reset()
        app.refresh_list()
        dialog = TimerDialog(app)
        app.after_cancel(app.tick_id)
        app.tick()
        self.assertEqual(len(app.pending), 1)
        self.assertEqual(app.grab_current(), app.popup)
        self.assertTrue(all(t.completed for t in load_timers(self.path)))
        app.close_notification()
        self.assertEqual(app.play_sound.call_count, 2)
        app.close_notification()
        self.assertIsNone(app.popup)
        self.assertEqual(app.grab_current(), dialog)
        dialog.destroy()


if __name__ == "__main__":
    unittest.main()

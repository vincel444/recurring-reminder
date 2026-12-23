import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from timer_core import ReminderTimer, latest_active, load_timers, parse_segments, save_timers


class TimerTests(unittest.TestCase):
    def setUp(self):
        self.at = datetime(2026, 7, 2, 12)
        clock = patch("timer_core.now", side_effect=lambda: self.at)
        clock.start()
        self.addCleanup(clock.stop)

    def test_pause_reload_resume(self):
        timer = ReminderTimer("复习", "", 40, 2)
        timer.reset()
        self.at += timedelta(seconds=71.3)
        timer.pause()
        self.at += timedelta(days=1)
        timer = ReminderTimer.from_dict(timer.to_dict())
        self.assertEqual(timer.remaining_seconds(), 2329)
        timer.resume()
        self.assertEqual(timer.next_time, self.at + timedelta(seconds=2328.7))

    def test_edit_preserves_deadline(self):
        timer = ReminderTimer("复习", "", 40, 2)
        timer.reset()
        deadline = timer.next_time
        self.at += timedelta(minutes=8)
        timer.edit("学习", "站起来", timer.segments, 4, "ring.wav")
        self.assertEqual(timer.next_time, deadline)
        timer.edit("学习", "", parse_segments("", "学习", 2), 4, "")
        self.assertEqual(timer.remaining_seconds(), 120)

    def test_rounds_and_zero_minutes(self):
        parts = parse_segments("学习，40\n\n休息,15\n切换 0", "", 5)
        timer = ReminderTimer("复习", "", 5, 2, parts)
        timer.reset()
        for i in range(6):
            self.assertEqual(timer.done_count, i // 3)
            self.assertEqual(timer.remaining_seconds(), [2400, 900, 0][i % 3])
            self.at = timer.next_time
            self.assertTrue(timer.is_due())
            timer.finish_one_round()
        self.assertTrue(timer.completed)
        self.assertFalse(timer.enabled)
        self.assertFalse(timer.is_due())
        timer.resume()
        self.assertEqual((timer.done_count, timer.segment_index), (0, 0))

    def test_latest_action_wins_not_earliest_deadline(self):
        timers = [ReminderTimer("短", "", 1, 2), ReminderTimer("长", "", 60, 2)]
        for timer in timers:
            timer.reset()
            self.at += timedelta(seconds=1)
        self.assertIs(latest_active(timers), timers[1])
        timers[0].reset()
        self.assertIs(latest_active(timers), timers[0])
        timers[0].pause()
        self.assertIs(latest_active(timers), timers[1])
        timers[1].pause()
        self.assertIsNone(latest_active(timers))

    def test_old_file(self):
        t = ReminderTimer.from_dict({"title": "喝水", "next_time": "2026-07-02 12:08:00"})
        self.assertEqual(t.remaining_seconds(), 480)
        paused = ReminderTimer.from_dict({"interval_minutes": 18, "enabled": False})
        paused.resume()
        self.assertEqual(paused.remaining_seconds(), 1080)

    def test_invalid_duration_reports_row(self):
        for text in ("休息,-1", "休息,abc", "休息,1441", "休息"):
            with self.assertRaisesRegex(ValueError, "第 2 行"):
                parse_segments("学习,40\n" + text, "", 1)

    def test_atomic_replace_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "timers.json"
            save_timers(path, [ReminderTimer("喝水", "", 30, 1)])
            with patch("timer_core.os.replace", side_effect=PermissionError), self.assertRaises(PermissionError):
                save_timers(path, [])
            self.assertEqual(load_timers(path)[0].title, "喝水")
            self.assertEqual(list(path.parent.iterdir()), [path])


if __name__ == "__main__":
    unittest.main()

"""Timer state and persistence, independent of the desktop interface."""

from __future__ import annotations

import json
import math
import os
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

MOJIBAKE_MARKERS = ("锛", "鍒", "鎻", "寰", "瀛", "浼", "鏃", "涓", "缁", "杩", "鐘")


def now():
    return datetime.now()


def parse_time(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
        return parsed if parsed.tzinfo is None else None
    except (TypeError, ValueError):
        return None


def format_time(value):
    if not value:
        return None
    return value.isoformat(sep=" ")


def clamp_int(value, default, minimum=None):
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        number = default
    if minimum is not None:
        number = max(minimum, number)
    return number


def repair_text(value):
    if not isinstance(value, str) or not any(marker in value for marker in MOJIBAKE_MARKERS):
        return value
    try:
        repaired = value.encode("gbk").decode("utf-8")
    except UnicodeError:
        return value
    return repaired if repaired else value


def normalize_segments(segments, fallback_title="提醒", fallback_minutes=30):
    normalized = []
    if isinstance(segments, list):
        for item in segments:
            if not isinstance(item, dict):
                continue
            name = str(repair_text(item.get("name") or fallback_title)).strip() or fallback_title
            minutes = clamp_int(item.get("minutes"), fallback_minutes, 0)
            normalized.append({"name": name, "minutes": minutes})
    if not normalized:
        normalized.append({"name": fallback_title or "提醒", "minutes": clamp_int(fallback_minutes, 30, 0)})
    return normalized


def checked_number(text, label, lower, upper):
    try:
        value = int(text)
        if lower <= value <= upper:
            return value
    except ValueError:
        pass
    raise ValueError(f"{label}应为 {lower} 到 {upper} 之间的整数。")


def parse_segments(text, title, interval):
    segments = []
    for row, line in enumerate(text.splitlines(), 1):
        line = line.strip().replace("，", ",")
        if not line:
            continue
        parts = line.rsplit(",", 1) if "," in line else line.rsplit(None, 1)
        if len(parts) != 2 or not parts[0].strip():
            raise ValueError(f"第 {row} 行请填写名称和分钟数，例如 学习,40。")
        minutes = checked_number(parts[1], f"第 {row} 行的分钟数", 0, 1440)
        segments.append({"name": parts[0].strip(), "minutes": minutes})
    return segments or [{"name": title, "minutes": interval}]


@dataclass
class ReminderTimer:
    title: str
    note: str
    interval_minutes: int
    repeat_count: int
    segments: list[dict] = field(default_factory=list)
    sound_path: str = ""
    id: str = field(default_factory=lambda: uuid4().hex)
    done_count: int = 0
    enabled: bool = True
    next_time: datetime | None = None
    segment_index: int = 0

    paused_seconds: float | None = None
    started_at: datetime | None = None

    def __post_init__(self):
        self.segments = normalize_segments(self.segments, self.title, self.interval_minutes)
        if not 0 <= self.segment_index < len(self.segments):
            self.segment_index = 0
        self.interval_minutes = self.current_segment()["minutes"]

    @property
    def completed(self):
        return self.done_count >= self.repeat_count

    @classmethod
    def from_dict(cls, data):
        title = repair_text(data.get("title") or "未命名提醒")
        note = repair_text(data.get("note") or "")
        interval = clamp_int(data.get("interval_minutes"), 1, 0)
        paused = data.get("paused_seconds")
        timer = cls(
            id=str(data.get("id") or uuid4().hex),
            title=str(title),
            note=str(note),
            interval_minutes=interval,
            repeat_count=clamp_int(data.get("repeat_count"), 1, 1),
            segments=data.get("segments"),
            started_at=parse_time(data.get("started_at")),
            paused_seconds=float(paused) if paused is not None else None,
            sound_path=str(data.get("sound_path") or ""),
            done_count=clamp_int(data.get("done_count"), 0, 0),
            enabled=bool(data.get("enabled", True)),
            next_time=parse_time(data.get("next_time")),
            segment_index=clamp_int(data.get("segment_index"), 0, 0),
        )
        if timer.completed:
            timer.enabled = False
            timer.paused_seconds = None
        if timer.enabled:
            if timer.next_time is None:
                timer.schedule_from_now()
        else:
            timer.next_time = None
            if not timer.completed and paused is None:
                timer.paused_seconds = timer.interval_minutes * 60
            if (
                timer.paused_seconds is not None
                and not 0 <= timer.paused_seconds <= timer.interval_minutes * 60
            ):
                raise ValueError("暂停时间无效")
        return timer

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "note": self.note,
            "interval_minutes": self.interval_minutes,
            "repeat_count": self.repeat_count,
            "segments": self.segments,
            "sound_path": self.sound_path,
            "done_count": self.done_count,
            "enabled": self.enabled,
            "paused_seconds": self.paused_seconds,
            "started_at": format_time(self.started_at),
            "next_time": format_time(self.next_time),
            "segment_index": self.segment_index,
        }

    def current_segment(self):
        return self.segments[self.segment_index]

    def schedule_from_now(self):
        self.interval_minutes = self.current_segment()["minutes"]
        self.next_time = now() + timedelta(minutes=self.interval_minutes)
        self.paused_seconds = None

    def remaining_seconds(self, at=None):
        if self.completed:
            return 0
        if not self.enabled:
            return math.ceil(self.paused_seconds or 0)
        if self.next_time is None:
            return None
        return max(0, math.ceil((self.next_time - (at or now())).total_seconds()))

    def is_due(self, at=None):
        return self.enabled and self.next_time is not None and (at or now()) >= self.next_time

    def pause(self):
        if self.enabled:
            duration = self.interval_minutes * 60
            remaining = (self.next_time - now()).total_seconds() if self.next_time else duration
            self.paused_seconds = min(duration, max(0, remaining))
            self.next_time = None
            self.enabled = False

    def resume(self):
        if self.completed:
            self.reset()
        elif not self.enabled:
            self.enabled = True
            self.started_at = now()
            self.next_time = self.started_at + timedelta(seconds=self.paused_seconds or 0)
            self.paused_seconds = None

    def finish_one_round(self):
        if self.segment_index == len(self.segments) - 1:
            self.done_count += 1
            if self.completed:
                self.enabled = False
                self.next_time = None
                return
            self.segment_index = 0
        else:
            self.segment_index += 1
        self.schedule_from_now()

    def reset(self):
        self.done_count = self.segment_index = 0
        self.enabled = True
        self.started_at = now()
        self.schedule_from_now()

    def edit(self, title, note, segments, repeat, sound_path):
        old_minutes = self.interval_minutes
        self.title, self.note, self.sound_path = title, note, sound_path
        self.segments = segments
        self.repeat_count = repeat
        self.done_count = min(self.done_count, repeat)
        missing = self.segment_index >= len(segments)
        if missing:
            self.segment_index = 0
        self.interval_minutes = self.current_segment()["minutes"]
        if self.completed:
            self.enabled = False
            self.next_time = self.paused_seconds = None
        elif missing or self.interval_minutes != old_minutes:
            if self.enabled:
                self.schedule_from_now()
            else:
                self.paused_seconds = self.interval_minutes * 60
        elif not self.enabled and self.paused_seconds is None:
            self.paused_seconds = self.interval_minutes * 60


def latest_active(timers):
    # Old files have no start time. Use creation order to break ties.
    return max(
        (t for t in reversed(timers) if t.enabled), key=lambda t: t.started_at or datetime.min, default=None
    )


def load_timers(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return []
    if not isinstance(data, list) or any(not isinstance(t, dict) for t in data):
        raise ValueError("提醒文件格式错误")
    timers = [ReminderTimer.from_dict(item) for item in data]
    if len({timer.id for timer in timers}) != len(timers):
        raise ValueError("文件中存在重复的任务 ID")
    return timers


def save_timers(path, timers):
    # Replace only after a complete write, on the same disk.
    path = Path(path)
    temp = tempfile.NamedTemporaryFile(
        dir=path.parent, prefix="timers-", suffix=".tmp", mode="w", encoding="utf-8", delete=False
    )
    try:
        with temp:
            json.dump([timer.to_dict() for timer in timers], temp, ensure_ascii=False, indent=2)
        os.replace(temp.name, path)
    finally:
        if os.path.exists(temp.name):
            os.unlink(temp.name)

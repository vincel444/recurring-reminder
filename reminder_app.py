import json
import os
import re
import sys
import ctypes
import tkinter as tk
import tkinter.font as tkfont
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from tkinter import filedialog, messagebox, ttk
from uuid import uuid4

try:
    import winsound
except ImportError:
    winsound = None


APP_TITLE = "Recurring reminder"
DATA_FILE = "timers.json"
TICK_MS = 1000
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"

BG = "#121417"
PANEL = "#f0f1ed"
PANEL_ALT = "#eceee7"
TEXT = "#181c20"
MUTED = "#6f7579"
FAINT = "#8b918f"
ACCENT = "#f59f28"
ACCENT_HOVER = "#d98910"
ACCENT_SOFT = "#fff2d8"
BORDER = "#7a8387"
LINE = "#c5cbc8"
WARNING = "#ffefd0"
SUCCESS = "#e8f5ea"
DANGER = "#d84a3a"

MOJIBAKE_MARKERS = ("锛", "鍒", "鎻", "寰", "瀛", "浼", "鏃", "涓", "缁", "杩", "鐘")


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


DATA_PATH = os.path.join(app_dir(), DATA_FILE)


def resource_path(relative_path):
    base_path = getattr(sys, "_MEIPASS", app_dir())
    return os.path.join(base_path, relative_path)


ICON_PATH = resource_path(os.path.join("assets", "app_icon.ico"))
ICON_PNG_PATH = resource_path(os.path.join("assets", "app_icon.png"))


def now():
    return datetime.now()


def parse_time(value):
    if not value:
        return None
    try:
        return datetime.strptime(value, TIME_FORMAT)
    except ValueError:
        return None


def format_time(value):
    if not value:
        return None
    return value.strftime(TIME_FORMAT)


def clamp_int(value, default, minimum=None):
    try:
        number = int(value)
    except (TypeError, ValueError):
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


def fit_cell(value, max_chars):
    value = str(value)
    if len(value) <= max_chars:
        return value
    return value[: max(0, max_chars - 1)] + "…"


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

    @classmethod
    def from_dict(cls, data):
        title = repair_text(data.get("title") or "未命名提醒")
        note = repair_text(data.get("note") or "")
        interval = clamp_int(data.get("interval_minutes"), 1, 0)
        segments = normalize_segments(data.get("segments"), title, interval)
        timer = cls(
            id=data.get("id") or uuid4().hex,
            title=title,
            note=note,
            interval_minutes=interval,
            repeat_count=clamp_int(data.get("repeat_count"), 1, 1),
            segments=segments,
            sound_path=data.get("sound_path") or "",
            done_count=clamp_int(data.get("done_count"), 0, 0),
            enabled=bool(data.get("enabled", True)),
            next_time=parse_time(data.get("next_time")),
            segment_index=clamp_int(data.get("segment_index"), 0, 0),
        )
        if timer.segment_index >= len(timer.segments):
            timer.segment_index = 0
        if timer.enabled and timer.next_time is None:
            timer.schedule_from_now()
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
            "next_time": format_time(self.next_time),
            "segment_index": self.segment_index,
        }

    def current_segment(self):
        self.segments = normalize_segments(self.segments, self.title, self.interval_minutes)
        if self.segment_index >= len(self.segments):
            self.segment_index = 0
        return self.segments[self.segment_index]

    def segment_summary(self):
        segments = normalize_segments(self.segments, self.title, self.interval_minutes)
        return "  /  ".join(f"{item['name']} {item['minutes']} 分钟" for item in segments)

    def schedule_from_now(self):
        segment = self.current_segment()
        self.interval_minutes = segment["minutes"]
        self.next_time = now() + timedelta(minutes=segment["minutes"])

    def remaining_seconds(self):
        if not self.enabled or not self.next_time:
            return None
        return max(0, int((self.next_time - now()).total_seconds()))

    def is_due(self):
        return self.enabled and self.next_time is not None and now() >= self.next_time

    def finish_one_round(self):
        if self.segment_index >= len(self.segments) - 1:
            self.done_count += 1
            self.segment_index = 0
            if self.done_count >= self.repeat_count:
                self.enabled = False
                self.next_time = None
            else:
                self.schedule_from_now()
        else:
            self.segment_index += 1
            self.schedule_from_now()

    def reset(self):
        self.done_count = 0
        self.segment_index = 0
        self.enabled = True
        self.schedule_from_now()


class TimerDialog(tk.Toplevel):
    def __init__(self, parent, timer=None):
        super().__init__(parent)
        self.title("编辑提醒" if timer else "新增提醒")
        self.resizable(False, False)
        self.configure(bg=BG)
        self.result = None
        self.timer = timer

        self.title_var = tk.StringVar(value=timer.title if timer else "")
        self.interval_var = tk.StringVar(value=str(timer.interval_minutes) if timer else "30")
        self.repeat_var = tk.StringVar(value=str(timer.repeat_count) if timer else "8")
        self.sound_var = tk.StringVar(value=timer.sound_path if timer and timer.sound_path else "")

        frame = ttk.Frame(self, padding=24, style="Dialog.TFrame")
        frame.grid(row=0, column=0, sticky="nsew")
        frame.columnconfigure((0, 1), weight=1)

        ttk.Label(frame, text="提醒内容", style="DialogTitle.TLabel").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(frame, text="用多段流程可以做番茄钟、学习/休息循环、喝水提醒等。", style="DialogHint.TLabel").grid(
            row=1,
            column=0,
            columnspan=2,
            sticky="w",
            pady=(4, 18),
        )

        ttk.Label(frame, text="标题", style="Form.TLabel").grid(row=2, column=0, sticky="w")
        title_entry = ttk.Entry(frame, textvariable=self.title_var, width=44, style="Modern.TEntry")
        title_entry.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(6, 14))

        ttk.Label(frame, text="单段间隔（分钟）", style="Form.TLabel").grid(row=4, column=0, sticky="w")
        ttk.Label(frame, text="完整流程循环次数", style="Form.TLabel").grid(row=4, column=1, sticky="w", padx=(14, 0))

        interval_spin = ttk.Spinbox(frame, from_=0, to=1440, textvariable=self.interval_var, width=14)
        interval_spin.grid(row=5, column=0, sticky="ew", pady=(6, 14))

        repeat_spin = ttk.Spinbox(frame, from_=1, to=999, textvariable=self.repeat_var, width=14)
        repeat_spin.grid(row=5, column=1, sticky="ew", padx=(14, 0), pady=(6, 14))

        ttk.Label(frame, text="多段流程（每行：名称,分钟，例如：学习,40）", style="Form.TLabel").grid(
            row=6,
            column=0,
            columnspan=2,
            sticky="w",
        )
        self.segments_text = self.text_box(frame, height=4)
        self.segments_text.grid(row=7, column=0, columnspan=2, sticky="ew", pady=(6, 14))
        segments = normalize_segments(timer.segments, timer.title, timer.interval_minutes) if timer else []
        if segments:
            self.segments_text.insert("1.0", "\n".join(f"{item['name']},{item['minutes']}" for item in segments))

        ttk.Label(frame, text="备注", style="Form.TLabel").grid(row=8, column=0, sticky="w")
        self.note_text = self.text_box(frame, height=5)
        self.note_text.grid(row=9, column=0, columnspan=2, sticky="ew", pady=(6, 20))
        if timer:
            self.note_text.insert("1.0", timer.note)

        ttk.Label(frame, text="铃声文件（优先 wav）", style="Form.TLabel").grid(row=10, column=0, sticky="w")
        sound_row = ttk.Frame(frame, style="Dialog.TFrame")
        sound_row.grid(row=11, column=0, columnspan=2, sticky="ew", pady=(6, 16))
        sound_row.columnconfigure(0, weight=1)
        sound_entry = ttk.Entry(sound_row, textvariable=self.sound_var, style="Modern.TEntry")
        sound_entry.grid(row=0, column=0, sticky="ew")
        ttk.Button(sound_row, text="选择文件", command=self.pick_sound, style="Ghost.TButton").grid(row=0, column=1, padx=(10, 0))
        ttk.Button(sound_row, text="清除", command=self.clear_sound, style="Ghost.TButton").grid(row=0, column=2, padx=(8, 0))

        button_row = ttk.Frame(frame, style="Dialog.TFrame")
        button_row.grid(row=12, column=0, columnspan=2, sticky="e")
        ttk.Button(button_row, text="取消", command=self.destroy, style="Ghost.TButton").grid(row=0, column=0, padx=(0, 10))
        ttk.Button(button_row, text="保存", command=self.save, style="Accent.TButton").grid(row=0, column=1)

        title_entry.focus_set()
        self.bind("<Escape>", lambda _event: self.destroy())
        self.bind("<Control-Return>", lambda _event: self.save())
        self.transient(parent)
        self.grab_set()
        self.update_idletasks()
        self.geometry(f"+{parent.winfo_rootx() + 90}+{parent.winfo_rooty() + 80}")

    def text_box(self, parent, height):
        return tk.Text(
            parent,
            width=44,
            height=height,
            wrap="word",
            relief="flat",
            bg=PANEL_ALT,
            fg=TEXT,
            insertbackground=TEXT,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
            padx=10,
            pady=8,
            font=("Segoe UI", 10),
        )

    def save(self):
        title = self.title_var.get().strip() or "未命名提醒"
        interval = clamp_int(self.interval_var.get(), 30, 0)
        repeat = clamp_int(self.repeat_var.get(), 1, 1)
        note = self.note_text.get("1.0", "end").strip()
        segments = self.parse_segments(title, interval)
        sound_path = self.sound_var.get().strip()

        if self.timer:
            self.timer.title = title
            self.timer.interval_minutes = interval
            self.timer.repeat_count = repeat
            self.timer.segments = segments
            self.timer.sound_path = sound_path
            self.timer.note = note
            if self.timer.done_count >= repeat:
                self.timer.done_count = 0
                self.timer.segment_index = 0
            if self.timer.segment_index >= len(segments):
                self.timer.segment_index = 0
            if self.timer.enabled:
                self.timer.schedule_from_now()
            self.result = self.timer
        else:
            timer = ReminderTimer(
                title=title,
                note=note,
                interval_minutes=interval,
                repeat_count=repeat,
                segments=segments,
                sound_path=sound_path,
            )
            timer.schedule_from_now()
            self.result = timer

        self.destroy()

    def parse_segments(self, fallback_title, fallback_minutes):
        lines = self.segments_text.get("1.0", "end").splitlines()
        segments = []
        for line in lines:
            value = line.strip()
            if not value:
                continue
            if "," in value:
                name, minutes = value.rsplit(",", 1)
            else:
                parts = value.rsplit(maxsplit=1)
                if len(parts) == 2:
                    name, minutes = parts
                else:
                    name, minutes = value, fallback_minutes
            name = name.strip() or fallback_title
            segments.append({"name": name, "minutes": clamp_int(minutes, fallback_minutes, 0)})
        return normalize_segments(segments, fallback_title, fallback_minutes)

    def pick_sound(self):
        path = filedialog.askopenfilename(
            title="选择铃声文件",
            filetypes=[
                ("音频文件", "*.wav *.WAV *.mp3 *.MP3 *.wma *.WMA"),
                ("WAV 文件", "*.wav"),
                ("所有文件", "*.*"),
            ],
        )
        if path:
            self.sound_var.set(path)

    def clear_sound(self):
        self.sound_var.set("")


class ReminderApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self._icon_photo = None
        self.title(APP_TITLE)
        self.geometry("1280x768")
        self.resizable(False, False)
        self.configure(bg=BG)
        self.set_windows_app_id()
        self.apply_window_icon(self)
        self.timers = []
        self.notifying = set()

        self.style = ttk.Style(self)
        self.setup_style()
        self.create_widgets()
        self.load_timers()
        self.refresh_list()
        self.center_window()
        self.after(TICK_MS, self.tick)

    def setup_style(self):
        try:
            self.style.theme_use("clam")
        except tk.TclError:
            pass

        self.option_add("*Font", "{Segoe UI} 10")
        self.style.configure("App.TFrame", background=BG)
        self.style.configure("Panel.TFrame", background=PANEL)
        self.style.configure("Card.TFrame", background=PANEL, relief="flat")
        self.style.configure("Dialog.TFrame", background=PANEL)
        self.style.configure("Toolbar.TFrame", background=BG)
        self.style.configure("Title.TLabel", background=BG, foreground=PANEL, font="{Segoe UI} 23 bold")
        self.style.configure("Sub.TLabel", background=BG, foreground="#adb3b0", font="{Segoe UI} 10")
        self.style.configure("PanelSub.TLabel", background=PANEL, foreground=MUTED, font="{Segoe UI} 10")
        self.style.configure("PanelTitle.TLabel", background=PANEL, foreground=TEXT, font="{Segoe UI} 13 bold")
        self.style.configure("DialogTitle.TLabel", background=PANEL, foreground=TEXT, font="{Segoe UI} 16 bold")
        self.style.configure("DialogHint.TLabel", background=PANEL, foreground=MUTED, font="{Segoe UI} 9")
        self.style.configure("Form.TLabel", background=PANEL, foreground=TEXT, font="{Segoe UI} 10")
        self.style.configure("MetricValue.TLabel", background=PANEL, foreground=TEXT, font="{Segoe UI} 21 bold")
        self.style.configure("MetricLabel.TLabel", background=PANEL, foreground=MUTED, font="{Segoe UI} 9")
        self.style.configure("Status.TLabel", background=BG, foreground="#adb3b0", font="{Segoe UI} 9")
        self.style.configure("TButton", padding=(12, 8), font="{Segoe UI} 10", borderwidth=0)
        self.style.configure("Ghost.TButton", padding=(12, 8), font="{Segoe UI} 10")
        self.style.configure("Danger.TButton", padding=(12, 8), font="{Segoe UI} 10")
        self.style.configure("Accent.TButton", padding=(16, 9), font="{Segoe UI} 10 bold", borderwidth=0)
        self.style.map(
            "Accent.TButton",
            foreground=[("active", "white"), ("!disabled", "white")],
            background=[("active", ACCENT_HOVER), ("!disabled", ACCENT)],
        )
        self.style.map(
            "Danger.TButton",
            foreground=[("active", "white"), ("!disabled", "white")],
            background=[("active", "#b91c1c"), ("!disabled", DANGER)],
        )
        self.style.configure(
            "Modern.TEntry",
            fieldbackground=PANEL_ALT,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            padding=(8, 7),
        )
        self.style.configure(
            "Treeview",
            background=PANEL,
            fieldbackground=PANEL,
            foreground=TEXT,
            rowheight=52,
            bordercolor=PANEL,
            lightcolor=PANEL,
            darkcolor=PANEL,
            font="{Segoe UI} 10",
        )
        self.style.configure(
            "Treeview.Heading",
            background="#1c2025",
            foreground=PANEL,
            relief="flat",
            borderwidth=0,
            font="{Segoe UI} 10 bold",
        )
        self.style.map("Treeview", background=[("selected", ACCENT_SOFT)], foreground=[("selected", TEXT)])

    def create_widgets(self):
        self.canvas = tk.Canvas(self, width=1280, height=768, bg=BG, highlightthickness=0)
        self.canvas.place(x=0, y=0, relwidth=1, relheight=1)
        self.draw_terminal_shell()

        self.metric_total = "0"
        self.metric_active = "0"
        self.metric_next = "-"
        self.metric_total_id = self.add_fitted_text((101, 394, 185, 432), self.metric_total, 29, True, TEXT, center=True)
        self.metric_total_label_id = self.add_fitted_text((186, 394, 300, 432), "总提醒数", 16, True, TEXT, center=True)
        self.metric_active_id = self.add_fitted_text((101, 480, 185, 518), self.metric_active, 29, True, TEXT, center=True)
        self.metric_active_label_id = self.add_fitted_text((186, 480, 300, 518), "运行中", 16, True, TEXT, center=True)
        self.metric_next_id = self.add_fitted_text((101, 566, 185, 604), self.metric_next, 27, True, TEXT, center=True)
        self.metric_next_label_id = self.add_fitted_text((186, 566, 300, 604), "最近提醒", 16, True, TEXT, center=True)

        ttk.Button(self, text="+ 新增提醒", command=self.add_timer, style="Accent.TButton").place(x=362, y=604, width=118, height=36)

        columns = ("title", "interval", "progress", "remaining", "status")
        self.tree = ttk.Treeview(self, columns=columns, show="headings", height=7, selectmode="browse")
        self.tree.heading("title", text="提醒")
        self.tree.heading("interval", text="流程")
        self.tree.heading("progress", text="进度")
        self.tree.heading("remaining", text="剩余")
        self.tree.heading("status", text="状态")

        self.tree.column("title", width=188, minwidth=160, anchor="center")
        self.tree.column("interval", width=252, minwidth=220, anchor="center")
        self.tree.column("progress", width=88, minwidth=78, anchor="center")
        self.tree.column("remaining", width=94, minwidth=84, anchor="center")
        self.tree.column("status", width=80, minwidth=72, anchor="center")

        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.place(x=378, y=222, width=463, height=362)
        scrollbar.place(x=841, y=222, width=16, height=362)

        ttk.Button(self, text="暂停/继续", command=self.toggle_selected, style="Ghost.TButton").place(x=492, y=604, width=100, height=36)
        ttk.Button(self, text="重置", command=self.reset_selected, style="Ghost.TButton").place(x=600, y=604, width=80, height=36)
        ttk.Button(self, text="编辑", command=self.edit_selected, style="Ghost.TButton").place(x=688, y=604, width=80, height=36)
        ttk.Button(self, text="删除", command=self.delete_selected, style="Danger.TButton").place(x=776, y=604, width=80, height=36)

        self.status_var = tk.StringVar(value=f"数据保存到 {DATA_FILE}")

        self.tree.bind("<Double-1>", lambda _event: self.edit_selected())
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self.update_preview())

    def draw_terminal_shell(self):
        c = self.canvas
        for x in range(0, 1281, 36):
            c.create_line(x, 0, x, 768, fill="#2f353a")
        for y in range(0, 769, 36):
            c.create_line(0, y, 1280, y, fill="#2f353a")

        self.slanted_panel(35, 32, 1245, 736, "#181b1f", "#6a7378", 29)
        c.create_rectangle(35, 32, 1245, 84, fill=PANEL, outline=PANEL)
        c.create_rectangle(35, 83, 1245, 90, fill=ACCENT, outline=ACCENT)
        c.create_text(64, 66, text="TRACE / LOOP TIMER", anchor="w", fill=TEXT, font=("Segoe UI", 29, "bold"))
        c.create_text(67, 110, text="多段 Recurring reminder · 行动记录终端", anchor="w", fill="#8e9698", font=("Segoe UI", 14))
        c.create_text(976, 68, text="MODULE 02", anchor="w", fill=TEXT, font=("Segoe UI", 18, "bold"))
        c.create_text(1132, 68, text="ACTIVE", anchor="w", fill=ACCENT, font=("Segoe UI", 14, "bold"))
        c.create_rectangle(1179, 54, 1215, 76, fill=TEXT, outline=TEXT)
        c.create_line(1184, 59, 1210, 71, fill=ACCENT, width=2)
        c.create_line(1210, 59, 1184, 71, fill=ACCENT, width=2)

        self.slanted_panel(54, 126, 328, 686, "#22262b", "#6a7378", 22)
        c.create_text(82, 162, text="TASK FILE", anchor="w", fill=PANEL, font=("Segoe UI", 20, "bold"))
        c.create_text(82, 199, text="当前任务档案", anchor="w", fill="#949b9e", font=("Segoe UI", 13))
        c.create_rectangle(82, 216, 302, 347, fill="#111418", outline="#667075", width=2)
        self.focus_title_id = self.add_fitted_text((104, 250, 300, 302), "FOCUS", 44, True, ACCENT, center=True)
        self.focus_label_id = self.add_fitted_text((104, 308, 300, 346), "REST", 22, True, "#4cbfbb", center=True)
        for y in (376, 462, 548):
            c.create_rectangle(82, y, 302, y + 70, fill=PANEL, outline="#7d8588", width=2)
            c.create_rectangle(82, y + 62, 302, y + 70, fill=ACCENT, outline=ACCENT)

        self.slanted_panel(352, 126, 880, 686, PANEL, "#7d8588", 22)
        c.create_text(378, 166, text="MISSION QUEUE", anchor="w", fill=TEXT, font=("Segoe UI", 21, "bold"))
        c.create_text(378, 208, text="提醒列表", anchor="w", fill=TEXT, font=("Segoe UI", 24, "bold"))
        c.create_text(672, 210, text="双击编辑", anchor="w", fill=MUTED, font=("Segoe UI", 14))

        self.slanted_panel(898, 126, 1208, 686, "#22262b", "#6a7378", 22)
        c.create_text(922, 166, text="ALERT", anchor="w", fill=PANEL, font=("Segoe UI", 22, "bold"))
        c.create_text(922, 208, text="中央提醒弹窗", anchor="w", fill="#949b9e", font=("Segoe UI", 14))
        c.create_rectangle(930, 266, 1176, 408, fill=PANEL, outline=ACCENT, width=3)
        c.create_rectangle(930, 266, 1176, 303, fill="#1c2025", outline="#1c2025")
        self.add_fitted_text((947, 269, 1162, 300), "SEGMENT END", 15, True, ACCENT, center=True)
        self.preview_title_id = self.add_fitted_text((948, 318, 1160, 354), "当前选中：-", 16, True, TEXT, center=True)
        self.preview_remaining_id = self.add_fitted_text((948, 362, 1160, 392), "剩余时间 -", 15, False, "#4d5357", center=True)
        c.create_rectangle(930, 446, 1176, 520, fill="#15181c", outline="#4cbfbb", width=2)
        self.add_fitted_text((948, 456, 1160, 480), "铃声文件", 13, False, MUTED, center=True)
        self.preview_sound_id = self.add_fitted_text((948, 486, 1160, 512), "-", 15, True, PANEL, center=True)
        c.create_rectangle(930, 556, 1176, 614, fill=PANEL, outline="#7d8588", width=2)
        self.add_fitted_text((948, 564, 1160, 586), "当前轮次 / 总轮次", 16, True, TEXT, center=True)
        self.preview_rounds_id = self.add_fitted_text((948, 590, 1160, 610), "- / -", 14, True, TEXT, center=True)

    def slanted_panel(self, x1, y1, x2, y2, fill, outline, cut):
        points = (x1 + cut, y1, x2, y1, x2, y2 - cut, x2 - cut, y2, x1, y2, x1, y1 + cut)
        self.canvas.create_polygon(points, fill=fill, outline=outline, width=2)

    def make_canvas_text(self, x, y, text, size, bold, fill):
        self.canvas.create_text(x, y, text=text, anchor="w", fill=fill, font=("Segoe UI", size, "bold" if bold else "normal"))

    def make_canvas_label(self, x, y, var, size, bold, fill, bg):
        label = tk.Label(self, textvariable=var, bg=bg, fg=fill, font=("Segoe UI", size, "bold" if bold else "normal"), anchor="w")
        label.place(x=x, y=y, width=84, height=38)
        return label

    def add_fitted_text(self, box, text, max_size, bold, fill, center=False):
        x1, y1, x2, y2 = box
        x = (x1 + x2) // 2 if center else x1
        y = (y1 + y2) // 2 if center else y1
        anchor = "center" if center else "nw"
        item = self.canvas.create_text(x, y, text=text, anchor=anchor, fill=fill)
        self.set_fitted_text(item, box, text, max_size, bold)
        return item

    def set_fitted_text(self, item, box, text, max_size, bold=False):
        x1, y1, x2, y2 = box
        max_width = max(12, x2 - x1 - 8)
        max_height = max(12, y2 - y1 - 4)
        weight = "bold" if bold else "normal"
        size = max_size
        while size > 8:
            font = tkfont.Font(family="Segoe UI", size=size, weight=weight)
            if font.measure(text) <= max_width and font.metrics("linespace") <= max_height:
                break
            size -= 1
        self.canvas.itemconfigure(item, text=text, font=("Segoe UI", size, weight))

    def apply_window_icon(self, window):
        if os.path.exists(ICON_PNG_PATH):
            try:
                self._icon_photo = tk.PhotoImage(file=ICON_PNG_PATH)
                window.iconphoto(True, self._icon_photo)
            except tk.TclError:
                pass
        if os.path.exists(ICON_PATH):
            try:
                window.iconbitmap(ICON_PATH)
            except tk.TclError:
                pass

    def set_windows_app_id(self):
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("codex.reminder.loop.timer")
        except Exception:
            pass

    def metric_block(self, parent, column, label, var):
        block = ttk.Frame(parent, style="Panel.TFrame", padding=(10, 2))
        block.grid(row=0, column=column, sticky="ew")
        ttk.Label(block, textvariable=var, style="MetricValue.TLabel").pack(anchor="w")
        ttk.Label(block, text=label, style="MetricLabel.TLabel").pack(anchor="w", pady=(3, 0))

    def center_window(self):
        self.update_idletasks()
        width = self.winfo_width()
        height = self.winfo_height()
        x = (self.winfo_screenwidth() - width) // 2
        y = (self.winfo_screenheight() - height) // 2
        self.geometry(f"+{x}+{y}")

    def load_timers(self):
        if not os.path.exists(DATA_PATH):
            self.timers = []
            return
        try:
            with open(DATA_PATH, "r", encoding="utf-8") as file:
                data = json.load(file)
            self.timers = [ReminderTimer.from_dict(item) for item in data if isinstance(item, dict)]
        except (OSError, json.JSONDecodeError) as exc:
            messagebox.showwarning(APP_TITLE, f"读取 {DATA_FILE} 失败，将从空列表开始。\n\n{exc}")
            self.timers = []

    def save_timers(self):
        data = [timer.to_dict() for timer in self.timers]
        with open(DATA_PATH, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)

    def selected_timer(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showinfo(APP_TITLE, "请先选择一个提醒。")
            return None
        timer_id = selection[0]
        return next((timer for timer in self.timers if timer.id == timer_id), None)

    def add_timer(self):
        dialog = TimerDialog(self)
        self.wait_window(dialog)
        if dialog.result:
            self.timers.append(dialog.result)
            self.save_timers()
            self.refresh_list(select_id=dialog.result.id)

    def edit_selected(self):
        timer = self.selected_timer()
        if not timer:
            return
        dialog = TimerDialog(self, timer)
        self.wait_window(dialog)
        if dialog.result:
            self.save_timers()
            self.refresh_list(select_id=timer.id)

    def toggle_selected(self):
        timer = self.selected_timer()
        if not timer:
            return
        timer.enabled = not timer.enabled
        if timer.enabled:
            if timer.done_count >= timer.repeat_count:
                timer.done_count = 0
                timer.segment_index = 0
            timer.schedule_from_now()
        else:
            timer.next_time = None
        self.save_timers()
        self.refresh_list(select_id=timer.id)

    def reset_selected(self):
        timer = self.selected_timer()
        if not timer:
            return
        timer.reset()
        self.save_timers()
        self.refresh_list(select_id=timer.id)

    def delete_selected(self):
        timer = self.selected_timer()
        if not timer:
            return
        if not messagebox.askyesno(APP_TITLE, f"删除“{timer.title}”？"):
            return
        self.timers = [item for item in self.timers if item.id != timer.id]
        self.save_timers()
        self.refresh_list()

    def tick(self):
        changed = False
        for timer in self.timers:
            if timer.is_due() and timer.id not in self.notifying:
                self.notifying.add(timer.id)
                self.show_notification(timer)
                timer.finish_one_round()
                self.notifying.discard(timer.id)
                changed = True
        if changed:
            self.save_timers()
        self.refresh_list()
        self.after(TICK_MS, self.tick)

    def refresh_list(self, select_id=None):
        current_selection = select_id
        if current_selection is None and self.tree.selection():
            current_selection = self.tree.selection()[0]

        for item in self.tree.get_children():
            self.tree.delete(item)

        for timer in self.timers:
            remaining = self.format_remaining(timer.remaining_seconds())
            next_time = timer.next_time.strftime("%H:%M:%S") if timer.next_time else "-"
            status = "运行中" if timer.enabled else "已暂停"
            if not timer.enabled and timer.done_count >= timer.repeat_count:
                status = "已完成"
            current = timer.current_segment()
            note_suffix = f" · {timer.note}" if timer.note else ""
            self.tree.insert(
                "",
                "end",
                iid=timer.id,
                values=(
                    fit_cell(f"{timer.title} · 当前：{current['name']}{note_suffix}", 18),
                    fit_cell(timer.segment_summary(), 20),
                    f"{timer.done_count}/{timer.repeat_count}",
                    remaining,
                    status,
                ),
            )

            if timer.enabled:
                self.tree.item(timer.id, tags=("active",))
            elif timer.done_count >= timer.repeat_count:
                self.tree.item(timer.id, tags=("done",))
            else:
                self.tree.item(timer.id, tags=("paused",))

        if current_selection and self.tree.exists(current_selection):
            self.tree.selection_set(current_selection)

        active = sum(1 for timer in self.timers if timer.enabled)
        self.status_var.set(f"{len(self.timers)} 个提醒，{active} 个运行中")
        self.metric_total = str(len(self.timers))
        self.metric_active = str(active)
        upcoming = [timer.next_time for timer in self.timers if timer.next_time]
        self.metric_next = min(upcoming).strftime("%H:%M") if upcoming else "-"
        self.set_fitted_text(self.metric_total_id, (101, 394, 185, 432), self.metric_total, 29, True)
        self.set_fitted_text(self.metric_active_id, (101, 480, 185, 518), self.metric_active, 29, True)
        self.set_fitted_text(self.metric_next_id, (101, 566, 185, 604), self.metric_next, 27, True)

        self.tree.tag_configure("active", background=PANEL)
        self.tree.tag_configure("paused", background="#f4eee3")
        self.tree.tag_configure("done", background="#eef2ed")
        self.update_focus_status()
        self.update_preview()

    def update_focus_status(self):
        active_timers = [timer for timer in self.timers if timer.enabled]
        if not active_timers:
            self.set_fitted_text(self.focus_label_id, (104, 308, 300, 346), "REST", 22, True)
            return

        def sort_key(timer):
            return timer.next_time or datetime.max

        timer = min(active_timers, key=sort_key)
        current = timer.current_segment()
        task_name = str(current.get("name") or timer.title or "REST").strip() or "REST"
        self.set_fitted_text(self.focus_label_id, (104, 308, 300, 346), task_name, 22, True)

    def update_preview(self):
        selection = self.tree.selection()
        timer = None
        if selection:
            timer_id = selection[0]
            timer = next((item for item in self.timers if item.id == timer_id), None)
        if not timer:
            self.set_fitted_text(self.preview_title_id, (948, 318, 1160, 354), "当前选中：-", 16, True)
            self.set_fitted_text(self.preview_remaining_id, (948, 362, 1160, 392), "剩余时间 -", 15, False)
            self.set_fitted_text(self.preview_sound_id, (948, 486, 1160, 512), "-", 15, True)
            self.set_fitted_text(self.preview_rounds_id, (948, 590, 1160, 610), "- / -", 14, True)
            return

        current = timer.current_segment()
        remaining = self.format_remaining(timer.remaining_seconds())
        sound_name = os.path.basename(timer.sound_path) if timer.sound_path else "-"
        current_round = min(timer.done_count + 1, timer.repeat_count)
        self.set_fitted_text(self.preview_title_id, (948, 318, 1160, 354), f"当前选中：{timer.title} · {current['name']}", 16, True)
        self.set_fitted_text(self.preview_remaining_id, (948, 362, 1160, 392), f"剩余时间 {remaining}", 15, False)
        self.set_fitted_text(self.preview_sound_id, (948, 486, 1160, 512), sound_name, 15, True)
        self.set_fitted_text(self.preview_rounds_id, (948, 590, 1160, 610), f"{current_round} / {timer.repeat_count}", 14, True)

    def format_remaining(self, seconds):
        if seconds is None:
            return "-"
        minutes, sec = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)
        if hours:
            return f"{hours:02d}:{minutes:02d}:{sec:02d}"
        return f"{minutes:02d}:{sec:02d}"

    def play_sound(self, timer):
        sound_path = timer.sound_path.strip() if timer.sound_path else ""
        if sound_path and os.path.exists(sound_path):
            if winsound and sound_path.lower().endswith(".wav"):
                try:
                    winsound.PlaySound(sound_path, winsound.SND_FILENAME | winsound.SND_ASYNC)
                    return "winsound"
                except RuntimeError:
                    pass
            if self.play_mci(sound_path):
                return "mci"
        if winsound:
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
        return ""

    def stop_sound(self, mode):
        if mode == "winsound" and winsound:
            winsound.PlaySound(None, winsound.SND_PURGE)
        elif mode == "mci":
            ctypes.windll.winmm.mciSendStringW("stop reminder_sound", None, 0, None)
            ctypes.windll.winmm.mciSendStringW("close reminder_sound", None, 0, None)

    def play_mci(self, sound_path):
        command_open = f'open "{sound_path}" alias reminder_sound'
        command_play = "play reminder_sound"
        ctypes.windll.winmm.mciSendStringW("close reminder_sound", None, 0, None)
        if ctypes.windll.winmm.mciSendStringW(command_open, None, 0, None) != 0:
            return False
        if ctypes.windll.winmm.mciSendStringW(command_play, None, 0, None) != 0:
            ctypes.windll.winmm.mciSendStringW("close reminder_sound", None, 0, None)
            return False
        return True

    def show_notification(self, timer):
        sound_mode = self.play_sound(timer)

        segment = timer.current_segment()
        popup = tk.Toplevel(self)
        popup.title("提醒")
        popup.resizable(False, False)
        popup.attributes("-topmost", True)
        popup.configure(bg=BG)
        self.apply_window_icon(popup)

        frame = ttk.Frame(popup, padding=24, style="Dialog.TFrame")
        frame.grid(row=0, column=0, sticky="nsew")

        ttk.Label(frame, text="SEGMENT END", style="DialogHint.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(frame, text=f"{timer.title}：{segment['name']}结束", style="DialogTitle.TLabel").grid(row=1, column=0, sticky="w", pady=(2, 0))
        message = timer.note or "时间到了。"
        ttk.Label(frame, text=message, wraplength=360, justify="left", style="PanelSub.TLabel").grid(
            row=2,
            column=0,
            sticky="w",
            pady=(10, 16),
        )

        if timer.segment_index >= len(timer.segments) - 1:
            progress = f"本段完成后：第 {timer.done_count + 1}/{timer.repeat_count} 轮完成"
        else:
            next_segment = timer.segments[timer.segment_index + 1]
            progress = f"下一段：{next_segment['name']} {next_segment['minutes']} 分钟"
        ttk.Label(frame, text=progress, style="Form.TLabel").grid(row=3, column=0, sticky="w", pady=(0, 16))
        ttk.Button(
            frame,
            text="知道了",
            command=lambda: self.close_notification(popup, sound_mode),
            style="Accent.TButton",
        ).grid(row=4, column=0, sticky="e")

        popup.update_idletasks()
        width = popup.winfo_width()
        height = popup.winfo_height()
        screen_width = popup.winfo_screenwidth()
        screen_height = popup.winfo_screenheight()
        x = (screen_width - width) // 2
        y = (screen_height - height) // 2
        popup.geometry(f"+{x}+{y}")
        popup.lift()
        popup.focus_force()
        popup.protocol("WM_DELETE_WINDOW", lambda: self.close_notification(popup, sound_mode))

    def close_notification(self, popup, sound_mode):
        self.stop_sound(sound_mode)
        popup.destroy()


if __name__ == "__main__":
    app = ReminderApp()
    app.mainloop()

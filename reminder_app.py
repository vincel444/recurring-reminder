import ctypes
import math
import os
import sys
import tkinter as tk
import tkinter.font as tkfont
from collections import deque
from tkinter import filedialog, messagebox, ttk

from timer_core import (
    ReminderTimer,
    checked_number,
    latest_active,
    load_timers,
    now,
    parse_segments,
    save_timers,
)

try:
    import winsound
except ImportError:
    winsound = None


APP_TITLE = "Recurring reminder"
DATA_FILE = "timers.json"
TICK_MS = 1000

BG = "#101315"
SURFACE = "#1c2226"
SECONDARY = "#b1bdc1"
LINE = "#d6ddda"
PANEL = "#f6f8f6"
TEXT = "#181e22"
MUTED = "#586366"
ACCENT = "#ffab32"
TEAL = "#62dfcf"
BORDER = "#364046"
DANGER = "#b3392c"
FONT = "Microsoft YaHei UI"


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


def center(window, parent=None):
    window.update_idletasks()
    w, h = window.winfo_reqwidth(), window.winfo_reqheight()
    sw, sh = window.winfo_screenwidth(), window.winfo_screenheight()
    x, y = (sw - w) // 2, (sh - h) // 2
    if parent:
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
    window.geometry(f"+{max(0, min(x, sw - w))}+{max(0, min(y, sh - h - 64))}")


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

        compact = self.winfo_screenheight() < 800
        frame = ttk.Frame(self, padding=12 if compact else 24, style="Dialog.TFrame")
        frame.grid(row=0, column=0, sticky="nsew")
        frame.columnconfigure((0, 1), weight=1)

        ttk.Label(
            frame,
            text="编辑提醒" if timer else "新增提醒",
            image=parent.icons["timer"],
            compound="left",
            style="DialogTitle.TLabel",
        ).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(frame, text="EDIT TIMER" if timer else "NEW TIMER", style="DialogHint.TLabel").grid(
            row=0, column=1, sticky="e"
        )
        tk.Frame(frame, height=1, bg=LINE).grid(row=1, column=0, columnspan=2, sticky="ew", pady=(12, 16))

        ttk.Label(frame, text="标题", style="Form.TLabel").grid(row=2, column=0, sticky="w")
        title_entry = ttk.Entry(frame, textvariable=self.title_var, width=44, style="Modern.TEntry")
        title_entry.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(6, 14))

        ttk.Label(frame, text="单段间隔（分钟）", style="Form.TLabel").grid(row=4, column=0, sticky="w")
        ttk.Label(frame, text="完整流程循环次数", style="Form.TLabel").grid(
            row=4, column=1, sticky="w", padx=(14, 0)
        )

        self.interval_spin = ttk.Spinbox(frame, from_=0, to=1440, textvariable=self.interval_var, width=14)
        self.interval_spin.grid(row=5, column=0, sticky="ew", pady=(6, 14))

        repeat_spin = ttk.Spinbox(frame, from_=1, to=999, textvariable=self.repeat_var, width=14)
        repeat_spin.grid(row=5, column=1, sticky="ew", padx=(14, 0), pady=(6, 14))

        ttk.Label(frame, text="多段流程", style="Form.TLabel").grid(
            row=6,
            column=0,
            columnspan=2,
            sticky="w",
        )
        ttk.Label(frame, text="每行一段，例  学习,40", style="DialogHint.TLabel").grid(
            row=6, column=1, sticky="e"
        )
        self.segments_text = self.text_box(frame, height=2 if compact else 4)
        self.segments_text.grid(row=7, column=0, columnspan=2, sticky="ew", pady=(6, 14))
        segments = timer.segments if timer else []
        if len(segments) == 1 and segments[0]["name"] == timer.title:
            segments = []
        self.segments_text.bind("<<Modified>>", self.sync_mode)
        if segments:
            self.segments_text.insert(
                "1.0", "\n".join(f"{item['name']},{item['minutes']}" for item in segments)
            )

        ttk.Label(frame, text="备注", style="Form.TLabel").grid(row=8, column=0, sticky="w")
        self.note_text = self.text_box(frame, height=2 if compact else 3)
        self.note_text.grid(row=9, column=0, columnspan=2, sticky="ew", pady=(6, 20))
        if timer:
            self.note_text.insert("1.0", timer.note)

        ttk.Label(frame, text="铃声文件", style="Form.TLabel").grid(row=10, column=0, sticky="w")
        ttk.Label(frame, text="WAV  /  MP3  /  WMA", style="DialogHint.TLabel").grid(
            row=10, column=1, sticky="e"
        )
        sound_row = ttk.Frame(frame, style="Dialog.TFrame")
        sound_row.grid(row=11, column=0, columnspan=2, sticky="ew", pady=(6, 16))
        sound_row.columnconfigure(0, weight=1)
        sound_entry = ttk.Entry(sound_row, textvariable=self.sound_var, style="Modern.TEntry")
        sound_entry.grid(row=0, column=0, sticky="ew")
        ttk.Button(
            sound_row,
            text="选择文件",
            image=parent.icons["folder-open"],
            compound="left",
            command=self.pick_sound,
            style="Ghost.TButton",
        ).grid(row=0, column=1, padx=(10, 0))
        ttk.Button(
            sound_row,
            text="清除",
            image=parent.icons["x"],
            compound="left",
            command=self.clear_sound,
            style="Ghost.TButton",
        ).grid(row=0, column=2, padx=(8, 0))

        button_row = ttk.Frame(frame, style="Dialog.TFrame")
        button_row.grid(row=12, column=0, columnspan=2, sticky="e")
        ttk.Button(button_row, text="取消", command=self.destroy, style="Ghost.TButton").grid(
            row=0, column=0, padx=(0, 10)
        )
        ttk.Button(
            button_row,
            text="保存",
            image=parent.icons["check"],
            compound="left",
            command=self.save,
            style="Accent.TButton",
        ).grid(row=0, column=1)

        title_entry.focus_set()
        self.bind("<Escape>", lambda _event: self.destroy())
        self.bind("<Control-Return>", lambda _event: self.save())
        self.transient(parent)
        self.grab_set()
        center(self, parent)

    def sync_mode(self, _event):
        if self.segments_text.edit_modified():
            segmented = bool(self.segments_text.get("1.0", "end").strip())
            self.interval_spin.configure(state="disabled" if segmented else "normal")
            self.segments_text.edit_modified(False)

    def text_box(self, parent, height):
        return tk.Text(
            parent,
            width=44,
            height=height,
            wrap="word",
            relief="flat",
            bg="white",
            fg=TEXT,
            insertbackground=TEXT,
            highlightthickness=1,
            highlightbackground="#bbc4c5",
            highlightcolor=ACCENT,
            padx=10,
            pady=8,
            font=(FONT, -14),
        )

    def save(self):
        title = self.title_var.get().strip() or "未命名提醒"
        raw = self.segments_text.get("1.0", "end")
        try:
            interval = 0 if raw.strip() else checked_number(self.interval_var.get(), "间隔", 0, 1440)
            repeat = checked_number(self.repeat_var.get(), "轮次", 1, 999)
            segments = parse_segments(raw, title, interval)
        except ValueError as exc:
            messagebox.showwarning("检查提醒设置", str(exc), parent=self)
            return
        note = self.note_text.get("1.0", "end").strip()
        sound_path = self.sound_var.get().strip()
        if self.timer:
            self.timer.edit(title, note, segments, repeat, sound_path)
            self.result = self.timer
        else:
            self.result = ReminderTimer(title, note, interval, repeat, segments, sound_path)
            self.result.reset()
        self.destroy()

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
    def __init__(self, data_path=DATA_PATH):
        super().__init__()
        self.withdraw()
        self.data_path = data_path
        self.title(APP_TITLE)
        self.set_windows_app_id()
        self.apply_window_icon(self)
        self.configure(bg=BG)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        width, height = min(1280, sw - 32), min(760, sh - 98)
        self.minsize(900, 530)
        self.geometry(f"{width}x{height}+{max(0, (sw-width)//2)}+{max(0, (sh-height-48)//2)}")
        self.pending = deque()
        self.popup = None
        self.sound_mode = ""
        self.unsaved = self.read_only = False
        self.fonts = {}
        self.rows = {}
        self.selected = None
        self.tick_id = self.layout_id = None
        icon_dir = resource_path(os.path.join("assets", "ui"))
        self.icons = {
            name[:-4]: tk.PhotoImage(file=os.path.join(icon_dir, name))
            for name in os.listdir(icon_dir)
            if name.endswith(".png")
        }
        self.setup_style()
        self.create_widgets()
        try:
            self.timers = load_timers(data_path)
        except (OSError, ValueError, TypeError, OverflowError) as exc:
            self.timers = []
            self.read_only = True
            messagebox.showerror(APP_TITLE, f"无法读取 {data_path}。为保护原文件，已禁止保存。\n\n{exc}")
        self.layout(width, height)
        self.refresh_list()
        self.protocol("WM_DELETE_WINDOW", self.close_app)
        self.deiconify()

    def setup_style(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(".", font=(FONT, -14))
        for name, size, color, weight in [
            ("DialogTitle", 21, TEXT, "bold"),
            ("DialogHint", 13, MUTED, "normal"),
            ("Form", 14, TEXT, "bold"),
            ("PanelSub", 15, TEXT, "normal"),
        ]:
            style.configure(name + ".TLabel", font=(FONT, -size, weight), background=PANEL, foreground=color)
        style.configure("Dialog.TFrame", background=PANEL)
        style.configure("Modern.TEntry", padding=6, bordercolor="#bbc4c5", fieldbackground="white")
        style.configure(
            "Vertical.TScrollbar", background="#afbcbb", troughcolor="#e5eae7", borderwidth=0, arrowsize=11
        )
        style.layout(
            "Vertical.TScrollbar",
            [
                (
                    "Vertical.Scrollbar.trough",
                    {
                        "sticky": "ns",
                        "children": [("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})],
                    },
                )
            ],
        )
        style.configure("TSpinbox", padding=5, bordercolor="#bbc4c5", arrowsize=14)
        for key in ("TSpinbox", "Modern.TEntry"):
            style.map(
                key,
                bordercolor=[("focus", ACCENT)],
                lightcolor=[("focus", ACCENT)],
                darkcolor=[("focus", ACCENT)],
            )
        for name, bg, hover, fg in [
            ("Accent", ACCENT, "#ffbc59", TEXT),
            ("Ghost", "#dfe4e1", "#cdd5d2", TEXT),
            ("Danger", "#f6e2dc", "#fad1c6", DANGER),
        ]:
            key = name + ".TButton"
            style.configure(
                key,
                font=(FONT, -14, "bold"),
                background=bg,
                foreground=fg,
                borderwidth=0,
                padding=(4, 7),
                anchor="center",
                relief="flat",
            )
            style.map(
                key,
                background=[("disabled", "#e5e8e5"), ("active", hover)],
                foreground=[("disabled", "#919997")],
            )
        self.row_height = 50
        self.row_font = tkfont.Font(family=FONT, size=-14)
        style.configure(
            "Treeview",
            background=PANEL,
            fieldbackground=PANEL,
            foreground=TEXT,
            rowheight=self.row_height,
            bordercolor=PANEL,
            lightcolor=PANEL,
            darkcolor=PANEL,
            borderwidth=0,
            font=self.row_font,
        )
        style.configure(
            "Treeview.Heading",
            background="#e6ebe9",
            foreground=MUTED,
            padding=(0, 9),
            relief="flat",
            borderwidth=0,
            font=(FONT, -13, "bold"),
        )
        style.map("Treeview.Heading", background=[("active", "#e6ebe9")])
        style.map("Treeview", background=[("selected", "#ffe3b5")], foreground=[("selected", TEXT)])

    def create_widgets(self):
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0)
        self.canvas.place(relwidth=1, relheight=1)
        self.canvas.bind("<Configure>", self.resize)
        self.empty = tk.Canvas(self, bg=PANEL, highlightthickness=0)
        self.empty.bind("<Configure>", self.draw_empty)
        self.columns = ("title", "segment", "round", "remaining", "status")
        self.tree = ttk.Treeview(self, columns=self.columns, show="headings", selectmode="browse")
        for name, label in zip(self.columns, ("任务", "当前分段", "轮次", "剩余时间", "状态")):
            self.tree.heading(name, text=label)
            self.tree.column(name, stretch=False, minwidth=1, anchor="center")
        self.tree.tag_configure("stripe", background="#edf1ef")
        self.tree.tag_configure("paused", foreground="#806033")
        self.tree.tag_configure("done", foreground="#607576")
        self.scroll = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=self.scroll.set)
        self.tree.bind("<<TreeviewSelect>>", self.select)
        self.tree.bind("<Double-1>", lambda e: self.edit_selected() if self.tree.identify_row(e.y) else None)
        self.tree.bind("<Return>", lambda e: self.edit_selected())
        self.buttons = []
        self.button_icons = ["plus", "pause", "rotate-ccw", "pencil", "trash-2"]
        for label, action, kind in [
            ("新增提醒", self.add_timer, "Accent"),
            ("暂停", self.toggle_selected, "Ghost"),
            ("重置", self.reset_selected, "Ghost"),
            ("编辑", self.edit_selected, "Ghost"),
            ("删除", self.delete_selected, "Danger"),
        ]:
            self.buttons.append(
                ttk.Button(self, text=label, compound="left", command=action, style=kind + ".TButton")
            )

    def resize(self, event):
        if self.layout_id:
            self.after_cancel(self.layout_id)
        self.layout_id = self.after(45, self.layout, event.width, event.height)

    def font(self, size, bold=False, mono=False):
        key = size, bold, mono
        if key not in self.fonts:
            self.fonts[key] = tkfont.Font(
                family="Consolas" if mono else FONT, size=-size, weight="bold" if bold else "normal"
            )
        return self.fonts[key]

    @staticmethod
    def clipped(text, font, width):
        text = str(text).replace("\n", " ")
        if font.measure(text) <= width:
            return text
        lo, hi = 0, len(text)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if font.measure(text[:mid] + "…") > width:
                hi = mid - 1
            else:
                lo = mid
        return text[:lo] + "…"

    def label(self, x, y, text, size, color, bold=False, mono=False):
        return self.canvas.create_text(x, y, text=text, font=self.font(size, bold, mono), fill=color)

    def field(self, key, x, y, width, size, color, mono=False):
        item = self.label(x, y, "", size, color, True, mono)
        self.fields[key] = item, width, size, mono

    def display(self, key, value):
        item, width, size, mono = self.fields[key]
        text = str(value)
        while size > 12 and self.font(size, True, mono).measure(text) > width:
            size -= 1
        font = self.font(size, True, mono)
        self.canvas.itemconfigure(item, text=self.clipped(text, font, width), font=font)

    def layout(self, width, height):
        if self.layout_id:
            self.after_cancel(self.layout_id)
        self.layout_id = None
        if getattr(self, "dimensions", None) == (width, height):
            return
        self.dimensions = width, height
        c = self.canvas
        c.delete("all")
        self.fields = {}
        small = width < 1080
        compact = height < 640
        margin, gap = (12, 10) if small else (22, 16)
        side = min(310, (width - 2 * (margin + gap) - 478) // 2, int(width * 0.214))
        left = margin + side + gap
        right = width - left
        top, bottom = (77 if compact else 99), height - margin
        mid, x1 = width // 2, margin + side // 2
        x2 = width - x1
        inset = 14 if small else 20
        usable = side - 2 * inset
        body = top + (65 if compact else 80)
        end = bottom - inset
        space = end - body
        # Header and panel seams share the same grid.
        for x in range(0, width, 36):
            c.create_line(x, 0, x, height, fill="#1c2125")
        for y in range(0, height, 36):
            c.create_line(0, y, width, y, fill="#1c2125")
        y = (top - gap) // 2
        c.create_rectangle(0, 0, width, top - gap, fill=BG, outline="")
        c.create_line(margin, top - gap, width - margin, top - gap, fill=BORDER)
        c.create_line(margin, top - gap, margin + side, top - gap, fill=ACCENT, width=2)
        for i in range(3):
            x = margin + 3 + 12 * i
            c.create_polygon(x, y + 15, x + 11, y - 15, x + 20, y - 15, x + 9, y + 15, fill=ACCENT)

        def heading(x, text, color, size, mono=False):
            return c.create_text(x, y, text=text, fill=color, anchor="w", font=self.font(size, True, mono))

        heading(margin + 62, "TRACE", PANEL, 26)
        heading(margin + 160, "/", ACCENT, 22, True)
        heading(margin + 186, "LOOP TIMER", PANEL, 25)
        c.create_line(margin + 368, y - 10, margin + 368, y + 10, fill=BORDER)
        heading(margin + 387, APP_TITLE, SECONDARY, 14)
        self.indicator = c.create_oval(
            width - margin - 210, y - 4, width - margin - 202, y + 4, outline="", fill=TEAL
        )
        self.field("online", width - margin - 151, y, 90, 15, TEAL, True)
        for i, bar in enumerate("1021003012100131010012"):
            x = width - margin - 85 + i * 4
            if bar != "0":
                c.create_rectangle(x, y - 10, x + int(bar), y + 10, fill="#788489", outline="")

        for x, w, icon, title, sub, light in [
            (margin, side, "scan-line", "任务档案", "TASK FILE", False),
            (left, right - left, "list-checks", "提醒列表", "MISSION QUEUE", True),
            (right + gap, side, "timer", "选中任务", "TIMER", False),
        ]:
            c.create_polygon(
                x,
                top,
                x + w - 15,
                top,
                x + w,
                top + 15,
                x + w,
                bottom,
                x,
                bottom,
                fill=PANEL if light else SURFACE,
                outline="" if light else BORDER,
            )
            c.create_image(x + inset + 10, top + (30 if compact else 35), image=self.icons[icon])
            c.create_text(
                x + inset + 31,
                top + (30 if compact else 35),
                anchor="w",
                text=title,
                fill=TEXT if light else PANEL,
                font=self.font(18, True),
            )
            if light or side >= 246:
                c.create_text(
                    x + w - inset,
                    top + (30 if compact else 35),
                    anchor="e",
                    text=sub,
                    font=self.font(13, True, True),
                    fill=MUTED if light else SECONDARY,
                )
            c.create_line(x + inset, body - 8, x + w - inset, body - 8, fill=LINE if light else BORDER)

        # A small signal trace distinguishes the live focus from the selected timer.
        a, b = margin + inset, margin + side - inset
        focus_h = int(space * 0.45)
        y0, y1 = body + 10, body + focus_h
        c.create_rectangle(a, y0, b, y1, fill="#111619", outline="")
        for x, dx in [(a, 1), (b, -1)]:
            for y, dy in [(y0, 1), (y1, -1)]:
                c.create_line(x + dx * 11, y, x, y, x, y + dy * 11, fill="#879398", width=2)
        self.label(x1, y0 + (y1 - y0) * 0.27, "FOCUS", min(40, usable // 4, focus_h // 5), ACCENT, True, True)
        self.field("focus", x1, y0 + (y1 - y0) * 0.54, usable - 14, min(24, focus_h // 8), PANEL)
        self.trace = []
        for i in range(-16, 17):
            x = x1 + i * (usable - 28) / 32
            y = y0 + (y1 - y0) * 0.8
            h = min(22, focus_h * 0.09) * (0.15 + 0.85 * abs(math.cos(i * 1.09)) ** 2) * (1 - abs(i) / 20)
            self.trace.append(c.create_line(x, y - h, x, y + h, width=2, fill=TEAL))
        step = (space - focus_h - 10) / 3
        for i, (key, title, icon) in enumerate(
            [("total", "总提醒数", "layers"), ("active", "运行中", "activity"), ("next", "最近提醒", "bell")]
        ):
            y = y1 + 10 + (i + 0.5) * step
            if i:
                c.create_line(a, y - step / 2, b, y - step / 2, fill=BORDER)
            c.create_image(a + 10, y, image=self.icons[icon])
            c.create_text(a + 28, y, anchor="w", text=title, font=self.font(14), fill=SECONDARY)
            self.field(key, b - (usable - 90) / 2, y, usable - 90, 24, TEAL if i == 1 else PANEL, True)

        self.field("preview", x2, body + space * 0.079, usable, min(23, space // 17), PANEL)
        self.field("segment", x2, body + space * 0.168, usable, 14, TEAL)
        radius = min((side - 2 * inset) // 2 - 4, int(space * 0.205))
        cy = body + space * 0.425
        self.dial = []
        self.dial_state = None
        for i in range(60):
            angle = math.radians(i * 6 - 90)
            dx, dy = math.cos(angle), math.sin(angle)
            inner = radius - (12 if i % 5 == 0 else 6)
            self.dial.append(
                c.create_line(
                    x2 + dx * inner,
                    cy + dy * inner,
                    x2 + dx * radius,
                    cy + dy * radius,
                    width=3 if i % 5 == 0 else 2,
                    fill=BORDER,
                )
            )
        self.field("time", x2, cy - radius * 0.09, 2 * radius - 38, min(52, int(radius * 0.43)), ACCENT, True)
        self.label(x2, cy + radius * 0.28, "剩余时间", 13, SECONDARY)
        for i, (key, title, icon) in enumerate(
            [("progress", "当前轮次 / 总轮次", "repeat-2"), ("sound", "铃声文件", "music-2")]
        ):
            y = body + space * (0.66 + 0.18 * i)
            c.create_line(x2 - usable / 2, y, x2 + usable / 2, y, fill=BORDER)
            c.create_image(
                x2 - self.font(13).measure(title) / 2 - 12, y + space * 0.06, image=self.icons[icon]
            )
            self.label(x2 + 12, y + space * 0.06, title, 13, SECONDARY)
            self.field(key, x2, y + space * 0.132, usable, 21 if i == 0 else 15, PANEL, i == 0)

        avail = right - left - 2 * inset
        table_height = space - (106 if compact else 126)
        self.table_box = (left + inset, body + 6, avail, table_height)
        self.place_table()
        c.create_line(
            left + inset, body + table_height + 10, right - inset, body + table_height + 10, fill=LINE
        )
        self.field("flow", mid, end - (78 if compact else 93), avail - 12, 14, TEXT)
        self.field("note", mid, end - (57 if compact else 68), avail - 12, 13, MUTED)
        unit = (avail - 4 * 6 - 34) // 5
        for i, button in enumerate(self.buttons):
            x = left + inset + i * (unit + 6) + (34 if i else 0)
            w = unit + (34 if not i else 0)
            h = 37 if compact else 44
            button.place(x=x, y=end - h, width=w if i < 4 else right - inset - x, height=h)
        self.rows.clear()
        if hasattr(self, "by_id"):
            self.render()
            self.select()

    def place_table(self):
        x, y, w, h = self.table_box
        if not self.timers:
            self.tree.place_forget()
            self.scroll.place_forget()
            self.empty.place(x=x, y=y, width=w, height=h)
        else:
            self.empty.place_forget()
            if len(self.timers) * self.row_height + 40 > h:
                w -= 13
                self.scroll.place(x=x + w, y=y, width=13, height=h)
            else:
                self.scroll.place_forget()
            self.tree.place(x=x, y=y, width=w, height=h)
        fixed = [70, 88, 66]
        flexible = w - sum(fixed) - 4
        widths = [flexible // 2, flexible - flexible // 2, *fixed]
        if getattr(self, "widths", None) != widths:
            self.rows.clear()
            self.widths = widths
            for key, width in zip(self.columns, widths):
                self.tree.column(key, width=width)

    def draw_empty(self, event):
        c = self.empty
        c.delete("all")
        x, y = event.width // 2, event.height // 2 - 22
        c.create_oval(x - 46, y - 46, x + 46, y + 46, fill="#e5eae8", outline="")
        c.create_image(x, y, image=self.icons["timer-reset"])
        for dx in (-1, 1):
            for dy in (-1, 1):
                a, b = x + dx * 56, y + dy * 40
                c.create_line(a - 4, b, a + 4, b, fill="#94a0a2")
                c.create_line(a, b - 4, a, b + 4, fill="#94a0a2")
        c.create_text(x, y + 74, text="暂无提醒", fill=MUTED, font=self.font(16, True))

    def update_dial(self, timer, remaining):
        duration = timer.interval_minutes * 60 if timer else 0
        count = min(60, math.ceil(60 * (remaining or 0) / duration)) if duration else 0
        color = ACCENT if timer and timer.enabled else SECONDARY
        if self.dial_state == (count, color):
            return
        self.dial_state = (count, color)
        for index, item in enumerate(self.dial):
            self.canvas.itemconfigure(item, fill=color if index < count else "#475157")
        self.canvas.itemconfigure(self.fields["time"][0], fill=color)

    def apply_window_icon(self, window):
        if os.path.exists(ICON_PATH):
            try:
                window.iconbitmap(ICON_PATH)
                return
            except tk.TclError:
                pass
        if os.path.exists(ICON_PNG_PATH):
            window._icon_photo = tk.PhotoImage(file=ICON_PNG_PATH)
            window.iconphoto(True, window._icon_photo)

    def set_windows_app_id(self):
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("codex.reminder.loop.timer")
        except Exception:
            pass

    def persist(self):
        try:
            save_timers(self.data_path, self.timers)
            self.unsaved = False
        except OSError as exc:
            warn = not self.unsaved
            self.unsaved = True
            if warn:
                messagebox.showwarning(APP_TITLE, f"保存失败，当前修改仅在内存中。\n{exc}", parent=self)

    def close_app(self):
        if self.unsaved:
            self.persist()
            if self.unsaved and not messagebox.askyesno(
                APP_TITLE, "仍有未保存的修改，确定退出？", parent=self
            ):
                return
        self.destroy()

    def destroy(self):
        for callback in (self.tick_id, self.layout_id):
            if callback:
                self.after_cancel(callback)
        self.stop_sound(self.sound_mode)
        super().destroy()

    def add_timer(self):
        dialog = TimerDialog(self)
        self.wait_window(dialog)
        if dialog.result:
            self.timers.append(dialog.result)
            self.changed(dialog.result.id)

    def edit_selected(self):
        timer = self.selected
        if not timer:
            return
        dialog = TimerDialog(self, timer)
        self.wait_window(dialog)
        if dialog.result:
            self.changed(timer.id)

    def toggle_selected(self):
        timer = self.selected
        if timer:
            if timer.enabled:
                timer.pause()
            else:
                timer.resume()
            self.changed(timer.id)

    def reset_selected(self):
        if self.selected:
            self.selected.reset()
            self.changed(self.selected.id)

    def delete_selected(self):
        timer = self.selected
        if not timer or not messagebox.askyesno(APP_TITLE, f"删除“{timer.title}”？", parent=self):
            return
        index = self.timers.index(timer)
        self.timers.remove(timer)
        self.pending = deque(event for event in self.pending if event[0] != timer.id)
        self.changed(self.timers[min(index, len(self.timers) - 1)].id if self.timers else None)

    def changed(self, select_id):
        self.persist()
        self.refresh_list(select_id)

    def tick(self):
        self.tick_id = None
        at = now()
        changed = False
        for timer in self.timers:
            if timer.is_due(at):
                self.queue_notification(timer)
                timer.finish_one_round()
                changed = True
        if changed:
            self.persist()
            self.refresh_list()
            self.show_next()
        else:
            self.update_times(at)
            self.schedule_tick()

    def schedule_tick(self):
        if self.tick_id:
            self.after_cancel(self.tick_id)
            self.tick_id = None
        if any(t.enabled for t in self.timers):
            self.tick_id = self.after(TICK_MS, self.tick)

    def refresh_list(self, select_id=None):
        self.place_table()
        self.by_id = {t.id: t for t in self.timers}
        for item in self.tree.get_children():
            if item not in self.by_id:
                self.tree.delete(item)
                self.rows.pop(item, None)
        self.render()
        if select_id is None and not self.tree.selection() and self.timers:
            select_id = self.timers[0].id
        if select_id:
            self.tree.selection_set(select_id)
            self.tree.see(select_id)
        self.select()
        self.schedule_tick()

    def render(self):
        active = [t for t in self.timers if t.enabled]
        at = now()
        for i, timer in enumerate(self.timers):
            status = "已完成" if timer.completed else "运行中" if timer.enabled else "已暂停"
            current = min(timer.done_count + 1, timer.repeat_count)
            segment = timer.current_segment()["name"]
            if len(timer.segments) == 1 and segment == timer.title:
                segment = f"{timer.interval_minutes} 分钟"
            raw = (
                timer.title,
                segment,
                f"{current}/{timer.repeat_count}",
                self.format_remaining(timer.remaining_seconds(at)),
                status,
            )
            tag = "done" if timer.completed else "active" if timer.enabled else "paused"
            tags = (tag, "stripe") if i % 2 else (tag,)
            if self.rows.get(timer.id) == (raw, tags):
                continue
            values = [self.clipped(v, self.row_font, w - 6) for v, w in zip(raw, self.widths)]
            if self.tree.exists(timer.id):
                self.tree.item(timer.id, values=values, tags=tags)
            else:
                self.tree.insert("", "end", iid=timer.id, values=values, tags=tags)
            self.rows[timer.id] = raw, tags
        focus = latest_active(self.timers)
        self.display("focus", focus.title if focus else "REST")
        self.display("total", len(self.timers))
        self.display("active", len(active))
        self.display("next", min(t.next_time for t in active).strftime("%H:%M") if active else "-")
        status = (
            "READ ONLY"
            if self.read_only
            else "UNSAVED" if self.unsaved else "ACTIVE" if active else "STANDBY"
        )
        self.display("online", status)
        color = ACCENT if self.read_only or self.unsaved else TEAL if active else SECONDARY
        self.canvas.itemconfigure(self.indicator, fill=color)
        self.canvas.itemconfigure(self.fields["online"][0], fill=color)
        for line in self.trace:
            self.canvas.itemconfigure(line, fill=TEAL if active else "#526167")

    def select(self, event=None):
        ids = self.tree.selection()
        timer = self.selected = self.by_id.get(ids[0]) if ids else None
        for i, button in enumerate(self.buttons):
            disabled = self.read_only or (i and not timer)
            icon = self.button_icons[i]
            if i == 1 and timer and not timer.enabled:
                icon = "play"
            button.configure(
                state="disabled" if disabled else "normal",
                image=self.icons[icon + "-off" if disabled and i else icon],
            )
        toggle = "暂停" if not timer or timer.enabled else "重启" if timer.completed else "继续"
        self.buttons[1].configure(text=toggle)
        self.display("preview", timer.title if timer else "未选择任务")
        flow = "   /   ".join(f"{s['name']} {s['minutes']} 分钟" for s in timer.segments) if timer else ""
        self.display("flow", flow)
        self.display("note", " ".join(timer.note.splitlines()) if timer else "")
        segment = timer.current_segment()["name"] if timer else ""
        if timer and segment == timer.title:
            segment = "已完成" if timer.completed else "运行中" if timer.enabled else "已暂停"
        self.display("segment", segment)
        remaining = timer.remaining_seconds() if timer else None
        self.display("time", self.format_remaining(remaining) if timer else "--:--")
        self.update_dial(timer, remaining)
        sound = (os.path.basename(timer.sound_path) or "系统提示音") if timer else "-"
        self.display("sound", sound)
        progress = (
            f"{min(timer.done_count+1, timer.repeat_count)} / {timer.repeat_count}" if timer else "- / -"
        )
        self.display("progress", progress)

    def update_times(self, at):
        for timer in self.timers:
            if not timer.enabled:
                continue
            remaining = timer.remaining_seconds(at)
            text = self.format_remaining(remaining)
            raw, tags = self.rows[timer.id]
            if raw[3] == text:
                continue
            self.tree.set(timer.id, "remaining", text)
            self.rows[timer.id] = (*raw[:3], text, raw[4]), tags
            if timer is self.selected:
                self.display("time", text)
                self.update_dial(timer, remaining)

    def format_remaining(self, seconds):
        if seconds is None:
            return "-"
        minutes, sec = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)
        if hours:
            return f"{hours:02d}:{minutes:02d}:{sec:02d}"
        return f"{minutes:02d}:{sec:02d}"

    def play_sound(self, sound_path):
        if sound_path and os.path.exists(sound_path):
            if winsound and sound_path.lower().endswith(".wav"):
                try:
                    winsound.PlaySound(sound_path, winsound.SND_FILENAME | winsound.SND_ASYNC)
                    return "winsound"
                except RuntimeError:
                    pass
            if sys.platform == "win32" and self.play_mci(sound_path):
                return "mci"
        if winsound:
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
        return ""

    def stop_sound(self, mode):
        if mode == "winsound" and winsound:
            try:
                winsound.PlaySound(None, 0)
            except RuntimeError:
                pass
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

    def queue_notification(self, timer):
        name = timer.current_segment()["name"]
        title = timer.title if name == timer.title else f"{timer.title} · {name}"
        if timer.segment_index == len(timer.segments) - 1:
            detail = f"第 {timer.done_count + 1} / {timer.repeat_count} 轮完成"
        else:
            following = timer.segments[timer.segment_index + 1]
            detail = f"下一段  {following['name']}   {following['minutes']} 分钟"
        self.pending.append((timer.id, title, timer.note, detail, timer.sound_path))

    def show_next(self):
        if self.popup or not self.pending:
            return
        self.previous_grab = self.grab_current()
        _, title, note, detail, sound = self.pending.popleft()
        popup = self.popup = tk.Toplevel(self)
        popup.withdraw()
        popup.title(APP_TITLE)
        popup.resizable(False, False)
        popup.attributes("-topmost", True)
        self.apply_window_icon(popup)
        tk.Label(
            popup,
            text="  SEGMENT END",
            image=self.icons["bell-ring"],
            compound="left",
            bg=SURFACE,
            fg=PANEL,
            font=self.font(15, True, True),
            pady=12,
        ).pack(fill="x")
        tk.Frame(popup, bg=ACCENT, height=3).pack(fill="x")
        frame = ttk.Frame(popup, padding=22, style="Dialog.TFrame")
        frame.pack(fill="both", expand=True)
        heading = self.clipped(title, self.font(21, True), 402)
        ttk.Label(frame, text=heading, style="DialogTitle.TLabel").pack(pady=(4, 10))
        message = tk.Text(
            frame,
            font=(FONT, -15),
            bg=PANEL,
            fg=TEXT,
            width=46,
            height=min(6, max(1, sum(1 + len(line) // 26 for line in note.split("\n")))),
            relief="flat",
            wrap="char",
            highlightthickness=0,
        )
        message.tag_configure("center", justify="center")
        message.insert("1.0", note or "时间到了。", "center")
        message.configure(state="disabled")
        message.pack()
        detail = self.clipped(detail, self.font(14, True), 402)
        tk.Frame(frame, height=1, bg=LINE).pack(fill="x", pady=(18, 12))
        ttk.Label(frame, text=detail, style="Form.TLabel").pack(pady=(0, 16))
        button = ttk.Button(
            frame,
            text="知道了",
            image=self.icons["check"],
            compound="left",
            command=self.close_notification,
            style="Accent.TButton",
        )
        button.pack(fill="x")
        popup.protocol("WM_DELETE_WINDOW", self.close_notification)
        popup.bind("<Escape>", lambda e: self.close_notification())
        center(popup)
        popup.deiconify()
        popup.lift()
        if self.previous_grab:
            popup.grab_set()
        button.focus_set()
        try:
            self.sound_mode = self.play_sound(sound)
        except (OSError, RuntimeError):
            self.sound_mode = ""

    def close_notification(self):
        self.stop_sound(self.sound_mode)
        self.sound_mode = ""
        self.popup.destroy()
        self.popup = None
        if self.previous_grab and self.previous_grab.winfo_exists():
            self.previous_grab.grab_set()
        self.show_next()


if __name__ == "__main__":
    app = ReminderApp()
    app.mainloop()

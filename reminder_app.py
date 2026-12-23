import ctypes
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

BG = "#13171b"
PANEL = "#f2f3ef"
PANEL_ALT = "#e9ece9"
TEXT = "#181e22"
MUTED = "#586366"
ACCENT = "#ffab32"
TEAL = "#62dfcf"
BORDER = "#586368"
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
        frame = ttk.Frame(self, padding=10 if compact else 18, style="Dialog.TFrame")
        frame.grid(row=0, column=0, sticky="nsew")
        frame.columnconfigure((0, 1), weight=1)

        ttk.Label(frame, text="提醒内容", style="DialogTitle.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w"
        )
        ttk.Label(
            frame, text="填写多段流程后，每段单独计时，全部结束算一轮。", style="DialogHint.TLabel"
        ).grid(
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
        ttk.Label(frame, text="完整流程循环次数", style="Form.TLabel").grid(
            row=4, column=1, sticky="w", padx=(14, 0)
        )

        self.interval_spin = ttk.Spinbox(frame, from_=0, to=1440, textvariable=self.interval_var, width=14)
        self.interval_spin.grid(row=5, column=0, sticky="ew", pady=(6, 14))

        repeat_spin = ttk.Spinbox(frame, from_=1, to=999, textvariable=self.repeat_var, width=14)
        repeat_spin.grid(row=5, column=1, sticky="ew", padx=(14, 0), pady=(6, 14))

        ttk.Label(frame, text="多段流程（每行：名称,分钟，例如：学习,40）", style="Form.TLabel").grid(
            row=6,
            column=0,
            columnspan=2,
            sticky="w",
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

        ttk.Label(frame, text="铃声文件（优先 wav）", style="Form.TLabel").grid(row=10, column=0, sticky="w")
        sound_row = ttk.Frame(frame, style="Dialog.TFrame")
        sound_row.grid(row=11, column=0, columnspan=2, sticky="ew", pady=(6, 16))
        sound_row.columnconfigure(0, weight=1)
        sound_entry = ttk.Entry(sound_row, textvariable=self.sound_var, style="Modern.TEntry")
        sound_entry.grid(row=0, column=0, sticky="ew")
        ttk.Button(sound_row, text="选择文件", command=self.pick_sound, style="Ghost.TButton").grid(
            row=0, column=1, padx=(10, 0)
        )
        ttk.Button(sound_row, text="清除", command=self.clear_sound, style="Ghost.TButton").grid(
            row=0, column=2, padx=(8, 0)
        )

        button_row = ttk.Frame(frame, style="Dialog.TFrame")
        button_row.grid(row=12, column=0, columnspan=2, sticky="e")
        ttk.Button(button_row, text="取消", command=self.destroy, style="Ghost.TButton").grid(
            row=0, column=0, padx=(0, 10)
        )
        ttk.Button(button_row, text="保存", command=self.save, style="Accent.TButton").grid(row=0, column=1)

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
            bg=PANEL_ALT,
            fg=TEXT,
            insertbackground=TEXT,
            highlightthickness=1,
            highlightbackground=BORDER,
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
        style.configure("Modern.TEntry", padding=6, bordercolor="#adb6b4", fieldbackground="white")
        style.configure("TSpinbox", padding=5)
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
                padding=(8, 7),
                anchor="center",
                relief="flat",
            )
            style.map(
                key,
                background=[("disabled", "#e5e8e5"), ("active", hover)],
                foreground=[("disabled", "#919997")],
            )
        self.row_font = tkfont.Font(family=FONT, size=-14)
        style.configure(
            "Treeview",
            background=PANEL,
            fieldbackground=PANEL,
            foreground=TEXT,
            rowheight=45,
            borderwidth=0,
            font=self.row_font,
        )
        style.configure(
            "Treeview.Heading",
            background="#252c30",
            foreground=PANEL,
            padding=(0, 9),
            relief="flat",
            borderwidth=0,
            font=(FONT, -13, "bold"),
        )
        style.map("Treeview.Heading", background=[("active", "#252c30")])
        style.map("Treeview", background=[("selected", "#ffdfa9")], foreground=[("selected", TEXT)])

    def create_widgets(self):
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0)
        self.canvas.place(relwidth=1, relheight=1)
        self.canvas.bind("<Configure>", self.resize)
        self.columns = ("title", "segment", "round", "remaining", "status")
        self.tree = ttk.Treeview(self, columns=self.columns, show="headings", selectmode="browse")
        for name, label in zip(self.columns, ("任务", "当前分段", "轮次", "剩余时间", "状态")):
            self.tree.heading(name, text=label)
            self.tree.column(name, stretch=False, minwidth=1, anchor="center")
        self.tree.tag_configure("stripe", background="#e6eae7")
        self.tree.tag_configure("paused", foreground="#806033")
        self.tree.tag_configure("done", foreground="#607576")
        self.scroll = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=self.scroll.set)
        self.tree.bind("<<TreeviewSelect>>", self.select)
        self.tree.bind("<Double-1>", lambda e: self.edit_selected() if self.tree.identify_row(e.y) else None)
        self.tree.bind("<Return>", lambda e: self.edit_selected())
        self.buttons = []
        for label, action, kind in [
            ("+ 新增提醒", self.add_timer, "Accent"),
            ("暂停", self.toggle_selected, "Ghost"),
            ("重置", self.reset_selected, "Ghost"),
            ("编辑", self.edit_selected, "Ghost"),
            ("删除", self.delete_selected, "Danger"),
        ]:
            self.buttons.append(ttk.Button(self, text=label, command=action, style=kind + ".TButton"))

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
        margin, gap = 18, 14
        side = min(275, (width - 2 * margin - 2 * gap - 478) // 2, int(width * 0.212))
        left = margin + side + gap
        right = width - left
        top, bottom = 102, height - 20
        x1, x2 = margin + side // 2, width - margin - side // 2
        for x in range(0, width, 38):
            c.create_line(x, 0, x, height, fill="#23292d")
        for y in range(0, height, 38):
            c.create_line(0, y, width, y, fill="#23292d")
        c.create_rectangle(margin, 16, width - margin, 82, fill=PANEL, outline="")
        c.create_rectangle(margin, 78, width - margin, 83, fill=ACCENT, outline="")
        for i in range(4):
            x = 39 + 9 * i
            c.create_polygon(x, 62, x + 11, 33, x + 17, 33, x + 6, 62, fill=TEXT if i < 3 else ACCENT)
        self.label(238, 47, "TRACE / LOOP TIMER", 30, TEXT, True, True)
        self.label(486, 47, "Recurring reminder", 16, MUTED)
        self.field("online", width - 104, 47, 145, 17, TEXT, True)
        self.label(width - 258, 47, "MODULE  02", 15, MUTED, True, True)
        for x, w, fill in [
            (margin, side, "#20262a"),
            (left, right - left, PANEL),
            (right + gap, side, "#20262a"),
        ]:
            c.create_polygon(
                x + 17,
                top,
                x + w,
                top,
                x + w,
                bottom - 17,
                x + w - 17,
                bottom,
                x,
                bottom,
                x,
                top + 17,
                fill=fill,
                outline=BORDER,
                width=1,
            )
        for x, title, sub in [(x1, "TASK FILE", "当前任务档案"), (x2, "ALERT", "选中任务")]:
            self.label(x, top + 31, title, 23, PANEL, True, True)
            self.label(x, top + 58, sub, 14, "#b4c0c2")
        self.label(width // 2, top + 29, "MISSION QUEUE", 24, TEXT, True, True)
        self.label(width // 2, top + 56, "提醒列表", 15, MUTED, True)
        # The three panels share a header and bottom baseline.
        start, end = top + 80, bottom - 22
        block = (end - start) / 10
        half = side // 2 - 14
        usable = 2 * half - 14

        def box(x, a, b, fill, outline):
            c.create_rectangle(
                x - half, start + a * block, x + half, start + b * block, fill=fill, outline=outline, width=1
            )

        box(x1, 0, 3.5, BG, BORDER)
        self.label(x1, start + 1.22 * block, "FOCUS", min(44, int(block)), ACCENT, True, True)
        self.field("focus", x1, start + 2.55 * block, usable, min(25, int(block * 0.67)), TEAL)
        for index, (key, title) in enumerate(
            [("total", "总提醒数"), ("active", "运行中"), ("next", "最近提醒")]
        ):
            a = 3.8 + index * 2.15
            box(x1, a, a + 1.9, PANEL, PANEL)
            y = start + (a + 0.95) * block
            self.field(key, x1 - half * 0.46, y, half - 6, 27, TEXT, True)
            self.label(x1 + half * 0.47, y, title, 14, TEXT, True)
            c.create_line(x1 - half, y + 0.95 * block, x1 + half, y + 0.95 * block, width=4, fill=ACCENT)
        box(x2, 0, 5.1, BG, ACCENT)
        self.field("preview", x2, start + 0.76 * block, usable, 20, PANEL)
        self.field("segment", x2, start + 1.78 * block, usable, 15, TEAL)
        self.label(x2, start + 2.86 * block, "剩余时间", 14, "#bbc3c5")
        self.field("time", x2, start + 4 * block, usable, min(43, int(block * 1.15)), ACCENT, True)
        box(x2, 5.4, 7.55, BG, BORDER)
        self.label(x2, start + 6 * block, "铃声文件", 14, "#bbc3c5")
        self.field("sound", x2, start + 6.94 * block, usable, 16, PANEL)
        box(x2, 7.85, 10, PANEL, PANEL)
        self.label(x2, start + 8.47 * block, "当前轮次 / 总轮次", 14, MUTED, True)
        self.field("progress", x2, start + 9.38 * block, usable, 25, TEXT, True)

        avail = right - left - 24
        table = avail - 17
        table_height = end - start - 96
        self.tree.place(x=left + 12, y=start, width=table, height=table_height)
        self.scroll.place(x=left + 12 + table, y=start, width=17, height=table_height)
        self.field("flow", width // 2, end - 80, avail - 12, 14, TEXT)
        self.field("note", width // 2, end - 58, avail - 12, 13, MUTED)
        fixed = [70, 88, 63]
        flexible = table - sum(fixed) - 4
        self.widths = [flexible // 2, flexible - flexible // 2, *fixed]
        for key, w in zip(self.columns, self.widths):
            self.tree.column(key, width=w)
        unit = (avail - 4 * 6 - 32) // 5
        for i, button in enumerate(self.buttons):
            x = left + 12 + i * (unit + 6) + (32 if i else 0)
            w = unit + (32 if not i else 0)
            button.place(x=x, y=end - 39, width=w if i < 4 else right - 12 - x, height=39)
        self.rows.clear()
        if hasattr(self, "by_id"):
            self.render()
            self.select()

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

    def select(self, event=None):
        ids = self.tree.selection()
        timer = self.selected = self.by_id.get(ids[0]) if ids else None
        for i, button in enumerate(self.buttons):
            button.configure(state="disabled" if self.read_only or (i and not timer) else "normal")
        toggle = "暂停" if not timer or timer.enabled else "重启" if timer.completed else "继续"
        self.buttons[1].configure(text=toggle)
        self.display("preview", timer.title if timer else "未选择任务")
        flow = "   /   ".join(f"{s['name']} {s['minutes']} 分钟" for s in timer.segments) if timer else ""
        self.display("flow", flow)
        self.display("note", " ".join(timer.note.splitlines()) if timer else "")
        self.display("segment", timer.current_segment()["name"] if timer else "-")
        self.display("time", self.format_remaining(timer.remaining_seconds()) if timer else "--:--")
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
            text = self.format_remaining(timer.remaining_seconds(at))
            raw, tags = self.rows[timer.id]
            if raw[3] == text:
                continue
            self.tree.set(timer.id, "remaining", text)
            self.rows[timer.id] = (*raw[:3], text, raw[4]), tags
            if timer is self.selected:
                self.display("time", text)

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
        frame = ttk.Frame(popup, padding=24, style="Dialog.TFrame")
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="SEGMENT END", style="DialogHint.TLabel").pack()
        heading = self.clipped(title, self.font(21, True), 402)
        ttk.Label(frame, text=heading, style="DialogTitle.TLabel").pack(pady=(4, 10))
        message = tk.Text(
            frame,
            font=(FONT, -15),
            bg=PANEL,
            fg=TEXT,
            width=46,
            height=6 if len(note) > 65 or note.count("\n") >= 3 else 3,
            relief="flat",
            wrap="char",
            highlightthickness=0,
        )
        message.tag_configure("center", justify="center")
        message.insert("1.0", note or "时间到了。", "center")
        message.configure(state="disabled")
        message.pack()
        detail = self.clipped(detail, self.font(14, True), 402)
        ttk.Label(frame, text=detail, style="Form.TLabel").pack(pady=(8, 16))
        button = ttk.Button(frame, text="知道了", command=self.close_notification, style="Accent.TButton")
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

import tkinter as tk
from tkinter import messagebox
import time
import threading
from dataclasses import dataclass
from enum import Enum, auto
import math


class Phase(Enum):
    WORK = auto()
    SHORT_BREAK = auto()
    LONG_BREAK = auto()


@dataclass
class Config:
    work_minutes: int = 25
    short_break_minutes: int = 5
    long_break_minutes: int = 15
    cycles_before_long_break: int = 4


class CircularProgress(tk.Canvas):
    def __init__(self, parent, size=220, **kwargs):
        super().__init__(parent, width=size, height=size, highlightthickness=0, **kwargs)
        self.size = size
        self.center = size // 2
        self.radius = (size // 2) - 15
        self.width = 8
        self.progress = 0.0
        self.fg_color = "#ff6b6b"
        self.bg_color = "#3a3a4a"
        self._draw()

    def set_color(self, color: str):
        self.fg_color = color
        self._draw()

    def set_progress(self, value: float):
        self.progress = max(0.0, min(1.0, value))
        self._draw()

    def _draw(self):
        self.delete("all")
        # Background circle
        self.create_oval(
            self.center - self.radius,
            self.center - self.radius,
            self.center + self.radius,
            self.center + self.radius,
            outline=self.bg_color,
            width=self.width,
        )
        # Progress arc
        if self.progress > 0:
            extent = self.progress * 360
            self.create_arc(
                self.center - self.radius,
                self.center - self.radius,
                self.center + self.radius,
                self.center + self.radius,
                start=90,
                extent=-extent,
                outline=self.fg_color,
                width=self.width,
                style="arc",
            )


class PomodoroTimer:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("番茄钟")
        self.root.geometry("380x520")
        self.root.resizable(False, False)
        self.root.configure(bg="#1e1e2e")

        self.config = Config()
        self.phase = Phase.WORK
        self.time_left = self.config.work_minutes * 60
        self.running = False
        self.cycle_count = 0
        self.timer_thread = None

        self.colors = {
            Phase.WORK: "#ff6b6b",
            Phase.SHORT_BREAK: "#4ecdc4",
            Phase.LONG_BREAK: "#a78bfa",
        }

        self._build_ui()
        self._update_display()

    def _build_ui(self):
        # Title
        title = tk.Label(
            self.root,
            text="番茄钟",
            font=("Microsoft YaHei", 22, "bold"),
            bg="#1e1e2e",
            fg="#ff6b6b",
        )
        title.pack(pady=(20, 15))

        # Phase tabs
        tab_frame = tk.Frame(self.root, bg="#1e1e2e")
        tab_frame.pack(pady=(0, 10))

        self.tab_buttons = {}
        tab_configs = [
            (Phase.WORK, "专注", "#ff6b6b"),
            (Phase.SHORT_BREAK, "短休息", "#4ecdc4"),
            (Phase.LONG_BREAK, "长休息", "#a78bfa"),
        ]

        for phase, text, color in tab_configs:
            btn = tk.Button(
                tab_frame,
                text=text,
                font=("Microsoft YaHei", 11),
                bg="#2d2d3d" if phase != Phase.WORK else color,
                fg="white",
                activebackground=color,
                relief=tk.FLAT,
                width=8,
                command=lambda p=phase: self.switch_phase(p),
            )
            btn.pack(side=tk.LEFT, padx=4)
            self.tab_buttons[phase] = btn

        # Subtitle
        self.subtitle_label = tk.Label(
            self.root,
            text="工作时间",
            font=("Microsoft YaHei", 12),
            bg="#1e1e2e",
            fg="#ff6b6b",
        )
        self.subtitle_label.pack(pady=(5, 10))

        # Circular progress + timer
        self.progress_canvas = CircularProgress(self.root, size=240, bg="#1e1e2e")
        self.progress_canvas.pack(pady=10)

        # Timer text overlay on canvas
        self.time_label = tk.Label(
            self.progress_canvas,
            text="25:00",
            font=("Consolas", 42, "bold"),
            bg="#1e1e2e",
            fg="white",
        )
        self.time_label.place(relx=0.5, rely=0.5, anchor="center")

        # Buttons
        btn_frame = tk.Frame(self.root, bg="#1e1e2e")
        btn_frame.pack(pady=20)

        self.start_btn = tk.Button(
            btn_frame,
            text="开始",
            font=("Microsoft YaHei", 12, "bold"),
            bg="#ff6b6b",
            fg="white",
            activebackground="#ff8585",
            relief=tk.FLAT,
            width=10,
            height=1,
            command=self.toggle_timer,
        )
        self.start_btn.pack(side=tk.LEFT, padx=8)

        reset_btn = tk.Button(
            btn_frame,
            text="重置",
            font=("Microsoft YaHei", 12),
            bg="#2d2d3d",
            fg="#a0a0b0",
            activebackground="#3d3d4d",
            relief=tk.FLAT,
            width=10,
            height=1,
            command=self.reset_timer,
        )
        reset_btn.pack(side=tk.LEFT, padx=8)

        # Dots indicator
        self.dots_frame = tk.Frame(self.root, bg="#1e1e2e")
        self.dots_frame.pack(pady=(10, 5))
        self.dot_labels = []
        for i in range(4):
            dot = tk.Label(
                self.dots_frame,
                text="●",
                font=("Microsoft YaHei", 10),
                bg="#1e1e2e",
                fg="#3a3a4a",
            )
            dot.pack(side=tk.LEFT, padx=3)
            self.dot_labels.append(dot)

        # Cycle counter
        self.cycle_label = tk.Label(
            self.root,
            text="已完成 0 个番茄钟",
            font=("Microsoft YaHei", 11),
            bg="#1e1e2e",
            fg="#7f8c8d",
        )
        self.cycle_label.pack(pady=(5, 10))

        # Settings toggle
        self.settings_visible = False
        self.settings_frame = tk.Frame(self.root, bg="#1e1e2e")

        settings_row = tk.Frame(self.settings_frame, bg="#1e1e2e")
        settings_row.pack(pady=5)

        tk.Label(
            settings_row, text="专注:", bg="#1e1e2e", fg="#bdc3c7", font=("Microsoft YaHei", 10)
        ).pack(side=tk.LEFT, padx=5)
        self.work_spin = tk.Spinbox(
            settings_row, from_=1, to=60, width=5, command=self._apply_settings,
            bg="#2d2d3d", fg="white", buttonbackground="#2d2d3d"
        )
        self.work_spin.delete(0, tk.END)
        self.work_spin.insert(0, "25")
        self.work_spin.pack(side=tk.LEFT, padx=5)

        tk.Label(
            settings_row, text="短休:", bg="#1e1e2e", fg="#bdc3c7", font=("Microsoft YaHei", 10)
        ).pack(side=tk.LEFT, padx=5)
        self.short_spin = tk.Spinbox(
            settings_row, from_=1, to=30, width=5, command=self._apply_settings,
            bg="#2d2d3d", fg="white", buttonbackground="#2d2d3d"
        )
        self.short_spin.delete(0, tk.END)
        self.short_spin.insert(0, "5")
        self.short_spin.pack(side=tk.LEFT, padx=5)

        tk.Label(
            settings_row, text="长休:", bg="#1e1e2e", fg="#bdc3c7", font=("Microsoft YaHei", 10)
        ).pack(side=tk.LEFT, padx=5)
        self.long_spin = tk.Spinbox(
            settings_row, from_=1, to=60, width=5, command=self._apply_settings,
            bg="#2d2d3d", fg="white", buttonbackground="#2d2d3d"
        )
        self.long_spin.delete(0, tk.END)
        self.long_spin.insert(0, "15")
        self.long_spin.pack(side=tk.LEFT, padx=5)

        settings_toggle = tk.Button(
            self.root,
            text="⚙ 设置",
            font=("Microsoft YaHei", 9),
            bg="#1e1e2e",
            fg="#7f8c8d",
            activebackground="#1e1e2e",
            relief=tk.FLAT,
            command=self._toggle_settings,
        )
        settings_toggle.pack(pady=(0, 10))

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _toggle_settings(self):
        self.settings_visible = not self.settings_visible
        if self.settings_visible:
            self.settings_frame.pack(pady=5)
        else:
            self.settings_frame.pack_forget()

    def _apply_settings(self):
        try:
            self.config.work_minutes = int(self.work_spin.get())
            self.config.short_break_minutes = int(self.short_spin.get())
            self.config.long_break_minutes = int(self.long_spin.get())
            if not self.running:
                self._set_phase(self.phase)
        except ValueError:
            pass

    def switch_phase(self, phase: Phase):
        if self.running:
            self.toggle_timer()
        self._set_phase(phase)

    def _set_phase(self, phase: Phase):
        self.phase = phase
        color = self.colors[phase]

        if phase == Phase.WORK:
            self.time_left = self.config.work_minutes * 60
            self.subtitle_label.config(text="工作时间", fg=color)
        elif phase == Phase.SHORT_BREAK:
            self.time_left = self.config.short_break_minutes * 60
            self.subtitle_label.config(text="短休息时间", fg=color)
        elif phase == Phase.LONG_BREAK:
            self.time_left = self.config.long_break_minutes * 60
            self.subtitle_label.config(text="长休息时间", fg=color)

        self.progress_canvas.set_color(color)
        self.start_btn.config(bg=color, activebackground=color)

        # Update tab colors
        for p, btn in self.tab_buttons.items():
            if p == phase:
                btn.config(bg=self.colors[p])
            else:
                btn.config(bg="#2d2d3d")

        self._update_display()

    def _update_display(self):
        minutes = self.time_left // 60
        seconds = self.time_left % 60
        self.time_label.config(text=f"{minutes:02d}:{seconds:02d}")

        total = self._get_current_total()
        if total > 0:
            progress = 1.0 - (self.time_left / total)
            self.progress_canvas.set_progress(progress)

        self.cycle_label.config(text=f"已完成 {self.cycle_count} 个番茄钟")

        # Update dots
        for i, dot in enumerate(self.dot_labels):
            if i < (self.cycle_count % 4):
                dot.config(fg=self.colors[Phase.WORK])
            else:
                dot.config(fg="#3a3a4a")

        # Update window title
        phase_name = "专注" if self.phase == Phase.WORK else ("短休" if self.phase == Phase.SHORT_BREAK else "长休")
        self.root.title(f"{minutes:02d}:{seconds:02d} - {phase_name}")

    def _get_current_total(self) -> int:
        if self.phase == Phase.WORK:
            return self.config.work_minutes * 60
        elif self.phase == Phase.SHORT_BREAK:
            return self.config.short_break_minutes * 60
        else:
            return self.config.long_break_minutes * 60

    def toggle_timer(self):
        if self.running:
            self.running = False
            self.start_btn.config(text="开始")
        else:
            self.running = True
            self.start_btn.config(text="暂停")
            self.timer_thread = threading.Thread(target=self._timer_loop, daemon=True)
            self.timer_thread.start()

    def _timer_loop(self):
        while self.running and self.time_left > 0:
            time.sleep(1)
            if not self.running:
                break
            self.time_left -= 1
            self.root.after(0, self._update_display)

        if self.running and self.time_left <= 0:
            self.root.after(0, self._phase_complete)

    def _phase_complete(self):
        self.running = False
        self.start_btn.config(text="开始")

        if self.phase == Phase.WORK:
            self.cycle_count += 1
            if self.cycle_count > 0 and self.cycle_count % self.config.cycles_before_long_break == 0:
                self._notify("专注完成！", "开始长休息吧~")
                self._set_phase(Phase.LONG_BREAK)
            else:
                self._notify("专注完成！", "开始短休息吧~")
                self._set_phase(Phase.SHORT_BREAK)
        else:
            self._notify("休息结束！", "开始新的专注吧~")
            self._set_phase(Phase.WORK)

    def _notify(self, title: str, message: str):
        self.root.deiconify()
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(1000, lambda: self.root.attributes("-topmost", False))
        messagebox.showinfo(title, message)

    def reset_timer(self):
        self.running = False
        self.start_btn.config(text="开始")
        self._set_phase(self.phase)

    def on_close(self):
        self.running = False
        self.root.destroy()


def main():
    root = tk.Tk()
    app = PomodoroTimer(root)
    root.mainloop()


if __name__ == "__main__":
    main()

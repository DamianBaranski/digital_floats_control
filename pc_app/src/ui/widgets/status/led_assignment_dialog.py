import tkinter as tk
from tkinter import messagebox, ttk

from core.led_model import GEAR_LEDS, NO_CHANNELS
from ui.theme import DARK_BG, DARKER_BG, BORDER_COLOR, TEXT_COLOR, FONT


class LedAssignmentDialog(tk.Toplevel):
    """Selects which channel is shown by which landing gear LED."""
    NOT_USED = "Not used"

    def __init__(self, parent, assignment, rudder):
        super().__init__(parent)
        self.title("LED Assignment")
        self.configure(bg=DARK_BG)
        self.resizable(False, False)
        self.assignment = assignment
        self.boxes = {}

        tk.Label(self, text="The rudder LED shows channels with the rudder setting.", bg=DARK_BG, fg=TEXT_COLOR,
                 font=FONT).grid(row=0, column=0, columnspan=2, padx=15, pady=(15, 5))
        channels = assignment.channels(rudder)
        values = [self.NOT_USED] + [f"Channel {i}" for i in range(NO_CHANNELS)]
        for row, led in enumerate(GEAR_LEDS, start=1):
            tk.Label(self, text=led, bg=DARK_BG, fg=TEXT_COLOR, font=FONT).grid(row=row, column=0, pady=3)
            box = ttk.Combobox(self, values=values, state="readonly", font=FONT)
            box.current(channels[led][0] + 1 if channels[led] else 0)
            box.grid(row=row, column=1, padx=(0, 15), pady=3)
            self.boxes[led] = box

        buttons = tk.Frame(self, bg=DARK_BG)
        buttons.grid(row=len(GEAR_LEDS) + 1, column=0, columnspan=2, sticky="ew", padx=15, pady=15)
        style = dict(bg=DARKER_BG, fg=TEXT_COLOR, font=FONT, activebackground=BORDER_COLOR, activeforeground=TEXT_COLOR)
        tk.Button(buttons, text="Default order", command=lambda: self.store(None), **style).pack(side="left")
        tk.Button(buttons, text="Cancel", command=self.destroy, **style).pack(side="right")
        tk.Button(buttons, text="Save", command=self.save, **style).pack(side="right", padx=5)
        self.transient(parent.winfo_toplevel())

    def save(self):
        self.store({led: box.current() - 1 if box.current() > 0 else None for led, box in self.boxes.items()})

    def store(self, selected):
        try:
            self.assignment.select(selected)
        except (OSError, ValueError) as e:
            messagebox.showerror("LED Assignment", str(e), parent=self)
            return
        self.destroy()

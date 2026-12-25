import tkinter as tk
from tkinter import filedialog, messagebox
import tkinter.scrolledtext as scrolledtext

from ui.theme import DARK_BG, DARKER_BG, BORDER_COLOR, TEXT_COLOR, FONT, HEADER_FONT


class LogOutputPanel(tk.Frame):
    """Shows log messages sent by the device."""
    REFRESH_INTERVAL_MS = 300
    MAX_LINES = 2000
    POLLING_MESSAGES = ("Getting ",)  # Logged by the firmware after every request

    def __init__(self, parent, device_client=None):
        super().__init__(parent, bg=DARK_BG)
        self.device_client = device_client
        self._next = 0  # Number of the first message not shown yet
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self.label = tk.Label(self, text="Logs", bg=DARK_BG, fg=TEXT_COLOR, font=HEADER_FONT)
        self.label.grid(row=0, column=0, sticky="ew", pady=(10, 0))

        self.log = scrolledtext.ScrolledText(self, bg=DARKER_BG, fg=TEXT_COLOR, font=FONT, state=tk.DISABLED)
        self.log.grid(row=1, column=0, sticky="nsew", padx=10, pady=5)

        buttons = tk.Frame(self, bg=DARK_BG)
        buttons.grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 10))
        style = dict(bg=DARKER_BG, fg=TEXT_COLOR, font=FONT, activebackground=BORDER_COLOR, activeforeground=TEXT_COLOR)
        self.show_polling = tk.BooleanVar(value=False)
        tk.Checkbutton(buttons, text="Show requests", variable=self.show_polling, command=self.reload,
                       selectcolor=DARKER_BG, **style).pack(side="left")
        tk.Button(buttons, text="Clear", command=self.clean_log, **style).pack(side="right")
        tk.Button(buttons, text="Save...", command=self.save, **style).pack(side="right", padx=5)

        self._after_id = None
        self._refresh()

    def _refresh(self):
        if self.device_client:
            self._next, entries = self.device_client.getLogs(self._next)
            self._append(entries)
        self._after_id = self.after(self.REFRESH_INTERVAL_MS, self._refresh)

    def _append(self, entries):
        lines = [f"{time.strftime('%H:%M:%S')}  {text}\n" for time, text in entries
                 if self.show_polling.get() or not text.startswith(self.POLLING_MESSAGES)]
        if not lines:
            return
        at_end = self.log.yview()[1] >= 0.999
        self.log.config(state=tk.NORMAL)
        self.log.insert("end", "".join(lines))
        extra = int(self.log.index("end-1c").split('.')[0]) - 1 - self.MAX_LINES
        if extra > 0:
            self.log.delete("1.0", f"{extra + 1}.0")
        self.log.config(state=tk.DISABLED)
        if at_end:  # Don't scroll when the user is reading older messages
            self.log.see("end")

    def reload(self):
        self.clean_log()
        if self.device_client:
            self._next, entries = self.device_client.getLogs(0)
            self._append(entries)

    def clean_log(self):
        self.log.config(state=tk.NORMAL)
        self.log.delete("1.0", "end")
        self.log.config(state=tk.DISABLED)

    def save(self):
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".txt", filetypes=[("Text files", "*.txt")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as file:
                file.write(self.log.get("1.0", "end-1c"))
        except OSError as e:
            messagebox.showerror("Logs", f"Can't save the file:\n{e}", parent=self)

    def destroy(self):
        if self._after_id:
            self.after_cancel(self._after_id)
        super().destroy()

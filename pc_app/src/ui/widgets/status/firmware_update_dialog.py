import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from core import firmware_update
from ui.theme import DARK_BG, DARKER_BG, BORDER_COLOR, TEXT_COLOR, SUCCESS, ERROR, FONT


class FirmwareUpdateDialog(tk.Toplevel):
    """Uploads a firmware file. The upload runs in a thread and reports via a queue."""

    def __init__(self, parent, device_client):
        super().__init__(parent)
        self.title("Firmware Update")
        self.configure(bg=DARK_BG)
        self.resizable(False, False)
        self.device_client = device_client
        self.data = None
        self.thread = None
        self._cancel = threading.Event()
        self._events = queue.Queue()

        self.file_label = tk.Label(self, text="Select the firmware file (floats_bs.bin)", bg=DARK_BG,
                                   fg=TEXT_COLOR, font=FONT, width=60, anchor='w')
        self.file_label.pack(padx=15, pady=(15, 5), fill='x')
        self.progress = ttk.Progressbar(self, maximum=1.0)
        self.progress.pack(padx=15, pady=5, fill='x')
        self.message = tk.Label(self, text="", bg=DARK_BG, fg=TEXT_COLOR, font=FONT, anchor='w',
                                justify='left', wraplength=480)
        self.message.pack(padx=15, pady=5, fill='x')

        buttons = tk.Frame(self, bg=DARK_BG)
        buttons.pack(padx=15, pady=(5, 15), fill='x')
        style = dict(bg=DARKER_BG, fg=TEXT_COLOR, font=FONT, activebackground=BORDER_COLOR, activeforeground=TEXT_COLOR)
        self.browse_button = tk.Button(buttons, text="Browse...", command=self.browse, **style)
        self.browse_button.pack(side='left')
        self.close_button = tk.Button(buttons, text="Close", command=self.close, **style)
        self.close_button.pack(side='right')
        self.update_button = tk.Button(buttons, text="Update", command=self.start, state='disabled', **style)
        self.update_button.pack(side='right', padx=5)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.transient(parent.winfo_toplevel())

    def browse(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[("Firmware", "*.bin"), ("All files", "*")])
        if path:
            self.load(path)

    def load(self, path):
        self.data = None
        self.update_button.config(state='disabled')
        try:
            with open(path, 'rb') as file:
                data = file.read()
            has_checksum = firmware_update.check_image(data)
        except (OSError, ValueError) as e:
            self.show(str(e), ERROR)
            return
        self.data = data
        self.file_label.config(text=f"{os.path.basename(path)} ({len(data)} bytes)")
        self.show("Ready to update." if has_checksum else
                  "The file has no checksum, an interrupted update can't be detected by the device.")
        self.update_button.config(state='normal')

    def show(self, text, color=TEXT_COLOR):
        self.message.config(text=text, fg=color)

    def start(self):
        if not self.device_client.isConnected():
            self.show("Device is not connected.", ERROR)
            return
        if not messagebox.askokcancel("Firmware Update", "All motors stop during the update and the switches don't "
                                      "work until it is finished.\nDon't update the firmware when the gear is in use.",
                                      parent=self):
            return
        self.device_client.busy = True
        self._cancel.clear()
        self.update_button.config(state='disabled')
        self.browse_button.config(state='disabled')
        self.close_button.config(text="Cancel")
        self.thread = threading.Thread(target=self._run, args=(self.data,), daemon=True)
        self.thread.start()
        self._process_events()

    def _run(self, data):
        def progress(position):
            if self._cancel.is_set():
                raise firmware_update.UpdateCancelled()
            self._events.put(('progress', position / len(data)))

        try:
            self._events.put(('message', "Waiting for the bootloader..."))
            if firmware_update.enter_bootloader(self.device_client) is None:
                self._events.put(('failed', "The bootloader doesn't respond."))
                return
            self._events.put(('message', "Uploading..."))
            progress(0)
            if not firmware_update.upload(self.device_client, data, progress):
                self._events.put(('failed', "Upload failed. Try again before the device is used."))
                return
            self._events.put(('message', "Starting the new firmware..."))
            info = firmware_update.wait_for_version(self.device_client, firmware_update.APPLICATION_NAME, 8)
            if info is None:
                self._events.put(('failed', "Upload finished, but the new firmware doesn't respond."))
            else:
                self._events.put(('done', f"Update finished: {info.get_app_version()}"))
        except firmware_update.UpdateCancelled:
            self._events.put(('failed', "Update cancelled, the firmware is incomplete. "
                                        "Upload it again before the device is used."))
        except Exception as e:
            self._events.put(('failed', f"Update failed: {e}"))

    def _process_events(self):
        while True:
            try:
                kind, value = self._events.get_nowait()
            except queue.Empty:
                break
            if kind == 'progress':
                self.progress['value'] = value
            elif kind == 'message':
                self.show(value)
            else:
                self.thread = None
                self.device_client.busy = False
                self.show(value, SUCCESS if kind == 'done' else ERROR)
                self.close_button.config(text="Close", state='normal')
                self.browse_button.config(state='normal')
                self.update_button.config(state='normal')
                return
        self.after(50, self._process_events)

    def close(self):
        if self.thread is None:
            self.destroy()
        elif messagebox.askyesno("Firmware Update", "Cancel the update? The device won't work until the "
                                 "firmware is uploaded again.", parent=self):
            self._cancel.set()
            self.close_button.config(state='disabled')

    def destroy(self):
        # Also called when the application or the parent tab is closed
        self._cancel.set()
        if self.thread is not None:
            self.device_client.busy = False
        super().destroy()

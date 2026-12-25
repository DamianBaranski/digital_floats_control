from ui.widgets.status.hardware_status_canvas import HardwareStatusCanvas
from ui.widgets.status.log_table_panel import LogTablePanel
from ui.widgets.status.quick_status_panel import QuickStatusPanel
from ui.theme import DARK_BG, DARKER_BG, BORDER_COLOR, TEXT_COLOR, SECONDARY_TEXT, FONT, HEADER_FONT
import os
import logging
from typing import List, Optional

try:
    # python 3.x
    import tkinter as tk
    from tkinter import ttk
except ImportError:
    # python 2.x
    import Tkinter as tk

class SystemStatusPanel(tk.Frame):
    def __init__(self, parent, device_client=None):
        tk.Frame.__init__(self, parent, bg=DARK_BG)
        self.device_client = device_client
        # Main horizontal split: left = status panel + log, right = quick status
        main_paned = tk.PanedWindow(self, orient=tk.HORIZONTAL, sashrelief=tk.RAISED, bg=DARK_BG)
        main_paned.grid(row=3, column=1, columnspan=2, sticky="nsew", padx=10, pady=10)
        self.grid_rowconfigure(3, weight=1)
        self.grid_columnconfigure(1, weight=1)

        # Left: vertical split (status panel + log)
        left_paned = tk.PanedWindow(main_paned, orient=tk.VERTICAL, sashrelief=tk.RAISED, bg=DARK_BG)
        base_dir = os.path.dirname(os.path.abspath(__file__))
        layout_json_path = os.path.join(base_dir, "resources", "panel_layout.json")
        self.status_panel = HardwareStatusCanvas(left_paned, layout_json_path)
        #self.status_panel.animate_indicators_edit_mode(interval=1000)
        self.status_panel.pack(fill="both", expand=True)
        left_paned.add(self.status_panel)
        self.log_widget = LogTablePanel(left_paned)
        left_paned.add(self.log_widget)
        main_paned.add(left_paned)

        # Right: quick status
        self.quick_status = QuickStatusPanel(main_paned, self.device_client, status_panel=self.status_panel)
        main_paned.add(self.quick_status)

    def updateFirmwareInfo(self, firmware_info):
        self.quick_status.updateFirmwareInfo(firmware_info)

    def updateStatusData(self, status_data):
        """Updates the texts and the switches on the panel picture."""
        self.quick_status.updateStatusData(status_data)

    def addMovement(self, movement):
        self.log_widget.add_movement(movement)

    def setConnected(self, connected):
        self.quick_status.setConnected(connected)

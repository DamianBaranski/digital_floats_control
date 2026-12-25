from ui.theme import DARK_BG, DARKER_BG, BORDER_COLOR, TEXT_COLOR, SECONDARY_TEXT, SUCCESS, ERROR, FONT, HEADER_FONT, SECTION_FONT, ACCENT
from ui.widgets.base.tooltip import Tooltip
from core.protocol import requests
from core.datatypes.remote_control_data import RemoteControlData
from ui.widgets.status.firmware_update_dialog import FirmwareUpdateDialog

import tkinter as tk
from tkinter import messagebox, ttk

class QuickStatusPanel(tk.Frame):
    REMOTE_INTERVAL_MS = 300  # The device stops the remote control after 1s without a message

    def __init__(self, parent, device_client=None, status_panel=None):
        super().__init__(parent, bg=DARK_BG)
        self.configure(bg=DARK_BG)
        self.device_client = device_client
        self.status_panel = status_panel
        self.last_status = None
        self.remote_enabled = False
        self._remote_after_id = None
        self.create_widgets()
        self.setConnected(False)

    def create_widgets(self):
        # Title at the top
        title = tk.Label(self, text="CONNECTED DEVICE INFORMATION", bg=DARK_BG, fg=TEXT_COLOR, font=HEADER_FONT)
        title.pack(fill="x", pady=(10, 0))
        Tooltip(title, "This section displays information about the currently connected device.")

        # Section: System Information
        sysinfo_frame = self.section_frame("System Information", "Displays firmware information from the device protocol including version, hardware details, serial number, build information, and git commit.")
        self.app_version = self.info_row(sysinfo_frame, "App Version:", "N/A", col=2)
        self.hardware_version = self.info_row(sysinfo_frame, "Hardware Version:", "N/A", col=2)
        self.serial_number = self.info_row(sysinfo_frame, "Serial Number:", "N/A", col=2)
        self.build_date = self.info_row(sysinfo_frame, "Build Date:", "N/A", col=2)
        self.build_time = self.info_row(sysinfo_frame, "Build Time:", "N/A", col=2)
        self.git_commit = self.info_row(sysinfo_frame, "Git Commit:", "N/A", col=2)
        sysinfo_frame.pack(fill="x", padx=10, pady=(10, 0))

        # Section: System Health
        health_frame = self.section_frame("System Health", "Shows the current health status from device protocol including uptime, power voltage, and memory usage.")
        self.uptime = self.info_row(health_frame, "System Uptime:", "N/A", col=2, pady=6)
        self.power_voltage = self.info_row(health_frame, "Power Voltage:", "N/A", fg=SUCCESS, col=2, pady=6)
        self.mem_label, self.mem_bar = self.health_row_3col(health_frame, "Memory Usage:", 0, "N/A", color=SUCCESS, pady=6)
        health_frame.pack(fill="x", padx=10, pady=(15, 0))

        # Section: Operation Status
        op_frame = self.section_frame("Operation Status", "Displays the current operational status from device protocol including switches and remote control mode.")
        self.ldg_gear_switch = self.info_row(op_frame, "Landing Gear Switch:", "OFF", fg=ERROR, col=2, pady=6)
        self.rudder_switch = self.info_row(op_frame, "Rudder Switch:", "OFF", fg=ERROR, col=2, pady=6)
        self.test_button = self.info_row(op_frame, "Test Button:", "OFF", fg=ERROR, col=2, pady=6)
        self.remote_mode = self.info_row(op_frame, "Remote Control Mode:", "OFF", fg=ERROR, col=2, pady=6)
        op_frame.pack(fill="x", padx=10, pady=(15, 0))

        # Section: Controls
        ctrl_frame = self.section_frame("Controls", "Provides control buttons for system operations including reset, remote control mode, and firmware updates.")
        self.reset_btn = tk.Button(ctrl_frame, text="System Reset", bg=DARKER_BG, fg=TEXT_COLOR, activebackground=SUCCESS, relief=tk.RAISED, font=FONT, borderwidth=1, highlightthickness=0, command=self.reset_device)
        self.reset_btn.grid(row=0, column=0, sticky="ew", pady=4, columnspan=3)
        self.remote_btn = tk.Button(ctrl_frame, text="Enable Remote Control Mode", bg=DARKER_BG, fg=TEXT_COLOR, activebackground=ACCENT, relief=tk.RAISED, font=FONT, borderwidth=1, highlightthickness=0, command=self.toggle_remote_mode)
        self.remote_btn.grid(row=1, column=0, sticky="ew", pady=4, columnspan=3)
        self.fw_update_btn = tk.Button(ctrl_frame, text="Firmware Update", bg=DARKER_BG, fg=TEXT_COLOR, activebackground=ACCENT, relief=tk.RAISED, font=FONT, borderwidth=1, highlightthickness=0, command=self.open_fw_update_popup)
        self.fw_update_btn.grid(row=2, column=0, sticky="ew", pady=4, columnspan=3)
        self.create_remote_controls(ctrl_frame)
        ctrl_frame.pack(fill="x", padx=10, pady=(15, 10))

        # Make responsive
        for frame in [sysinfo_frame, health_frame, op_frame, ctrl_frame]:
            frame.columnconfigure(0, weight=1)
            frame.columnconfigure(1, weight=1)
            frame.columnconfigure(2, weight=2)
        self.pack_propagate(False)

    def section_frame(self, title, tooltip_text=None):
        frame = tk.Frame(self, bg=DARK_BG)
        divider = tk.Frame(self, bg=BORDER_COLOR, height=2)
        divider.pack(fill="x", padx=5, pady=(10, 0))
        label = tk.Label(frame, text=title, bg=DARK_BG, fg=TEXT_COLOR, font=SECTION_FONT)
        label.grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 5))
        if tooltip_text:
            Tooltip(frame, tooltip_text)
        return frame

    def info_row(self, parent, label, value, fg=TEXT_COLOR, col=2, pady=2):
        row = parent.grid_size()[1]
        tk.Label(parent, text=label, bg=DARK_BG, fg=SECONDARY_TEXT, font=FONT).grid(row=row, column=0, sticky="w", pady=pady)
        val = tk.Label(parent, text=value, bg=DARK_BG, fg=fg, font=("Segoe UI", 10, "bold"))
        val.grid(row=row, column=col, sticky="e", pady=pady)
        return val

    def health_text_row(self, parent, label, percent, text, color=SUCCESS, col=2, pady=2):
        row = parent.grid_size()[1]
        tk.Label(parent, text=label, bg=DARK_BG, fg=SECONDARY_TEXT, font=FONT).grid(row=row, column=0, sticky="w", pady=pady)
        label2 = tk.Label(parent, text=f"{text} ({percent}%)", bg=DARK_BG, fg=color, font=("Segoe UI", 10, "bold"))
        label2.grid(row=row, column=col, sticky="e", padx=5, pady=pady)
        return label2

    def health_row_3col(self, parent, label, percent, text, color=SUCCESS, pady=2):
        row = parent.grid_size()[1]
        tk.Label(parent, text=label, bg=DARK_BG, fg=SECONDARY_TEXT, font=FONT).grid(row=row, column=0, sticky="w", pady=pady)
        bar = ttk.Progressbar(parent, value=percent, maximum=100, length=90)
        bar.grid(row=row, column=1, sticky="", padx=(0, 5), pady=pady)
        bar_style = ttk.Style()
        bar_style.theme_use('default')
        bar_style.configure(f"{label}_bar.Horizontal.TProgressbar", troughcolor=DARKER_BG, background=color, bordercolor=DARK_BG, lightcolor=color, darkcolor=color)
        bar.configure(style=f"{label}_bar.Horizontal.TProgressbar")
        label2 = tk.Label(parent, text=text, bg=DARK_BG, fg=color, font=("Segoe UI", 10, "bold"))
        label2.grid(row=row, column=2, sticky="e", padx=5, pady=pady)
        return label2, bar

    def create_remote_controls(self, parent):
        """Switches used instead of the real ones in the remote control mode."""
        self.remote_gear = tk.BooleanVar()    # The same meaning as in StatusData: True = DOWN
        self.remote_rudder = tk.BooleanVar()
        self.remote_test = False
        self.remote_frame = tk.Frame(parent, bg=DARK_BG)
        style = dict(bg=DARKER_BG, fg=TEXT_COLOR, selectcolor=ACCENT, activebackground=BORDER_COLOR,
                     activeforeground=TEXT_COLOR, indicatoron=False, font=FONT)
        for row, (name, variable) in enumerate((("Gear", self.remote_gear), ("Rudder", self.remote_rudder))):
            tk.Label(self.remote_frame, text=name, bg=DARK_BG, fg=TEXT_COLOR, font=FONT).grid(row=row, column=0, sticky="w")
            for column, (text, value) in enumerate((("UP", False), ("DOWN", True)), start=1):
                tk.Radiobutton(self.remote_frame, text=text, variable=variable, value=value, width=8,
                               **style).grid(row=row, column=column, sticky="ew", padx=2, pady=2)
        test = tk.Button(self.remote_frame, text="Test (hold)", bg=DARKER_BG, fg=TEXT_COLOR, font=FONT,
                         activebackground=ACCENT, activeforeground=TEXT_COLOR)
        test.bind("<ButtonPress-1>", lambda e: self._set_remote_test(True))
        test.bind("<ButtonRelease-1>", lambda e: self._set_remote_test(False))
        test.grid(row=0, column=3, rowspan=2, sticky="nsew", padx=(10, 2), pady=2)

    def _set_remote_test(self, pressed):
        self.remote_test = pressed

    def setConnected(self, connected):
        """Updates the controls after the connection is opened or closed."""
        if not connected:
            self.stop_remote_mode()
            self.last_status = None
        state = "normal" if connected else "disabled"
        for button in (self.reset_btn, self.remote_btn, self.fw_update_btn):
            button.config(state=state)

    def reset_device(self):
        if messagebox.askokcancel("System Reset", "Reset the device? All motors stop and then follow the switches again."):
            self.stop_remote_mode()
            self.device_client.command(requests.ResetDeviceRequest(), lambda result: None, timeout=0.5)

    def toggle_remote_mode(self):
        if self.remote_enabled:
            if messagebox.askokcancel("Remote Control", "The device will follow its own switches again. "
                                      "The gear moves if they are in another position."):
                self.stop_remote_mode()
            return

        if self.last_status is None:
            messagebox.showwarning("Remote Control", "The position of the switches is not known yet.")
            return
        if not messagebox.askokcancel("Remote Control", "The gear and the rudder will be moved from this application "
                                      "and the switches of the device will be ignored.\n\n"
                                      "Make sure that nobody is close to the moving parts."):
            return
        # The dialog could be open for a long time
        if self.last_status is None or self.device_client.busy or not self.device_client.isConnected():
            return
        # Start with the current position, so nothing moves until a switch is changed
        self.remote_gear.set(bool(self.last_status.get_ldg_gear_switch()))
        self.remote_rudder.set(bool(self.last_status.get_rudder_switch()))
        self.remote_test = False
        self.remote_enabled = True
        self.remote_mode.config(text="ON", fg=SUCCESS)
        self.remote_btn.config(text="Disable Remote Control Mode", bg=ACCENT)
        self.remote_frame.grid(row=3, column=0, columnspan=3, sticky="ew", pady=4)
        self._send_remote_control()

    def stop_remote_mode(self):
        """Stops sending the state, the device returns to its own switches after 1s."""
        if self._remote_after_id:
            self.after_cancel(self._remote_after_id)
            self._remote_after_id = None
        self.remote_enabled = False
        self.remote_mode.config(text="OFF", fg=ERROR)
        self.remote_btn.config(text="Enable Remote Control Mode", bg=DARKER_BG)
        self.remote_frame.grid_forget()

    def _send_remote_control(self):
        data = RemoteControlData(int(self.remote_gear.get()), int(self.remote_rudder.get()), int(self.remote_test))
        self.device_client.command(requests.RemoteControlRequest(data), lambda result: None, timeout=0.3)
        self._remote_after_id = self.after(self.REMOTE_INTERVAL_MS, self._send_remote_control)

    def destroy(self):
        if self._remote_after_id:
            self.after_cancel(self._remote_after_id)
            self._remote_after_id = None
        super().destroy()

    def open_fw_update_popup(self):
        if self.remote_enabled:
            messagebox.showwarning("Firmware Update", "Disable the remote control mode first.")
            return
        FirmwareUpdateDialog(self, self.device_client)

    def update_uptime(self, uptime):
        """Update uptime from milliseconds."""
        if uptime is None:
            self.uptime.config(text="N/A")
            return
        total_seconds = int(uptime) // 1000  # Convert ms to seconds
        minutes, secs = divmod(total_seconds, 60)
        hours, minutes = divmod(minutes, 60)
        self.uptime.config(text=f"{hours:02d}:{minutes:02d}:{secs:02d}")
    
    def updateStatusData(self, status_data):
        """Update all status data fields from StatusData protocol."""
        if not status_data:
            return
        
        self.last_status = status_data

        # System Health
        uptime = status_data.get_uptime()
        if uptime is not None:
            self.update_uptime(uptime)
        
        power_voltage = status_data.get_power_voltage()
        if power_voltage is not None:
            self.power_voltage.config(text=f"{power_voltage:.1f} V", fg=SUCCESS if power_voltage >= 10.0 else ERROR)
        
        memory_usage = status_data.get_memory_usage()
        if memory_usage is not None:
            # Assuming max memory is around 8192 KB for display purposes
            max_memory = 8192
            mem_percent = min(100, int((memory_usage / max_memory) * 100)) if max_memory > 0 else 0
            mem_text = f"{memory_usage} KB ({mem_percent}%)"
            color = SUCCESS if mem_percent < 80 else ERROR
            self.mem_label.config(text=mem_text, fg=color)
            self.mem_bar.config(value=mem_percent)
        
        # Operation Status - Switches
        ldg_gear = status_data.get_ldg_gear_switch()
        if ldg_gear is not None:
            self.ldg_gear_switch.config(text="ON" if ldg_gear else "OFF", 
                                       fg=SUCCESS if ldg_gear else ERROR)
        
        rudder = status_data.get_rudder_switch()
        if rudder is not None:
            self.rudder_switch.config(text="ON" if rudder else "OFF",
                                     fg=SUCCESS if rudder else ERROR)
        
        test_btn = status_data.get_test_button()
        if test_btn is not None:
            self.test_button.config(text="ON" if test_btn else "OFF",
                                   fg=SUCCESS if test_btn else ERROR)
        
        # Update hardware status canvas if available
        if self.status_panel:
            self._update_hardware_status(status_data)
    
    def updateFirmwareInfo(self, firmware_info):
        self.app_version.config(text=firmware_info.get_app_version() or "N/A")
        self.hardware_version.config(text=firmware_info.get_hardware_version() or "N/A")
        self.serial_number.config(text=firmware_info.get_serial_number() or "N/A")
        self.build_date.config(text=firmware_info.get_build_date() or "N/A")
        self.build_time.config(text=firmware_info.get_build_time() or "N/A")
        self.git_commit.config(text=firmware_info.get_git_commit() or "N/A")

    def _update_hardware_status(self, status_data):
        """Update hardware status canvas indicators based on StatusData."""
        if not self.status_panel:
            return
        
        # Map StatusData fields to hardware status canvas indicators
        # ROCKER1: Landing gear switch (ldg_gear_switch)
        # Inverted logic: True = DOWN position, False = UP position
        ldg_gear = status_data.get_ldg_gear_switch()
        if ldg_gear is not None:
            # Invert: True means switch is ON, which should show DOWN (False)
            self.status_panel.set_indicator("ROCKER1", not ldg_gear)
        
        # ROCKER2: Rudder switch (rudder_switch)
        # Inverted logic: True = DOWN position, False = UP position
        rudder_switch = status_data.get_rudder_switch()
        if rudder_switch is not None:
            # Invert: True means switch is ON, which should show DOWN (False)
            self.status_panel.set_indicator("ROCKER2", not rudder_switch)
        
        # TEST: Test button indicator
        test_button = status_data.get_test_button()
        if test_button is not None:
            self.status_panel.set_indicator("TEST", test_button)
from core.protocol.device_client import DeviceClient
from core.datatypes.error_status import ErrorStatus
from core.led_model import LedAssignment, LedModel
from core.movement_tracker import MovementTracker
from core.protocol import requests
from ui.widgets.base.serial_port_panel import SerialPortPanel
from ui.widgets.status.system_status_panel import SystemStatusPanel
from ui.widgets.settings.app_settings_panel import AppSettingsPanel
from ui.widgets.monitoring.monitoring_panel import MonitoringPanel
from ui.widgets.error_status.channel_error_status_panel import ChannelErrorStatusPanel
from ui.widgets.logs.log_output_panel import LogOutputPanel
from ui.widgets.base.detachable_notebook import DetachableNotebook
from ui.theme import DARK_BG, DARKER_BG, BORDER_COLOR, TEXT_COLOR, SUCCESS, ERROR, FONT

import logging
import time
import queue
import tkinter as tk
from tkinter import messagebox, ttk

logger = logging.getLogger(__name__)

DEFAULT_PORT = "/dev/ttyUSB0"
UI_QUEUE_INTERVAL_MS = 30
POLL_INTERVAL_MS = 500
POLL_TIMEOUT_S = 0.4          # For a single response
POLL_ROUND_TIMEOUT_S = 5.0    # Start again if the last response was lost
NO_RESPONSE_TIME_S = 2.0
NO_CHANNELS = 6

class DigitalFloatsApp(tk.Frame):
    def __init__(self, parent):
        tk.Frame.__init__(self, parent, bg=DARK_BG)
        self.parent = parent
        self.parent.title("Digital Floats App")
        self.parent.configure(bg=DARK_BG)
        # Widgets can be used only from the main thread, so responses are passed via a queue
        self._ui_queue = queue.Queue()
        self._connected = False
        self._port = ""
        self._firmware_info = None
        self._poll_started = None  # Time when the current round of requests was started
        self._movements = MovementTracker(NO_CHANNELS)
        self._movement_history = []
        self._led_model = LedModel()
        self._led_assignment = LedAssignment()
        self._settings_channel = 0  # Next channel to read the settings from
        self._error_status = None
        self.device_client = DeviceClient(dispatch=self._ui_queue.put)
        # Status data will be loaded on connection via SystemStatusPanel.update()
        # Firmware info will be loaded on connection via QuickStatusPanel.loadFirmwareInfo()

        # Configure ttk styles
        style = ttk.Style()
        style.theme_use('default')

        # Notebook
        style.configure("TNotebook", background=DARK_BG, borderwidth=0)
        style.configure("TNotebook.Tab", background=DARKER_BG, foreground=TEXT_COLOR, font=FONT, padding=[10, 2])
        style.map("TNotebook.Tab",
                  background=[("selected", BORDER_COLOR)],
                  foreground=[("selected", TEXT_COLOR)])

        # Frame and Label
        style.configure("TFrame", background=DARK_BG)
        style.configure("TLabel", background=DARK_BG, foreground=TEXT_COLOR, font=FONT)

        # Button
        style.configure("TButton", background=DARKER_BG, foreground=TEXT_COLOR, font=FONT, borderwidth=1)
        style.map("TButton",
                  background=[("active", BORDER_COLOR)],
                  foreground=[("active", TEXT_COLOR)])

        # Entry
        style.configure("TEntry", fieldbackground=DARKER_BG, foreground=TEXT_COLOR, font=FONT, insertcolor=TEXT_COLOR)

        # Combobox
        style.configure("TCombobox", fieldbackground=DARKER_BG, background=DARKER_BG, foreground=TEXT_COLOR, font=FONT)
        style.map("TCombobox",
                  fieldbackground=[("readonly", DARKER_BG)],
                  selectbackground=[("readonly", BORDER_COLOR)],
                  selectforeground=[("readonly", TEXT_COLOR)])

        # Scrollbar
        style.configure("TScrollbar", background=DARKER_BG, troughcolor=DARK_BG, bordercolor=BORDER_COLOR, arrowcolor=TEXT_COLOR)
        style.map("TScrollbar",
                  background=[("active", BORDER_COLOR)],
                  arrowcolor=[("active", TEXT_COLOR)])

        # Create a frame for the left column (including ComPortWidget and other widgets, if needed)
        self.left_frame = tk.Frame(self, bg=DARK_BG)
        self.left_frame.grid(row=0, column=0, sticky="ns")

        # Place the ComPortWidget at the top of the left column
        self.ui_port = SerialPortPanel(self.left_frame, self.connect_to_device, self.device_client.getPortList)
        self.ui_port.pack(padx=10, pady=10, side=tk.TOP, fill=tk.X)

        # Add a vertical separator between left and right columns
        self.vert_separator = ttk.Separator(self, orient='vertical')
        self.vert_separator.grid(row=0, column=1, sticky='ns')

        # Tab factories for robust detach/reattach
        tab_factories = {
            "Status": lambda parent: SystemStatusPanel(parent, self.device_client,
                                                       self._led_model, self._led_assignment),
            "Settings": lambda parent: AppSettingsPanel(parent, self.device_client),
            "Monitoring": lambda parent: MonitoringPanel(parent, self.device_client),
            "Channel Error Status": lambda parent: ChannelErrorStatusPanel(parent, self.device_client),
            "Logs": lambda parent: LogOutputPanel(parent, self.device_client),
        }

        self.tabs = {}

        # Tabs are created again when they are detached, always keep the current widget
        def register(name, factory):
            def create(parent):
                self.tabs[name] = factory(parent)
                self._init_tab(name)
                return self.tabs[name]
            return create
        tab_factories = {name: register(name, factory) for name, factory in tab_factories.items()}

        # Create the detachable notebook for tabs
        self.ui_tabs = DetachableNotebook(self, tab_factories=tab_factories)
        self.ui_tabs.grid(row=0, column=2, sticky="nsew")  # Fill horizontally and vertically

        # Create and add tabs to the notebook using factories
        for tab_name in ["Status", "Settings", "Monitoring", "Channel Error Status", "Logs"]:
            frame = tk.Frame(self.ui_tabs, bg=DARK_BG)
            widget = tab_factories[tab_name](frame)
            widget.pack(fill='both', expand=True)
            self.ui_tabs.add(frame, text=tab_name)

        # Create and place the status bar at the bottom
        self.ui_status_bar = ttk.Label(parent, relief=tk.SUNKEN, anchor="w", background=DARKER_BG, foreground=TEXT_COLOR, font=FONT)
        self.ui_status_bar.grid(row=1, column=0, columnspan=3, sticky="ew")

        # Configure the grid for resizing behavior
        self.grid_rowconfigure(0, weight=1)  # Make row 0 expandable in DigitalFloatsApp
        self.grid_columnconfigure(2, weight=1)  # Make column 2 expandable in DigitalFloatsApp
        
        # Bind the window close event
        parent.protocol("WM_DELETE_WINDOW", self.on_closing)

        ports = self.device_client.getPortList()
        self.ui_port.setPorts(ports)
        self._process_ui_queue()

        # Connect automatically if the default port is available
        if DEFAULT_PORT in ports:
            try:
                self.device_client.connect(DEFAULT_PORT)
            except (OSError, ValueError) as e:
                logger.warning(f"Can't open {DEFAULT_PORT}: {e}")
            else:
                self.ui_port.port_list.set(DEFAULT_PORT)
                self._port = DEFAULT_PORT
        self._poll()

    def _process_ui_queue(self):
        try:
            while True:
                deliver = self._ui_queue.get_nowait()
                try:
                    deliver()
                except Exception:
                    # For example the widget was destroyed when its tab was detached
                    logger.exception("Response callback failed")
        except queue.Empty:
            pass
        self.after(UI_QUEUE_INTERVAL_MS, self._process_ui_queue)

    def _init_tab(self, name):
        """Shows the known data in a tab which was created again."""
        tab = self.tabs[name]
        if name == "Status":
            tab.setConnected(self._connected)
            if self._firmware_info:
                tab.updateFirmwareInfo(self._firmware_info)
            for movement in self._movement_history:
                tab.addMovement(movement)
        elif name == "Settings" and self._connected:
            tab.loadChannelSettings()

    def connect_to_device(self, port):
        if self.device_client.busy:
            messagebox.showwarning("Connection", "Wait until the firmware update is finished.")
            return
        if self.device_client.isConnected():
            self.device_client.disconnect()
            self._set_connected(False)
            return
        try:
            self.device_client.connect(port)
            self._port = port
        except (OSError, ValueError) as e:
            messagebox.showerror("Connection", f"Can't open port {port}:\n{e}")
        self._set_connected(self.device_client.isConnected())

    def _set_connected(self, connected):
        if connected == self._connected:
            return
        self._connected = connected
        self._poll_started = None
        self._firmware_info = None
        self._error_status = None
        self._movements.reset()
        self._led_model.clear()
        self.ui_port.setStatus(connected)
        self.tabs["Status"].setConnected(connected)
        if connected:
            self.tabs["Settings"].loadChannelSettings()
        else:
            # Release the resources also when the connection was lost
            self.device_client.disconnect()
            # Responses which were not processed yet would show the old data again
            with self._ui_queue.mutex:
                self._ui_queue.queue.clear()
            self.tabs["Monitoring"].clear()
            self.tabs["Channel Error Status"].updateErrorStatus(ErrorStatus())

    def _poll(self):
        """Reads all data periodically and checks the connection."""
        try:
            self._set_connected(self.device_client.isConnected())
            if self._connected and not self.device_client.busy:
                self._request_data()
            self._update_status_bar()
        except Exception:
            logger.exception("Polling failed")
        self.after(POLL_INTERVAL_MS, self._poll)

    def _request_data(self):
        now = time.monotonic()
        if self._poll_started is not None and now - self._poll_started < POLL_ROUND_TIMEOUT_S:
            return  # The previous round isn't finished yet
        self._poll_started = now

        command = self.device_client.command
        if self._firmware_info is None:
            command(requests.FirmwareInfoRequest(), self._on_firmware_info, POLL_TIMEOUT_S)
        command(requests.StatusDataRequest(), self._on_status, POLL_TIMEOUT_S)
        command(requests.ErrorStatusRequest(), self._on_error_status, POLL_TIMEOUT_S)
        for channel in range(NO_CHANNELS):
            command(requests.MonitoringDataRequest(channel), self._on_monitoring_data, POLL_TIMEOUT_S)

        # Colors of LEDs depend on the rudder setting. After the first reading only one channel
        # is read at once, it is enough to notice a change.
        self._settings_channel = (self._settings_channel + 1) % NO_CHANNELS
        for channel in range(NO_CHANNELS):
            if self._led_model.rudder[channel] is None or channel == self._settings_channel:
                command(requests.GetChannelSettingsRequest(channel), self._on_settings, POLL_TIMEOUT_S)

    def _on_settings(self, settings):
        self._led_model.rudder[settings.getChannel()] = settings.getRudder()

    def _on_firmware_info(self, info):
        self._firmware_info = info
        self.tabs["Status"].updateFirmwareInfo(info)

    def _on_status(self, status):
        self._led_model.update_status(status)
        self.tabs["Status"].updateStatusData(status)
        self.tabs["Monitoring"].updateStatusData(status)

    def _on_error_status(self, error_status):
        self._error_status = error_status
        self._led_model.update_errors(error_status)
        self.tabs["Channel Error Status"].updateErrorStatus(error_status)

    def _on_monitoring_data(self, data):
        self.tabs["Monitoring"].updateMonitoringData(data)
        channel = data.get('channel')
        if channel is None or channel >= NO_CHANNELS:
            return
        self._led_model.update_state(channel, data.get('state'))
        errors = self._error_status.values["errors"][channel] if self._error_status else ()
        warnings = self._error_status.values["warnings"][channel] if self._error_status else ()
        movement = self._movements.update(channel, data.get('state'), errors, warnings)
        if movement:
            self._movement_history = (self._movement_history + [movement])[-1000:]
            self.tabs["Status"].addMovement(movement)
        if channel == NO_CHANNELS - 1:
            self._poll_started = None

    def _update_status_bar(self):
        if self.device_client.busy:
            # The version changes, read it again after the update
            self._firmware_info = None
            self._led_model.clear()
            text, color = "Firmware update in progress", TEXT_COLOR
        elif not self._connected:
            text, color = "Disconnected" + (f" ({self._port})" if self._port else ""), TEXT_COLOR
        elif time.monotonic() - self.device_client.last_response_time > NO_RESPONSE_TIME_S:
            text, color = f"Connected to {self._port}, the device doesn't respond", ERROR
        else:
            version = f": {self._firmware_info.get_app_version()}" if self._firmware_info else ""
            text, color = f"Connected to {self._port}{version}", SUCCESS
        self.ui_status_bar.config(text=text, foreground=color)

    def on_closing(self):
        if self.device_client.busy and not messagebox.askyesno(
                "Firmware Update", "The firmware update is in progress. The device won't work until the firmware "
                "is uploaded again. Close anyway?"):
            return
        self.device_client.disconnect()
        self.parent.destroy()

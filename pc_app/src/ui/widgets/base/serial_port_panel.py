import tkinter as tk
from tkinter import ttk
from ui.theme import DARK_BG, DARKER_BG, BORDER_COLOR, TEXT_COLOR, SECONDARY_TEXT, FONT, HEADER_FONT

class SerialPortPanel(tk.Frame):
    def __init__(self, parent, connect_button_callback, get_ports=None):
        tk.Frame.__init__(self, parent, bg=DARK_BG)
        self.connect_button_callback = connect_button_callback
        self.get_ports = get_ports
        self.label = tk.Label(self, text="Port:", bg=DARK_BG, fg=TEXT_COLOR, font=FONT)
        self.port_list = ttk.Combobox(self, font=FONT, postcommand=self.refresh)  # The list is read when it is opened
        self.button = tk.Button(self, text="Open", command=self.button_callback,
                              bg=DARKER_BG, fg=TEXT_COLOR, font=FONT,
                              activebackground=BORDER_COLOR, activeforeground=TEXT_COLOR)
        self.label.pack(side="top", fill=tk.X)
        self.port_list.pack(side="top", fill=tk.X)
        self.button.pack(side="top", fill=tk.X)

    def refresh(self):
        if self.get_ports:
            self.setPorts(self.get_ports())

    def setPorts(self, ports):
        self.port_list['values']=ports
        # Simulator entries can be any opened terminal, so they have to be selected by the user
        real_ports = [port for port in ports if not port.startswith('sim:')]
        if not self.port_list.get() and real_ports:
            self.port_list.set(real_ports[0])
        
    def setStatus(self, connected):
        if connected:
            self.port_list['state'] = "disabled"
            self.button.configure(text="Close")
        else:
            self.port_list['state'] = "normal"
            self.button.configure(text="Open")

    def button_callback(self):
        self.connect_button_callback(self.port_list.get())
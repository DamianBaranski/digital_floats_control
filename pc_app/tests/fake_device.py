"""Simulates the device on a pseudo terminal, so it works only on Linux and macOS."""
import base64
import os
import pty
import random
import struct
import threading
import tty

from core.datatypes.firmware_info import FirmwareInfo
from core.protocol.requests import Protocol


class FakeDevice(threading.Thread):
    def __init__(self, loss=0.0, seed=1):
        super().__init__(daemon=True)
        self.master, slave = pty.openpty()
        tty.setraw(slave)
        self.port = os.ttyname(slave)
        self._slave = slave
        self.loss = loss
        self.random = random.Random(seed)
        self.bootloader = False
        self.silent = False
        self.version = 'AppBS v1.0'
        self.flash = bytearray(b'\x00' * 45056)
        self.image_size = 0  # The application starts when so many bytes are written
        self.settings = [struct.pack('<BBBBHHH', i, 1, 0, 15, 500, 1000, 0) for i in range(6)]
        self.states = [0] * 6
        self.errors = [0] * 6
        self.commands = []
        self.start()

    def unplug(self):
        os.close(self._slave)
        os.close(self.master)

    def send(self, cmd, data):
        header = bytes([ord(cmd), len(data)])
        crc = Protocol.calculate_crc(header + data)
        os.write(self.master, b'LOG: Getting x\r\n' + base64.b64encode(header + crc.to_bytes(2, 'little') + data) + b'\r\n')

    def run(self):
        buffer = b''
        while True:
            try:
                buffer += os.read(self.master, 4096)
                while b'\r' in buffer:
                    line, buffer = buffer.split(b'\r', 1)
                    self.handle(Protocol.decode_frame(line))
            except OSError:
                return

    def handle(self, frame):
        self.commands.append((frame.cmd, frame.data))
        if self.silent or self.random.random() < self.loss:
            return  # Lost request
        response = self.respond(frame.cmd, frame.data)
        if response is not None and self.random.random() >= self.loss:
            self.send(frame.cmd, response)

    def respond(self, cmd, data):
        if cmd == 'v':
            info = FirmwareInfo()
            info.values['app_version'] = 'BootBS v1.1' if self.bootloader else self.version
            return info.toByteArray()
        if self.bootloader:
            return self.write(data) if cmd == 'u' else None
        if cmd == 'r':
            self.bootloader = True
            return b''
        if cmd == 'c':
            return self.settings[data[0]]
        if cmd == 'C':
            self.settings[data[0]] = data
            return b''
        if cmd == 'm':
            return struct.pack('<IHBBB', 1, 1500, data[0], self.states[data[0]], 0)
        if cmd == 'S':
            return struct.pack('<HHIB', 125, 0, 1000, 0b01)
        if cmd == 'e':
            return bytes(self.errors) + bytes(7)
        if cmd == 'l':
            return b''
        return None

    def write(self, data):
        ptr, size = struct.unpack('<IH', data[:6])
        if ptr % 1024 == 0:
            self.flash[ptr:ptr + 1024] = b'\xff' * 1024
        old = self.flash[ptr:ptr + size]
        if old != data[6:] and set(old) != {0xFF}:
            return b'\x00'
        self.flash[ptr:ptr + size] = data[6:]
        if self.image_size and ptr + size >= self.image_size:
            self.bootloader = False
            self.version = 'AppBS v2.0'
        return b'\x01'

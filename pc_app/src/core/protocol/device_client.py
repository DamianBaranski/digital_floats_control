import serial
import serial.tools.list_ports
import threading
from collections import deque
from datetime import datetime
import time
import logging
import glob
import os
import queue
from typing import Callable, List, Optional, Tuple
from core.protocol.requests import BaseProtocolMessage, Protocol

# SIM_ENABLED: Set to 1 to enable simulator port detection, 0 to disable
SIM_ENABLED = 1

logger = logging.getLogger(__name__)

class DeviceClient:
    def __init__(self, dispatch: Optional[Callable[[Callable], None]] = None):
        """
        :param dispatch: Called from the communication thread with a function which
            delivers a response. GUI has to use it to run callbacks in the main thread.
            By default callbacks are called directly from the communication thread.
        """
        self._dispatch = dispatch or (lambda deliver: deliver())
        self._rx_buffer = b''
        self.serial = None
        self.logs = deque(maxlen=2000)  # (time, text)
        self._log_count = 0
        self._log_lock = threading.Lock()
        self.busy = False  # Set during the firmware update, no other commands should be sent
        self.last_response_time = 0.0
        self.subscriptions: List[Tuple[BaseProtocolMessage, Callable]] = []
        self.commands: 'queue.Queue[Tuple[BaseProtocolMessage, Callable, float]]' = queue.Queue()
        self._stop_flag = threading.Event()
        self._wake_flag = threading.Event()  # Set when there is a new command to send
        self.thread = None

    def getPortList(self):
        # Get regular serial ports
        ports = serial.tools.list_ports.comports()
        port_list = [
            port.device
            for port in ports
            if port.description.strip().lower() != 'n/a'
        ]
        
        # Add simulator ports (pts devices) if enabled
        if SIM_ENABLED:
            sim_ports = self._get_simulator_ports()
            port_list.extend(sim_ports)
        
        return port_list
    
    def _get_simulator_ports(self) -> List[str]:
        """Find available simulator ports (pseudo-terminals)."""
        sim_ports = []
        
        # Look for pts devices that could be simulators
        pts_pattern = '/dev/pts/*'
        for pts_path in glob.glob(pts_pattern):
            try:
                # Skip ptmx and non-numeric pts
                basename = os.path.basename(pts_path)
                if basename == 'ptmx' or not basename.isdigit():
                    continue
                    
                # Check if it's accessible (read/write)
                if os.access(pts_path, os.R_OK | os.W_OK):
                    sim_ports.append(f"sim:{pts_path}")
            except (OSError, ValueError):
                continue
        
        return sim_ports
        
    def subscribe(self, message: BaseProtocolMessage, callback: Callable):
        self.subscriptions.append((message, callback))

    def command(self, message: BaseProtocolMessage, callback: Callable, timeout: float = 2.0):
        self.commands.put((message, callback, timeout))
        self._wake_flag.set()

    def _add_logs(self, log_line: str):
        with self._log_lock:
            self.logs.append((datetime.now(), log_line.split('LOG:', 1)[-1].strip()))
            self._log_count += 1
        logger.info(f"Device log: {log_line}")

    def getLogs(self, start: int = 0):
        """Returns the number of the next message and the messages stored since the start number."""
        with self._log_lock:
            new = min(self._log_count - start, len(self.logs))
            return self._log_count, list(self.logs)[len(self.logs) - new:]

    def connect(self, port: str, baudrate: int = 115200, timeout: float = 0.1):
        if self.serial and self.serial.is_open:
            self.disconnect()

        self._stop_flag.clear()
        self._rx_buffer = b''
        
        # Handle simulator port prefix (only if SIM_ENABLED)
        actual_port = port
        if SIM_ENABLED and port.startswith('sim:'):
            actual_port = port[4:]  # Strip 'sim:' prefix
            logger.info(f"Connecting to simulator port: {actual_port}")
        
        self.serial = serial.Serial(actual_port, baudrate=baudrate, timeout=timeout)

        self.last_response_time = time.monotonic()
        if self.serial.is_open:
            self.thread = threading.Thread(target=self._thread_fn, daemon=True)  # recreate thread
            self.thread.start()
            return True
        else:
            return False
    
    def disconnect(self):
        self._stop_flag.set()
        self._wake_flag.set()
        if self.thread is not None and self.thread.is_alive():
            self.thread.join()
        if self.serial is not None:
            self.serial.close()
        # Don't send outdated commands after the next connection
        self._take_commands()
    
    def isConnected(self):
        if self.serial is not None:
            return self.serial.is_open
        else:
            return False
        
    def _take_commands(self) -> List[Tuple[BaseProtocolMessage, Callable, float]]:
        commands = []
        try:
            while True:
                commands.append(self.commands.get_nowait())
        except queue.Empty:
            return commands

    def _thread_fn(self):
        while not self._stop_flag.is_set():
            start = time.time()

            # Handle subscriptions
            for message, callback in list(self.subscriptions):
                if self._stop_flag.is_set():
                    break
                self._handle_message(message, callback)

            # Handle one-time commands
            self._wake_flag.clear()
            for message, callback, timeout in self._take_commands():
                if self._stop_flag.is_set():
                    break
                self._handle_message(message, callback, timeout)

            elapsed = time.time() - start
            logger.debug(f"Loop time: {elapsed:.3f}s")
            self._wake_flag.wait(0.1)

    def _handle_message(self, message: BaseProtocolMessage, callback: Callable, timeout: float = 2.0):
        try:
            msg = message.send_request()
            self.serial.write(msg)
            self._await_response(message, callback, timeout)
        except OSError as e:
            # serial.SerialException too, for example the USB cable was unplugged
            if not self._stop_flag.is_set():
                logger.error(f"Connection lost: {e}")
                self._stop_flag.set()
                self.serial.close()
        except Exception as e:
            logger.warning(f"Error during message handling: {e}")

    def _read_line(self) -> Optional[bytes]:
        """Returns the next not empty line or None if it isn't complete yet."""
        self._rx_buffer += self.serial.read(self.serial.in_waiting)
        while True:
            # The device sends CRLF, the simulator only CR
            ends = [pos for pos in (self._rx_buffer.find(b'\r'), self._rx_buffer.find(b'\n')) if pos >= 0]
            if not ends:
                return None
            line = self._rx_buffer[:min(ends)].strip()
            self._rx_buffer = self._rx_buffer[min(ends) + 1:]
            if line:
                return line

    def _await_response(self, message: BaseProtocolMessage, callback: Callable, timeout: float = 2.0):
        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline and not self._stop_flag.is_set():
            line = self._read_line()
            if line is None:
                time.sleep(0.01)
                continue

            if b'LOG:' in line:
                self._add_logs(line.decode(errors="ignore"))
                continue

            try:
                frame = Protocol.decode_frame(line)
            except ValueError as e:
                logger.warning(f"Ignored invalid frame: {e}")
                continue

            if not message.matches_response(frame):
                logger.warning(f"Ignored response to another request: {frame.cmd}")
                continue
            self.last_response_time = time.monotonic()

            try:
                parsed = message.parse_response(line)
            except Exception as e:
                logger.warning(f"Failed to parse response: {e}")
                return
            if parsed is not None:
                self._dispatch(lambda: callback(parsed))
            return

        if not self._stop_flag.is_set():
            logger.warning("Timeout waiting for response.")

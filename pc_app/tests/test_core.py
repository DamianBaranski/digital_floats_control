"""Run with: python -m unittest discover -s tests (from the pc_app directory)"""
import logging
import os
import queue
import struct
import sys
import tempfile
import time
import unittest
import zlib
from datetime import datetime, timedelta

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.join(BASE, 'src'), os.path.dirname(os.path.abspath(__file__))]

from core import firmware_update
from core.datatypes.channel_settings import ChannelSettings
from core.datatypes.error_status import ChannelError
from core.datatypes.monitoring_data import MonitoringData
from core.datatypes.error_status import ChannelWarning, ErrorStatus
from core.datatypes.status_data import StatusData
from core.led_model import (BLACK, BLUE, GREEN, ORANGE, RED, YELLOW, LedAssignment, LedModel)
from core.movement_tracker import MovementTracker
from core.protocol import requests
from core.protocol.device_client import DeviceClient
from core.protocol.requests import Protocol
from fake_device import FakeDevice

logging.disable(logging.CRITICAL)


def make_image(size=3000, checksum=True):
    image = bytearray(os.urandom(size))
    struct.pack_into('<II', image, 0, 0x20005000, 0x08005101)
    struct.pack_into('<II', image, 28, size if checksum else 0, 0)
    if checksum:
        struct.pack_into('<I', image, 32, zlib.crc32(image))
    return bytes(image)


class DatatypesTest(unittest.TestCase):
    def test_settings_do_not_change_after_conversion(self):
        for value in range(0, 65536, 7):
            data = struct.pack('<BBBBHHH', 2, 0x55, 1, 15, value, value, value)
            settings = ChannelSettings()
            settings.fromByteArray(data)
            self.assertEqual(settings.toByteArray(), data)

    def test_high_current_is_positive(self):
        data = MonitoringData()
        data.fromByteArray(struct.pack('<IHBBB', 1, 35000, 0, 2, 0))
        self.assertEqual(data.getCurrent(), '35.00 A')


class ProtocolTest(unittest.TestCase):
    def test_invalid_frames(self):
        valid = requests.MonitoringDataRequest(3).send_request()
        self.assertEqual(Protocol.decode_frame(valid).data, b'\x03')
        for frame in (b'', b'QQ==', valid[:-3], b'*' + valid[1:], b'A' + valid[1:]):
            with self.assertRaises(ValueError):
                Protocol.decode_frame(frame)

    def test_response_of_another_channel_does_not_match(self):
        frame = Protocol.OutData('m', struct.pack('<IHBBB', 1, 0, 2, 0, 0))
        self.assertTrue(requests.MonitoringDataRequest(2).matches_response(frame))
        self.assertFalse(requests.MonitoringDataRequest(3).matches_response(frame))
        self.assertFalse(requests.StatusDataRequest().matches_response(frame))


class MovementTrackerTest(unittest.TestCase):
    def setUp(self):
        self.tracker = MovementTracker()
        self.now = datetime(2026, 1, 1)

    def update(self, state, errors=(), warnings=()):
        self.now += timedelta(seconds=1)
        return self.tracker.update(0, state, errors, warnings, self.now)

    def test_success(self):
        self.assertIsNone(self.update('UP'))
        self.assertIsNone(self.update('MOVING'))
        self.assertIsNone(self.update('MOVING'))
        movement = self.update('DOWN')
        self.assertEqual((movement.action, movement.duration, movement.status), ('Deploy', 2.0, 'Success'))
        self.assertIsNone(self.update('DOWN'))

    def test_timeout_is_reported_once(self):
        self.update('DOWN')
        self.update('MOVING')
        movement = self.update('MOVING', errors={ChannelError.MOVEMENT_TIMEOUT_ERROR})
        self.assertEqual((movement.action, movement.status), ('Retract', 'Timeout'))
        self.assertIsNone(self.update('MOVING', errors={ChannelError.MOVEMENT_TIMEOUT_ERROR}))

    def test_warning_and_unknown_start(self):
        self.assertIsNone(self.update('MOVING'))
        self.assertIsNone(self.update('UP'))
        self.update('MOVING', warnings={'any'})
        self.assertEqual(self.update('DOWN').status, 'Warning')


class LedModelTest(unittest.TestCase):
    GEAR = 2
    RUDDER = 0

    def setUp(self):
        self.leds = LedModel()
        self.leds.rudder[:] = [True, True, False, False, False, False]
        self.errors = ErrorStatus()
        self.status()

    def status(self, gear=False, rudder=False, test=False, uptime=0, now=0.0):
        data = StatusData()
        data.fromByteArray(struct.pack('<HHIB', 0, 0, uptime, gear | rudder << 1 | test << 2))
        self.leds.update_status(data, now)

    def blink(self, channel):
        """Colors in the first and in the second half of the period."""
        return self.leds.colors(0.1)[channel], self.leds.colors(0.3)[channel]

    def test_end_positions(self):
        for state, gear_switch, gear, rudder in (('UP', False, BLUE, GREEN), ('UP', True, BLUE, GREEN),
                                                 ('DOWN', False, GREEN, BLUE), ('DOWN', True, GREEN, YELLOW)):
            self.leds.update_state(self.GEAR, state)
            self.leds.update_state(self.RUDDER, state)
            self.status(gear=gear_switch)
            self.assertEqual(self.blink(self.GEAR), (gear, gear))
            self.assertEqual(self.blink(self.RUDDER), (rudder, rudder))

    def test_moving_shows_the_target(self):
        self.leds.update_state(self.GEAR, 'MOVING')
        self.leds.update_state(self.RUDDER, 'MOVING')
        self.assertEqual(self.blink(self.GEAR), (BLACK, BLUE))
        self.assertEqual(self.blink(self.RUDDER), (BLACK, GREEN))
        self.errors.set(self.GEAR, ChannelWarning.OVER_CURRENT_WARNING)
        self.leds.update_errors(self.errors)
        self.status(gear=True, rudder=True)
        self.assertEqual(self.blink(self.GEAR), (ORANGE, GREEN))
        self.assertEqual(self.blink(self.RUDDER), (BLACK, YELLOW))

    def test_error_and_synchronization(self):
        self.leds.update_state(self.GEAR, 'UP')
        self.errors.set(self.GEAR, ChannelError.OVER_CURRENT_ERROR)
        self.leds.update_errors(self.errors)
        self.assertEqual(self.blink(self.GEAR), (RED, BLACK))
        self.status(uptime=250)
        self.assertEqual(self.blink(self.GEAR), (BLACK, RED))

    def test_off_without_current_data(self):
        self.leds.update_state(self.GEAR, 'UP')
        self.assertEqual(self.leds.colors(1.0)[self.GEAR], BLUE)
        self.assertEqual(self.leds.colors(3.0), [BLACK] * 6)

    def test_test_button_shows_codes(self):
        self.errors.set(0, ChannelError.ENDSTOP_SHORT_CIRCUIT)         # 2 red blinks
        self.errors.set(3, ChannelWarning.MOVEMENT_TIMEOUT)            # 1 yellow blink
        self.leds.update_errors(self.errors)
        shown = []
        for step in range(400):
            now = step * 0.05
            self.status(test=True, now=now)
            colors = [(i, c) for i, c in enumerate(self.leds.colors(now)) if c]
            if not shown or shown[-1] != colors:
                shown.append(colors)
        lit = [c[0] for c in shown if c]
        self.assertEqual(lit[:6], [(0, RED), (0, RED), (3, YELLOW), (0, RED), (0, RED), (3, YELLOW)])

    def test_assignment(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, 'config.json')
            assignment = LedAssignment(path)
            self.assertEqual(assignment.channels(self.leds.rudder),
                             {'RUDDER': [0, 1], 'FL': [2], 'FR': [3], 'RL': [4], 'RR': [5]})
            with self.assertRaises(ValueError):
                assignment.select({'FL': 5, 'FR': 5})
            assignment.select({'FL': 5, 'FR': 4, 'RL': None, 'RR': 2})
            self.assertEqual(LedAssignment(path).channels(self.leds.rudder),
                             {'RUDDER': [0, 1], 'FL': [5], 'FR': [4], 'RL': [], 'RR': [2]})


class DeviceClientTest(unittest.TestCase):
    def connect(self, **kwargs):
        device = FakeDevice(**kwargs)
        client = DeviceClient()
        client.connect(device.port)
        self.addCleanup(client.disconnect)
        return device, client

    def test_command_queued_from_callback(self):
        _, client = self.connect()
        results = queue.Queue()
        client.command(requests.StatusDataRequest(),
                       lambda _: client.command(requests.MonitoringDataRequest(5), results.put))
        self.assertEqual(results.get(timeout=2).get('channel'), 5)

    def test_logs(self):
        _, client = self.connect()
        self.assertIsNotNone(firmware_update.request(client, requests.StatusDataRequest(), 1))
        number, logs = client.getLogs()
        self.assertEqual([text for _, text in logs], ['Getting x'])
        self.assertEqual(client.getLogs(number), (number, []))
        for _ in range(client.logs.maxlen + 5):
            client._add_logs('LOG: y')
        self.assertEqual(len(client.getLogs(number)[1]), client.logs.maxlen)

    def test_lost_connection(self):
        device, client = self.connect()
        device.unplug()
        client.command(requests.StatusDataRequest(), lambda _: None)
        deadline = time.monotonic() + 3
        while client.isConnected() and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertFalse(client.isConnected())


class FirmwareUpdateTest(unittest.TestCase):
    def test_check_image(self):
        image = make_image()
        self.assertTrue(firmware_update.check_image(image))
        self.assertFalse(firmware_update.check_image(make_image(checksum=False)))
        damaged = bytearray(image)
        damaged[2000] ^= 1
        for wrong in (b'', image[:20], b'text' * 100, bytes(damaged), image[:-1], image + bytes(45056)):
            with self.assertRaises(ValueError):
                firmware_update.check_image(wrong)

    def update(self, loss):
        image = make_image()
        device = FakeDevice(loss=loss)
        device.image_size = len(image)
        client = DeviceClient()
        client.connect(device.port)
        self.addCleanup(client.disconnect)
        self.assertIsNotNone(firmware_update.enter_bootloader(client))
        self.assertTrue(firmware_update.upload(client, image))
        self.assertEqual(device.flash[:len(image)], image)
        info = firmware_update.wait_for_version(client, 'AppBS', 5)
        self.assertEqual(info.get_app_version(), 'AppBS v2.0')

    def test_update(self):
        self.update(0)

    def test_update_with_lost_frames(self):
        self.update(0.05)


if __name__ == '__main__':
    unittest.main()

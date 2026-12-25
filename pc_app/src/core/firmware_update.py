"""Firmware update over the serial port, used by the GUI and by utils/firmware_uploader.py."""
import queue
import struct
import time
import zlib

from core.protocol import requests

BOOTLOADER_NAME = "BootBS"
APPLICATION_NAME = "AppBS"
MAX_FIRMWARE_SIZE = 44 * 1024
CHUNK_SIZE = 128
PAGE_SIZE = 1024  # The bootloader erases a page when its first chunk is received
MAX_RETRIES = 5


class UpdateCancelled(Exception):
    pass


def check_image(data: bytes):
    """Checks a firmware image. Raises ValueError if it can't be uploaded.

    :return: False if the image has no checksum (built before tools/sign_image.py was added).
    """
    if not 0 < len(data) <= MAX_FIRMWARE_SIZE:
        raise ValueError(f"Wrong firmware size: {len(data)} bytes, the maximum is {MAX_FIRMWARE_SIZE}")
    if len(data) < 36:
        raise ValueError("The file is too short to be a firmware image")

    stack, reset = struct.unpack_from('<II', data, 0)
    size, crc = struct.unpack_from('<II', data, 28)
    if stack >> 16 != 0x2000 or not 0x08005000 <= reset < 0x08005000 + MAX_FIRMWARE_SIZE:
        raise ValueError("The file isn't a firmware image of this device (floats_bs.bin)")
    if size == 0 and crc == 0:
        return False
    if size != len(data) or crc != zlib.crc32(data[:32] + bytes(4) + data[36:]):
        raise ValueError("The firmware file is damaged (wrong checksum)")
    return True


def request(device, message, timeout):
    """Sends the message and returns the response or None after the timeout."""
    responses = queue.Queue()
    device.command(message, responses.put, timeout=timeout)
    try:
        return responses.get(timeout=timeout + 0.5)
    except queue.Empty:
        return None


def wait_for_version(device, name, timeout):
    """Waits until the application or the bootloader responds and returns its FirmwareInfo."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        info = request(device, requests.FirmwareInfoRequest(), 0.3)
        if info is not None and info.get_app_version().startswith(name):
            return info
        time.sleep(0.05)
    return None


def enter_bootloader(device, timeout=10):
    """Resets the device until the bootloader responds. It waits only 1s for commands."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        info = request(device, requests.FirmwareInfoRequest(), 0.3)
        if info is None:
            continue
        if info.get_app_version().startswith(BOOTLOADER_NAME):
            return info
        request(device, requests.ResetDeviceRequest(), 0.3)
    return None


def upload(device, data, progress=lambda position: None):
    """Uploads the firmware. A lost chunk is sent again, after a write error the whole page.

    The progress callback can raise UpdateCancelled to stop the upload.
    """
    position = 0
    retries = 0
    while position < len(data):
        chunk = data[position:position + CHUNK_SIZE]
        result = request(device, requests.UploadFirmwareRequest(chunk, position), 0.5)
        if result:
            position += len(chunk)
            if position % PAGE_SIZE == 0:
                retries = 0
        else:
            retries += 1
            if retries > MAX_RETRIES:
                return False
            if result is False:
                position -= position % PAGE_SIZE
        progress(position)
    return True

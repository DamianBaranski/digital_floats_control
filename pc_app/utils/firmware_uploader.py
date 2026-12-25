import os
import queue
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))

from core.protocol.device_client import DeviceClient
from core.protocol import requests
from tqdm import tqdm

BOOTLOADER_NAME = "BootBS"
MAX_FIRMWARE_SIZE = 44 * 1024
CHUNK_SIZE = 128
PAGE_SIZE = 1024  # The bootloader erases a page when its first chunk is received
MAX_RETRIES = 5


def request(device, message, timeout):
    """Sends the message and returns the response or None after the timeout."""
    responses = queue.Queue()
    device.command(message, responses.put, timeout=timeout)
    try:
        return responses.get(timeout=timeout + 0.5)
    except queue.Empty:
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
        print(f"Current firmware: {info.get_app_version()}, resetting the device...")
        request(device, requests.ResetDeviceRequest(), 0.3)
    return None


def upload(device, data, progress=lambda position: None):
    """Uploads the firmware. A lost chunk is sent again, after a write error the whole page."""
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


def main():
    """Main function to handle firmware upload process."""
    if len(sys.argv) < 3:
        print("Usage: python firmware_uploader.py <COM_PORT> <FIRMWARE_FILE>")
        sys.exit(1)

    port_name, file_name = sys.argv[1], sys.argv[2]

    # Check the file before the device is touched
    try:
        with open(file_name, 'rb') as file:
            data = file.read()
    except OSError as e:
        print(f"Error reading firmware file: {e}")
        sys.exit(1)
    if not 0 < len(data) <= MAX_FIRMWARE_SIZE:
        print(f"Wrong firmware size: {len(data)} bytes, the maximum is {MAX_FIRMWARE_SIZE}")
        sys.exit(1)

    device = DeviceClient()
    device.connect(port_name)
    try:
        bootloader = enter_bootloader(device)
        if bootloader is None:
            print("The bootloader doesn't respond.")
            sys.exit(1)
        print(f"Bootloader: {bootloader}")

        with tqdm(total=len(data), desc="Uploading", unit="B", unit_scale=True) as pbar:
            def progress(position):
                pbar.n = position
                pbar.refresh()

            success = upload(device, data, progress)
    finally:
        device.disconnect()

    if not success:
        print("Upload failed, the device stays in the bootloader. Run the upload again.")
        sys.exit(1)
    print("Upload finished.")


if __name__ == "__main__":
    main()

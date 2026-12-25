import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))

from core import firmware_update
from core.protocol.device_client import DeviceClient
from tqdm import tqdm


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
        if not firmware_update.check_image(data):
            print("Warning: the image has no checksum, the bootloader can't verify it.")
    except (OSError, ValueError) as e:
        print(f"Error reading firmware file: {e}")
        sys.exit(1)

    device = DeviceClient()
    device.connect(port_name)
    try:
        print("Resetting the device...")
        bootloader = firmware_update.enter_bootloader(device)
        if bootloader is None:
            print("The bootloader doesn't respond.")
            sys.exit(1)
        print(f"Bootloader: {bootloader}")

        with tqdm(total=len(data), desc="Uploading", unit="B", unit_scale=True) as pbar:
            def progress(position):
                pbar.n = position
                pbar.refresh()

            success = firmware_update.upload(device, data, progress)
    finally:
        device.disconnect()

    if not success:
        print("Upload failed. Run the upload again.")
        sys.exit(1)
    print("Upload finished.")


if __name__ == "__main__":
    main()

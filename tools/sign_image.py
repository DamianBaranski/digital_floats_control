"""Stores the size and the CRC-32 of the application in its binary image.

The values are placed in the reserved entries 7 and 8 of the vector table and are
checked by the bootloader (Bootloader::isApplicationValid) before the application starts.
"""
import struct
import sys
import zlib

SIZE_OFFSET = 7 * 4
CRC_OFFSET = 8 * 4
MAX_SIZE = 44 * 1024


def sign(image: bytes) -> bytes:
    data = bytearray(image)
    data.extend(b'\xff' * (-len(data) % 4))
    if len(data) > MAX_SIZE:
        raise ValueError(f"Image too big: {len(data)} of {MAX_SIZE} bytes")
    struct.pack_into('<II', data, SIZE_OFFSET, len(data), 0)
    struct.pack_into('<I', data, CRC_OFFSET, zlib.crc32(data))
    return bytes(data)


if __name__ == '__main__':
    with open(sys.argv[1], 'rb') as file:
        signed = sign(file.read())
    with open(sys.argv[1], 'wb') as file:
        file.write(signed)
    print(f"Signed {sys.argv[1]}: {len(signed)} bytes")

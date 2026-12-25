#ifndef CRC_H
#define CRC_H

#include <cstddef>
#include <cstdint>

/// @brief CRC helpers shared by the protocol, the settings storage and the bootloader.
class Crc
{
public:
    /// @brief CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF). Pass the previous result as crc to continue.
    static uint16_t crc16(const uint8_t *data, size_t len, uint16_t crc = 0xFFFF)
    {
        for (size_t i = 0; i < len; i++)
        {
            crc ^= static_cast<uint16_t>(data[i] << 8);
            for (int bit = 0; bit < 8; bit++)
            {
                crc = static_cast<uint16_t>((crc & 0x8000) ? (crc << 1) ^ 0x1021 : crc << 1);
            }
        }
        return crc;
    }

    /// @brief Standard CRC-32 (same as zlib.crc32). Pass the previous result as crc to continue.
    static uint32_t crc32(const uint8_t *data, size_t len, uint32_t crc = 0)
    {
        static const uint32_t table[16] = {
            0x00000000, 0x1DB71064, 0x3B6E20C8, 0x26D930AC, 0x76DC4190, 0x6B6B51F4, 0x4DB26158, 0x5005713C,
            0xEDB88320, 0xF00F9344, 0xD6D6A3E8, 0xCB61B38C, 0x9B64C2B0, 0x86D3D2D4, 0xA00AE278, 0xBDBDF21C};
        crc = ~crc;
        for (size_t i = 0; i < len; i++)
        {
            crc = table[(crc ^ data[i]) & 0x0F] ^ (crc >> 4);
            crc = table[(crc ^ (data[i] >> 4)) & 0x0F] ^ (crc >> 4);
        }
        return ~crc;
    }
};

#endif // CRC_H

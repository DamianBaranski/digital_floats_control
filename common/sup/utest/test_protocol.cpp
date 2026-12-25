#include <gtest/gtest.h>
#include <string>
#include <vector>
#include "../protocol.h"

namespace {

typedef Protocol<160, 3> TestProtocol;

std::string makeFrame(char cmd, const std::vector<uint8_t> &data)
{
    std::vector<uint8_t> frame = {static_cast<uint8_t>(cmd), static_cast<uint8_t>(data.size())};
    uint16_t crc = Crc::crc16(data.data(), data.size(), Crc::crc16(frame.data(), 2));
    frame.push_back(crc & 0xFF);
    frame.push_back(crc >> 8);
    frame.insert(frame.end(), data.begin(), data.end());
    std::vector<char> encoded(Base64::encodedSize(frame.size()));
    Base64::encode(frame.data(), frame.size(), encoded.data());
    return encoded.data();
}

// Doubles the received byte
bool doubleHandler(const uint8_t &in, uint8_t &out, size_t &outlen)
{
    out = in * 2;
    outlen = 1;
    return true;
}

} // namespace

TEST(CrcTest, KnownValues)
{
    const uint8_t data[] = {'1', '2', '3', '4', '5', '6', '7', '8', '9'};
    EXPECT_EQ(Crc::crc16(data, sizeof(data)), 0x29B1);
    EXPECT_EQ(Crc::crc32(data, sizeof(data)), 0xCBF43926u);
    EXPECT_EQ(Crc::crc32(data + 4, 5, Crc::crc32(data, 4)), 0xCBF43926u);
}

TEST(ProtocolTest, RegisterCommands)
{
    TestProtocol protocol;
    EXPECT_TRUE(protocol.registerCmd('A', doubleHandler));
    EXPECT_FALSE(protocol.registerCmd('A', doubleHandler));
    EXPECT_TRUE(protocol.registerCmd('B', doubleHandler));
    EXPECT_TRUE(protocol.registerCmd('C', doubleHandler));
    EXPECT_FALSE(protocol.registerCmd('D', doubleHandler));
}

TEST(ProtocolTest, ProcessValidCommand)
{
    TestProtocol protocol;
    protocol.registerCmd('A', doubleHandler);
    char out[32];
    ASSERT_TRUE(protocol.process(makeFrame('A', {21}).c_str(), out, sizeof(out)));
    EXPECT_EQ(makeFrame('A', {42}), out);
}

TEST(ProtocolTest, RejectsEveryCorruptedCharacter)
{
    TestProtocol protocol;
    int calls = 0;
    protocol.registerCmd('A', [&](const uint8_t &, uint8_t &, size_t &) { calls++; return true; });
    const std::string valid = makeFrame('A', {1, 2, 3, 4, 5});
    char out[32];
    for (size_t i = 0; i < valid.size(); i++)
    {
        for (char c : std::string("*A/=z"))
        {
            std::string frame = valid;
            if (frame[i] == c)
            {
                continue;
            }
            frame[i] = c;
            EXPECT_FALSE(protocol.process(frame.c_str(), out, sizeof(out))) << frame;
        }
    }
    EXPECT_EQ(calls, 0);
}

TEST(ProtocolTest, RejectsMalformedInput)
{
    TestProtocol protocol;
    protocol.registerCmd('A', doubleHandler);
    char out[32];
    EXPECT_FALSE(protocol.process("", out, sizeof(out)));
    EXPECT_FALSE(protocol.process("=", out, sizeof(out)));
    EXPECT_FALSE(protocol.process("==", out, sizeof(out)));
    EXPECT_FALSE(protocol.process("QQ==", out, sizeof(out)));
    EXPECT_FALSE(protocol.process(std::string(400, 'A').c_str(), out, sizeof(out)));
    EXPECT_FALSE(protocol.process(makeFrame('X', {1}).c_str(), out, sizeof(out)));
}

TEST(ProtocolTest, HandlerFailure)
{
    TestProtocol protocol;
    protocol.registerCmd('A', [](const uint8_t &, uint8_t &, size_t &) { return false; });
    char out[32];
    EXPECT_FALSE(protocol.process(makeFrame('A', {1}).c_str(), out, sizeof(out)));
}

TEST(ProtocolTest, OutputBufferHasToFitTheHeader)
{
    TestProtocol protocol;
    protocol.registerCmd('A', doubleHandler);
    // 5 bytes are encoded as 8 characters and the terminator
    char out[9];
    EXPECT_FALSE(protocol.process(makeFrame('A', {1}).c_str(), out, 8));
    EXPECT_TRUE(protocol.process(makeFrame('A', {1}).c_str(), out, 9));
}

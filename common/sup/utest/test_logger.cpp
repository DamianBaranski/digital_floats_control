#include <gtest/gtest.h>
#include <string>
#include "../logger.h"

UartStream *UartStream::mInstance = nullptr;

namespace {

class FakeUart : public IUart
{
public:
    bool send(const uint8_t *data, std::size_t len) override
    {
        if (busy)
        {
            return false;
        }
        busy = true;
        current.assign(reinterpret_cast<const char *>(data), len);
        return true;
    }
    // The worst case: the last byte is still being sent, but the register is empty
    bool isSending() const override { return false; }
    void registerTxCallback(std::function<void()> callback) override { tx = callback; }
    void registerRxCallback(std::function<void(uint8_t)> callback) override { rx = callback; }

    void completeAll()
    {
        while (busy)
        {
            wire += current;
            busy = false;
            tx();
        }
    }
    void receive(const std::string &data)
    {
        for (char c : data)
        {
            rx(c);
        }
    }

    std::function<void()> tx;
    std::function<void(uint8_t)> rx;
    std::string wire, current;
    bool busy = false;
};

} // namespace

TEST(UartStreamTest, PrintDuringTransmissionIsNotLost)
{
    FakeUart uart;
    UartStream stream(uart);
    stream.print("first ");
    stream.print("second ");
    stream.print("third");
    uart.completeAll();
    EXPECT_EQ(uart.wire, "first second third");
}

TEST(UartStreamTest, FullTxBufferDoesNotLookEmpty)
{
    FakeUart uart;
    UartStream stream(uart);
    stream.print(std::string(1023, 'a').c_str());
    stream.print("b"); // Doesn't fit
    uart.completeAll();
    EXPECT_EQ(uart.wire, std::string(1023, 'a'));
}

TEST(UartStreamTest, ReadLines)
{
    FakeUart uart;
    UartStream stream(uart);
    char line[8];
    uart.receive("one\rtwo\rthr");
    ASSERT_TRUE(stream.readLine(line, sizeof(line), 0));
    EXPECT_STREQ(line, "one");
    ASSERT_TRUE(stream.readLine(line, sizeof(line), 0));
    EXPECT_STREQ(line, "two");
    EXPECT_FALSE(stream.readLine(line, sizeof(line), 0));
    uart.receive("ee\r");
    ASSERT_TRUE(stream.readLine(line, sizeof(line), 0));
    EXPECT_STREQ(line, "three");
}

TEST(UartStreamTest, TooLongLineIsDropped)
{
    FakeUart uart;
    UartStream stream(uart);
    char line[8];
    uart.receive("123456789\r1234567\r");
    ASSERT_TRUE(stream.readLine(line, sizeof(line), 0));
    EXPECT_STREQ(line, "");
    ASSERT_TRUE(stream.readLine(line, sizeof(line), 0));
    EXPECT_STREQ(line, "1234567");
}

TEST(UartStreamTest, RecoversFromRxOverflow)
{
    FakeUart uart;
    UartStream stream(uart);
    char line[8];
    uart.receive(std::string(2000, 'x') + "\r");
    int lines = 0;
    while (stream.readLine(line, sizeof(line), 0))
    {
        ASSERT_LT(++lines, 10);
    }
    uart.receive("ok\r");
    ASSERT_TRUE(stream.readLine(line, sizeof(line), 0));
    EXPECT_STREQ(line, "ok");
}

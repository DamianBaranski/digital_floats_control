// Runs the real application logic with simulated hardware
#include <unistd.h>
#include <gtest/gtest.h>
#include <cstdint>
#include <cstring>
#include <map>

// sleep() from bsp.h conflicts with the one from unistd.h, so use another name
// here and keep the symbol which is expected by the application
void bspSleep(uint32_t time_ms) asm("_Z5sleepj");
#define sleep bspSleep
#include "application.h"

UartStream *UartStream::mInstance = nullptr;

namespace {

uint32_t gTimeUs;

struct FakeI2c : II2cMaster
{
    std::map<uint8_t, uint8_t> outputs, inputs;
    std::map<uint8_t, uint16_t> adc;
    std::map<uint8_t, bool> broken;

    bool write(uint8_t addr, const uint8_t *data, uint8_t) override
    {
        if (broken[addr]) return false;
        outputs[addr] = *data;
        return true;
    }
    bool read(uint8_t addr, uint8_t *data, uint8_t) override
    {
        if (broken[addr]) return false;
        *data = inputs[addr];
        return true;
    }
    bool writeRegister(uint8_t, uint8_t, const uint8_t *, uint8_t) override { return true; }
    bool readRegister(uint8_t addr, uint8_t, uint8_t *data, uint8_t) override
    {
        if (broken[addr]) return false;
        data[0] = adc[addr] >> 8;
        data[1] = adc[addr] & 0xFF;
        return true;
    }
    bool isDeviceReady(uint8_t) const override { return true; }
};

struct FakeGpio : IGpio
{
    bool state = false;
    using IGpio::set;
    void set(bool s) override { state = s; }
    bool get() const override { return state; }
};

struct FakeUart : IUart
{
    std::function<void()> tx;
    bool send(const uint8_t *, std::size_t) override { return false; }
    bool isSending() const override { return false; }
    void registerTxCallback(std::function<void()>) override {}
    void registerRxCallback(std::function<void(uint8_t)>) override {}
};

struct FakeLeds : IPwmDma
{
    bool start(uint16_t *, size_t) override { return true; }
};

struct FakeAdc : IAdc
{
    uint16_t value = 0;
    void startConversion() override {}
    uint16_t readValue() const override { return value; }
};

uint8_t gFlash[8192];
int gErases;
struct FakeFlash : IFlash
{
    bool erase(uint32_t address, size_t) override { gErases++; memset(gFlash + address, 0xFF, 4096); return true; }
    bool write(uint32_t address, const uint8_t *data, size_t size) override { memcpy(gFlash + address, data, size); return true; }
    bool read(uint32_t address, uint8_t *data, size_t size) override { memcpy(data, gFlash + address, size); return true; }
    size_t getSectorSize() override { return 4096; }
};

int gResets;
std::map<uint8_t, uint8_t> gOutputsAtReset;
constexpr uint16_t cZeroCurrent = 2048;

} // namespace

// Fake board support package
Bsp::Bsp()
{
    i2cBusRelays.reset(new FakeI2c);
    i2cBusCurrent.reset(new FakeI2c);
    uartBus.reset(new FakeUart);
    testSwitch.reset(new FakeGpio);
    ldgSwitch.reset(new FakeGpio);
    rudSwitch.reset(new FakeGpio);
    leds.reset(new FakeLeds);
    extFlash.reset(new FakeFlash);
    pwr_voltage.reset(new FakeAdc);
    testSwitch->set(true); // Not pressed
}
void Bsp::reset()
{
    gResets++;
    gOutputsAtReset = static_cast<FakeI2c &>(*i2cBusRelays).outputs;
}
void Bsp::startWatchdog() {}
void Bsp::feedWatchdog() {}
void Bsp::getUniqueId(uint32_t (&id)[3]) const { id[0] = 0xFFFFFFFF; id[1] = 0x12AB; id[2] = 0x11; }
void sleep(uint32_t time_ms) { gTimeUs += time_ms * 1000; }
uint32_t getTime() { gTimeUs += 100; return gTimeUs / 1000; }

class ApplicationTest : public ::testing::Test
{
protected:
    // Channel 2 is a landing gear channel: expander 0x21, second motor, sensor 0x54
    static constexpr size_t cCh = 2;
    static constexpr uint8_t cExpander = 0x21, cSensor = 0x54;
    static constexpr uint8_t cRight = 0x40, cLeft = 0x80, cUp = 0x04, cDown = 0x08;

    void SetUp() override
    {
        gTimeUs = 0;
        gErases = gResets = 0;
        memset(gFlash, 0xFF, sizeof(gFlash)); // Default settings
        for (uint8_t a : {0x50, 0x51, 0x52, 0x54, 0x55, 0x5a}) current().adc[a] = cZeroCurrent;
    }
    void start()
    {
        stream.reset(new UartStream(*bsp.uartBus));
        app.reset(new Application(bsp));
    }
    void run(uint32_t ms)
    {
        for (uint32_t end = gTimeUs / 1000 + ms; gTimeUs / 1000 < end;) app->spin();
    }
    FakeI2c &relays() { return static_cast<FakeI2c &>(*bsp.i2cBusRelays); }
    FakeI2c &current() { return static_cast<FakeI2c &>(*bsp.i2cBusCurrent); }
    uint8_t motor() { return relays().outputs[cExpander] & (cRight | cLeft); }
    bool error(ChannelError e) { return app->mState.mErrors.isSet(cCh, e); }
    void settingsChanged()
    {
        app->mState.mActionRequest.mSaveSettings = true;
        app->mState.mActionRequest.mApplySettings = true;
        app->mState.mActionRequest.mSettingsTime = app->mState.mSystem.mUptime;
    }

    Bsp bsp;
    std::unique_ptr<UartStream> stream;
    std::unique_ptr<Application> app;
};

TEST_F(ApplicationTest, MotorFollowsSwitchAndStopsAtLimit)
{
    start();
    run(100);
    EXPECT_EQ(motor(), cLeft);
    relays().inputs[cExpander] = cUp;
    run(100);
    EXPECT_EQ(motor(), 0);
    bsp.ldgSwitch->set(true);
    run(100);
    EXPECT_EQ(motor(), cRight);
    relays().inputs[cExpander] = cDown;
    run(100);
    EXPECT_EQ(motor(), 0);
}

TEST_F(ApplicationTest, DisabledChannelDoesNotMove)
{
    start();
    run(100);
    ASSERT_NE(motor(), 0);
    app->mState.mChannelSettings[cCh].enable = false; // Also stops a running motor
    settingsChanged();
    run(100);
    EXPECT_EQ(motor(), 0);
}

TEST_F(ApplicationTest, InverseMotorSwapsRelays)
{
    start();
    app->mState.mChannelSettings[cCh].inverse_motor = true;
    settingsChanged();
    run(100);
    EXPECT_EQ(motor(), cRight);
    relays().inputs[cExpander] = cUp;
    run(100);
    EXPECT_EQ(motor(), 0);
}

TEST_F(ApplicationTest, MovementTimeoutStopsMotorUntilSwitchChange)
{
    start();
    run(14000);
    EXPECT_NE(motor(), 0);
    run(2000);
    EXPECT_EQ(motor(), 0);
    EXPECT_TRUE(error(ChannelError::MOVEMENT_TIMEOUT_ERROR));
    run(20000);
    EXPECT_EQ(motor(), 0);
    bsp.ldgSwitch->set(true);
    run(100);
    EXPECT_EQ(motor(), cRight);
    EXPECT_FALSE(error(ChannelError::MOVEMENT_TIMEOUT_ERROR));
}

TEST_F(ApplicationTest, TimeoutIsMeasuredFromTheMotorStart)
{
    start();
    relays().inputs[cExpander] = cUp;
    run(60000);
    relays().inputs[cExpander] = 0; // The gear moved away from the limit switch
    run(1000);
    EXPECT_EQ(motor(), cLeft);
    EXPECT_FALSE(error(ChannelError::MOVEMENT_TIMEOUT_ERROR));
}

TEST_F(ApplicationTest, OverCurrentIsClearedOnlyByItsOwnSwitch)
{
    start();
    run(100);
    current().adc[cSensor] = cZeroCurrent + 200; // 3.7A, the limit is 1A
    run(100);
    EXPECT_EQ(motor(), 0);
    current().adc[cSensor] = cZeroCurrent;
    bsp.testSwitch->set(false);
    run(100);
    bsp.testSwitch->set(true);
    bsp.rudSwitch->set(true);
    run(100);
    EXPECT_EQ(motor(), 0);
    EXPECT_TRUE(error(ChannelError::OVER_CURRENT_ERROR));
    bsp.ldgSwitch->set(true);
    run(100);
    EXPECT_EQ(motor(), cRight);
}

TEST_F(ApplicationTest, SensorFailureStopsMotor)
{
    start();
    run(100);
    current().broken[cSensor] = true;
    run(50);
    EXPECT_NE(motor(), 0); // Short failures are tolerated
    run(200);
    EXPECT_EQ(motor(), 0);
    EXPECT_TRUE(error(ChannelError::CURRENT_SENSOR_ERROR));
    EXPECT_EQ(relays().outputs[0x20] & 0xF0, 0xA0); // Other channels still work
    current().broken[cSensor] = false;
    run(100);
    EXPECT_EQ(motor(), 0);
    bsp.ldgSwitch->set(true);
    run(100);
    EXPECT_EQ(motor(), cRight);
}

TEST_F(ApplicationTest, FailedCalibrationIsRepeated)
{
    current().broken[cSensor] = true;
    start();
    run(1000);
    EXPECT_EQ(motor(), 0);
    current().broken[cSensor] = false;
    run(100);
    EXPECT_NE(motor(), 0);
    EXPECT_EQ(app->mState.mMonitoringData[cCh].current, 0);
}

TEST_F(ApplicationTest, SettingsAreSavedOnceAfterMotorsStop)
{
    start();
    run(100);
    gErases = 0;
    settingsChanged();
    run(5000);
    EXPECT_EQ(gErases, 0);
    for (uint8_t a : {0x20, 0x21, 0x22}) relays().inputs[a] = 0x05;
    run(1000);
    EXPECT_EQ(gErases, 1);
}

TEST_F(ApplicationTest, SettingsAreAppliedWithoutReset)
{
    start();
    relays().inputs[cExpander] = cUp;
    run(100);
    app->mState.mChannelSettings[cCh].rudder = true;
    settingsChanged();
    bsp.rudSwitch->set(true);
    run(100);
    EXPECT_EQ(motor(), cRight);
}

TEST_F(ApplicationTest, ResetSwitchesRelaysOff)
{
    start();
    run(100);
    ASSERT_NE(motor(), 0);
    app->mState.mActionRequest.mDeviceReset = true;
    app->spin();
    EXPECT_EQ(gResets, 1);
    for (uint8_t a : {0x20, 0x21, 0x22}) EXPECT_EQ(gOutputsAtReset[a], 0x0F);
}

TEST_F(ApplicationTest, SettingsStorage)
{
    start(); // Stores the defaults
    app->mState.mChannelSettings[cCh].timeout = 77;
    app->mChannelsSettings.save();
    app->mState.mChannelSettings[cCh].timeout = 0;
    EXPECT_TRUE(app->mChannelsSettings.load());
    EXPECT_EQ(app->mState.mChannelSettings[cCh].timeout, 77);

    uint8_t *crc = gFlash + 4096 + sizeof(State::ChannelSettings);
    uint8_t backup[2] = {crc[0], crc[1]};
    crc[0] = crc[1] = 0; // Written by the older firmware
    EXPECT_TRUE(app->mChannelsSettings.load());
    memcpy(crc, backup, 2);
    gFlash[4100] ^= 1;
    EXPECT_FALSE(app->mChannelsSettings.load());
    memset(gFlash, 0, sizeof(gFlash)); // Memory not responding
    EXPECT_FALSE(app->mChannelsSettings.load());
}

TEST_F(ApplicationTest, TestButtonShowsErrorCodeOfFirstChannel)
{
    current().broken[0x5a] = true; // Sensor of channel 0
    start();
    run(300);
    bsp.testSwitch->set(false);

    // CURRENT_SENSOR_ERROR is the 5th error, ADC_COMMUNICATION_ERROR the 4th warning
    int red = 0, yellow = 0;
    uint32_t previous = Colors::BLACK;
    for (int i = 0; i < 600; i++)
    {
        run(20);
        uint32_t color = app->mLeds.getColor(0);
        if (color != previous)
        {
            red += color == Colors::RED;
            yellow += color == Colors::YELLOW;
        }
        previous = color;
        if (yellow == 4)
        {
            break;
        }
    }
    EXPECT_EQ(red, 5);
    EXPECT_EQ(yellow, 4);
}

TEST_F(ApplicationTest, SerialNumber)
{
    start();
    EXPECT_STREQ(app->mState.mSystem.mSerialNumber, "00000010000012AB");
}

TEST_F(ApplicationTest, PowerVoltage)
{
    start();
    static_cast<FakeAdc &>(*bsp.pwr_voltage).value = 1700; // 12.48V
    run(20);
    EXPECT_EQ(app->mState.mSystem.mPowerVoltage, 125);
}

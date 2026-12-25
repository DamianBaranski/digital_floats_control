#ifndef BSP_H
#define BSP_H

#include "iadc.h"
#include "igpio.h"
#include "ii2c_master.h"
#include "iuart.h"
#include "ipwm.h"
#include "ipwm_dma.h"
#include "ispi.h"
#include "iflash.h"
#include <memory>

/// @class Bsp
/// @brief Board Support Package (BSP) class.
///
/// This class provides the initialization and management of hardware resources 
class Bsp {
public:
    /// @brief Constructor for the Bsp class.
    ///
    /// Initializes the Bsp instance.
    Bsp();

    void reset();

    /// @brief Starts the independent watchdog. It can't be stopped until the next reset.
    void startWatchdog();

    /// @brief Has to be called periodically, otherwise the watchdog resets the device.
    void feedWatchdog();

    /// @brief Reads the 96-bit unique identifier of the MCU.
    void getUniqueId(uint32_t (&id)[3]) const;

    /// @brief Unique pointer to an I2C master interface.
    ///
    /// This pointer is used to manage the I2C bus.
    std::unique_ptr<II2cMaster> i2cBusRelays;

    /// @brief Unique pointer to an I2C master interface.
    ///
    /// This pointer is used to manage the I2C bus.
    std::unique_ptr<II2cMaster> i2cBusCurrent;

    /// @brief Unique pointer to a UART interface.
    ///
    /// This pointer is used to manage the UART bus.
    std::unique_ptr<IUart> uartBus;

    std::unique_ptr<IGpio> testSwitch;
    std::unique_ptr<IGpio> ldgSwitch;
    std::unique_ptr<IGpio> rudSwitch;
    std::unique_ptr<IPwmDma> leds;
    std::unique_ptr<IFlash> extFlash;
    std::unique_ptr<IPwm> buzzer;
    std::unique_ptr<IAdc> pwr_voltage;
private:
    /// @brief Unique pointer to the GPIO pin used for SDA.
    ///
    /// This pointer is used to manage the SDA GPIO pin.
    std::unique_ptr<IGpio> mSdaPin1;

    /// @brief Unique pointer to the GPIO pin used for SCL.
    ///
    /// This pointer is used to manage the SCL GPIO pin.
    std::unique_ptr<IGpio> mSclPin1;

    /// @brief Unique pointer to the GPIO pin used for SDA.
    ///
    /// This pointer is used to manage the SDA GPIO pin.
    std::unique_ptr<IGpio> mSdaPin2;

    /// @brief Unique pointer to the GPIO pin used for SCL.
    ///
    /// This pointer is used to manage the SCL GPIO pin.
    std::unique_ptr<IGpio> mSclPin2;

    /// @brief Unique pointer to the GPIO pin used for RX.
    ///
    /// This pointer is used to manage the RX GPIO pin.
    std::unique_ptr<IGpio> mRxPin;

    /// @brief Unique pointer to the GPIO pin used for TX.
    ///
    /// This pointer is used to manage the TX GPIO pin.
    std::unique_ptr<IGpio> mTxPin;

    std::unique_ptr<IGpio> mLedDataPin;

    std::unique_ptr<IGpio> mSpiClk;

    std::unique_ptr<IGpio> mSpiMosi;

    std::unique_ptr<IGpio> mSpiMiso;

    std::unique_ptr<ISpi> mSpi;

    std::unique_ptr<IGpio> mSpiCsPin;

    std::unique_ptr<IGpio> mBuzzerPin;

    std::unique_ptr<IGpio> mAdcPin;

    /// @brief Initializes the clock for the board.
    ///
    /// This method sets up the necessary clock configuration for the board.
    void initClock();
};

void sleep(uint32_t time_ms);
uint32_t getTime();
#endif // BSP_H
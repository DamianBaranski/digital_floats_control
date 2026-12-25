#include "adc121c.h"
#include <cmath>

#pragma GCC push_options
#pragma GCC optimize ("O0")

#define ADC121C_REG_RESULT     0x00
#define ADC121C_REG_ALERT      0x01
#define ADC121C_REG_CONFIG     0x02

Adc121c::Adc121c(II2cMaster* i2c, uint8_t address)
    : mI2c(i2c), mAddress(address), mCalibrationOffset(0), mCalibrated(false) {
    }

bool Adc121c::readRaw(uint16_t &value) {
    if(mI2c == nullptr) {
        return false;
    }

    uint16_t buffer;
    if(!mI2c->readRegister(mAddress, ADC121C_REG_RESULT, reinterpret_cast<uint8_t*>(&buffer), sizeof(buffer))) {
        return false;
    }
    value = swapBytes(buffer) & 0x0FFF; // The upper bits are the alert flag and reserved
    return true;
}

bool Adc121c::read(float &value) {
    uint16_t buffer;
    if(!mCalibrated || !readRaw(buffer)) {
        return false;
    }
    buffer = std::abs(buffer - mCalibrationOffset); // Apply calibration offset
    value = calculateCurrent(buffer);
    return true;
}

void Adc121c::setI2c(II2cMaster* i2c){
    mI2c=i2c;
}

void Adc121c::setAddress(uint8_t address) {
    mAddress=address;
}

bool Adc121c::readConfig(uint8_t& config) {
    (void) config; // Suppress unused variable warning
    /*
    volatile bool done = false;
    volatile bool success = false;
    if(mI2c == nullptr) {
        return false;
    }

    if (!mI2c->readRegister(mAddress, ADC121C_REG_CONFIG, &config, sizeof(config), [&](bool ret) {
        success = ret;
        done = true;
    })) {
        return false;
    }

    while (!done) {
    }

    if (!success)
        return false;
*/
    return true;
}

bool Adc121c::connectionTest() const {
    if (mI2c == nullptr) {
        return false;
    }
    // Check if the device is ready by attempting to read the configuration register
    return mI2c->isDeviceReady(mAddress);
}

bool Adc121c::calibrate() {
    static constexpr uint32_t cSamples = 8;
    uint32_t sum = 0;

    for(uint32_t i = 0; i < cSamples; i++) {
        uint16_t sample;
        if(!readRaw(sample)) {
            return false;
        }
        sum += sample;
    }

    mCalibrationOffset = sum / cSamples;
    mCalibrated = true;
    return true;
}

bool Adc121c::writeConfig(uint8_t config) {
/*
    volatile bool done = false;
    volatile bool success = false;
    if(mI2c == nullptr) {
        return false;
    }

    if (!mI2c->writeRegister(mAddress, ADC121C_REG_CONFIG, &config, sizeof(config), [&](bool ret) {
        success = ret;
        done = true;
    })) {
        return false;
    }

    while (!done) {
    }

    return success;
    */
   return true;
}

uint16_t Adc121c::swapBytes(uint16_t value) const {
    return (value << 8) | (value >> 8);
}

float Adc121c::calculateCurrent(uint16_t adc) {
    static constexpr float curentScale = 0.044; // 44mV/A
    static constexpr float adcScale = 3.3f/4096.0f; // 12-bit ADC scale
    static constexpr float adcToCurrent = adcScale/curentScale; // Convert ADC value to current
    float value = adc*adcToCurrent; // scale
    return value;
}

#pragma GCC pop_options
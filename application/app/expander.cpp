#include "expander.h"
//#pragma GCC push_options
//#pragma GCC optimize ("O0")

Expander::Expander(II2cMaster &i2c)
    : mI2c(i2c), mAddr(0), mPcf(i2c), mData(0), mToWrite(cPcfCfg), mOperationSuccessful(false) {
}

bool Expander::update() {
    mToWrite = cPcfCfg;
    return mPcf.read(mData);
}

uint8_t Expander::read() {
    return mData;
}

bool Expander::write() {
    return mPcf.write(mToWrite);
}

    void Expander::setMotor(uint8_t channel, bool enable, bool dir) {
        uint8_t mask = 0;
        uint8_t both = 0;
        if(channel == 0) {
            mask = dir?cMotor1RightDirMask:cMotor1LeftDirMask;
            both = cMotor1RightDirMask | cMotor1LeftDirMask;
        } else if(channel == 1) {
            mask = dir?cMotor2RightDirMask:cMotor2LeftDirMask;
            both = cMotor2RightDirMask | cMotor2LeftDirMask;
        }

        // Never leave the opposite direction switched on
        mToWrite &= ~both;
        if(enable) {
            mToWrite |= mask;
        }
        mToWrite |= cPcfCfg; // Ensure configuration bits are preserved
    }

    //#pragma GCC pop_options
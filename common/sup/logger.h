#ifndef LOGGER_H
#define LOGGER_H

#include "iuart.h"
#include "ring_buffer.h"
#include <cassert>
#include <cstring>
#include <cstdio>



class UartStream {
    public:
        UartStream(IUart &uart):mUart(uart), mLinesReceived(0), mLinesRead(0), mSending(0), mTxBusy(false) {
            if(mInstance) {
                assert("Cannot create second instance");
            }
            mInstance = this;
            mUart.registerTxCallback([this](){this->txCompleted();});
            mUart.registerRxCallback([this](uint8_t data){this->rxCompleted(data);});
        }

        void print(const char* str) {
            std::size_t len = strlen(str);
            mTxBuffer.push(reinterpret_cast<const uint8_t*>(str), len);
            send();
        }

        static UartStream *getInstance() {
            if(!mInstance) {
                assert("UartStream is not created");
            }
            return mInstance;
        }

        /// Reads one '\r' terminated line. The result is always null terminated.
        /// Lines which do not fit into the buffer are dropped and returned as empty.
        bool readLine(char *buff, size_t buff_size, size_t readed) {
            (void) readed;
            if(mLinesReceived == mLinesRead) {
                if(mRxBuffer.full()) {
                    // Garbage without a line ending, drop it to be able to receive again
                    mRxBuffer.remove(mRxBuffer.size());
                }
                return false;
            }

            size_t len = 0;
            bool tooLong = false;
            while(!mRxBuffer.empty()) {
                char c = mRxBuffer.pop();
                if(c == '\r') {
                    mLinesRead = mLinesRead + 1;
                    buff[tooLong ? 0 : len] = 0;
                    return true;
                }
                if(len + 1 < buff_size) {
                    buff[len++] = c;
                } else {
                    tooLong = true;
                }
            }
            return false;
        }

    private:
    void txCompleted(){
        mTxBuffer.remove(mSending);
        mSending = 0;
        mTxBusy = false;
        if(!mTxBuffer.empty()) {
            send();
        }
    }

    void rxCompleted(uint8_t data){
        // Count only the line endings which are really stored in the buffer
        if(mRxBuffer.push(data) && data=='\r') {
            mLinesReceived = mLinesReceived + 1;
        }
    }

    void send() {
        // mSending must not change until the ongoing transfer is completed
        if(mTxBusy || mUart.isSending() || mTxBuffer.empty()) {
            return;
        }
        mTxBusy = true;
        mSending = mTxBuffer.chunkSize();
        if(!mUart.send(mTxBuffer.front(), mSending)) {
            mSending = 0;
            mTxBusy = false;
        }
    }

    IUart &mUart;
    volatile size_t mLinesReceived; ///< Written only by the RX interrupt
    volatile size_t mLinesRead;     ///< Written only by the main loop
    volatile size_t mSending;
    volatile bool mTxBusy;
    static UartStream *mInstance;
    RingBuffer<uint8_t, 1024> mTxBuffer;
    RingBuffer<char, 1024> mRxBuffer;



};


class Logger {
    public:
    Logger(){};
    ~Logger(){operator<<("\r\n");}
    Logger& operator<<(const char* str) {
        UartStream::getInstance()->print(str);
        return *this;
    }
    Logger& operator<<(char c) {
        char tmp[2] = {};
        tmp[0] = c;
        UartStream::getInstance()->print(tmp);
        return *this;
    }

    Logger& operator<<(int value) {
        char buffer[12]; // Enough to hold all int values including negative sign
        snprintf(buffer, sizeof(buffer), "%d", value);
        UartStream::getInstance()->print(buffer);
        return *this;
    }

    Logger& operator<<(uint32_t value) {
        operator<<(static_cast<int>(value));
        return *this;
    }

    Logger& operator<<(size_t value) {
        operator<<(static_cast<int>(value));
        return *this;
    }
};

#define LOG Logger() << "LOG: "

#endif
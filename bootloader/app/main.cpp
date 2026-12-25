#include "bootloader.h"
#include "bsp.h"
#include "logger.h"

UartStream *UartStream::mInstance = nullptr;

int main() {
    Bsp bsp;
    UartStream logStream(*bsp.uartBus);
    LOG << BOOTLOADER_VER;

    Bootloader bootloader;
    Protocol<1024, 10> protocol;
    bootloader.registerCommands(protocol);

    char inBuff[1024] = {};
    char outBuff[256] = {};

    while (true) {
        if (!bootloader.isWaiting()) {
            if (bootloader.isApplicationValid()) {
                break;
            }
            // Stay in the bootloader, so the firmware can be uploaded again
            LOG << "Invalid Application, waiting for firmware";
            bootloader.restartWaiting();
        }
        if (UartStream::getInstance()->readLine(inBuff, sizeof(inBuff), 0)) {
            if (protocol.process(inBuff, outBuff, sizeof(outBuff))) {
                Logger() << outBuff;
            }
        }
        sleep(1);
    }

    bootloader.gotoApplication();
    return 0;
}

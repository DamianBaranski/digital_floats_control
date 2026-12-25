#include "bootloader.h"
#include "protocol_datatypes/firmware_chunk.h"
#include "protocol_datatypes/firmware_info.h"
#include "crc.h"
#include "stm32f1xx_hal.h"

#pragma GCC push_options
#pragma GCC optimize ("Og")

void Bootloader::registerCommands(Protocol<1024, 10> &protocol) {
    // Register 'v' command to retrieve bootloader version
    protocol.registerCmd('v', [&](const uint8_t &in, uint8_t &out, size_t &outlen) {
        return this->sendBootloaderVersion(in, out, outlen);
    });
    
    // Register 'u' command to handle firmware updates
    protocol.registerCmd('u', [&](const uint8_t &in, uint8_t &out, size_t &outlen) {
        return this->updateFirmware(in, out, outlen);
    });
    
    // Initialize wait timer for bootloader-to-application transition
    mTime = getTime();
}

bool Bootloader::isApplicationValid() {
    static constexpr size_t cStackIdx = 0;
    static constexpr size_t cResetIdx = 1;
    static constexpr size_t cSizeIdx = 7;  // Reserved vector table entries
    static constexpr size_t cCrcIdx = 8;
    const volatile uint32_t *vectors = reinterpret_cast<const volatile uint32_t *>(ETX_APP_START_ADDRESS);

    uint32_t stack = vectors[cStackIdx];
    uint32_t reset = vectors[cResetIdx];
    if (stack <= SRAM_BASE || stack > SRAM_BASE + 20U * 1024U ||
        reset < ETX_APP_START_ADDRESS || reset >= ETX_APP_START_ADDRESS + ETX_APP_MAX_SIZE) {
        return false;
    }

    uint32_t size = vectors[cSizeIdx];
    uint32_t crc = vectors[cCrcIdx];
    if (size == 0 && crc == 0) {
        return true;  // Image without the checksum
    }
    if (size <= (cCrcIdx + 1) * sizeof(uint32_t) || size > ETX_APP_MAX_SIZE) {
        return false;
    }

    // The checksum is calculated as if its own field was zero
    const uint8_t *image = reinterpret_cast<const uint8_t *>(ETX_APP_START_ADDRESS);
    const uint8_t zero[sizeof(uint32_t)] = {};
    const size_t crcOffset = cCrcIdx * sizeof(uint32_t);
    uint32_t calculated = Crc::crc32(image, crcOffset);
    calculated = Crc::crc32(zero, sizeof(zero), calculated);
    calculated = Crc::crc32(image + crcOffset + sizeof(zero), size - crcOffset - sizeof(zero), calculated);
    return calculated == crc;
}

void Bootloader::restartWaiting() {
    mTime = getTime();
}

void Bootloader::gotoApplication() {
    LOG << "Gonna Jump to Application...";
    sleep(100);  // Brief delay before jump

    const volatile uint32_t *vectors = reinterpret_cast<const volatile uint32_t *>(ETX_APP_START_ADDRESS);
    uint32_t stack = vectors[0];
    uint32_t reset = vectors[1];

    // Leave the hardware as after a reset. A pending interrupt would be handled
    // by the application before it is initialized.
    __disable_irq();
    SysTick->CTRL = 0;
    __HAL_RCC_USART1_FORCE_RESET();
    __HAL_RCC_USART1_RELEASE_RESET();
    for (size_t i = 0; i < 2; i++) {  // STM32F103 has 43 interrupts
        NVIC->ICER[i] = 0xFFFFFFFF;
        NVIC->ICPR[i] = 0xFFFFFFFF;
    }
    SCB->ICSR = SCB_ICSR_PENDSTCLR_Msk | SCB_ICSR_PENDSVCLR_Msk;
    SCB->VTOR = ETX_APP_START_ADDRESS;
    __DSB();
    __ISB();

    // No C code is allowed between changing the stack pointer and the jump
    __asm volatile(
        "msr msp, %0 \n"
        "cpsie i     \n"
        "bx %1       \n"
        : : "r"(stack), "r"(reset));
    __builtin_unreachable();
}

bool Bootloader::sendBootloaderVersion(const uint8_t &in, uint8_t &out, size_t &outlen) {
    LOG << "Getting bootloader version";
    FirmwareInfo &firmwareInfo = reinterpret_cast<FirmwareInfo&>(out);
    strcpy(firmwareInfo.app_version, BOOTLOADER_VER);
    strcpy(firmwareInfo.build_date, __DATE__);
    strcpy(firmwareInfo.build_time, __TIME__);
    strcpy(firmwareInfo.git_commit, GIT_COMMIT);
    
    outlen = sizeof(firmwareInfo);
    return true;
}

bool Bootloader::updateFirmware(const uint8_t &in, uint8_t &out, size_t &outlen) {
    // Reset the wait timer each time we receive an update command
    mTime = getTime();

    // Cast input and output buffers to the appropriate request/response structures
    const UpdateFirmwareRequest &updateFirmware = reinterpret_cast<const UpdateFirmwareRequest&>(in);
    UpdateFirmwareResponse &outResponse = reinterpret_cast<UpdateFirmwareResponse&>(out);

    // Set the output length to the size of a boolean (results)
    outlen = sizeof(outResponse.result);
    outResponse.result = false;

    // Never write outside of the application area
    if (updateFirmware.len > sizeof(updateFirmware.data) || updateFirmware.ptr >= ETX_APP_MAX_SIZE ||
        updateFirmware.len > ETX_APP_MAX_SIZE - updateFirmware.ptr) {
        return true;
    }

    // Check if we're at the beginning of a sector to erase it before writing
    if ((updateFirmware.ptr % mFlash.getSectorSize()) == 0) {
        // Erase 1 sector at the calculated address
        if (!mFlash.erase(ETX_APP_START_ADDRESS + updateFirmware.ptr, 1)) {
            return true;
        }
    }
    
    const uint32_t address = ETX_APP_START_ADDRESS + updateFirmware.ptr;
    auto isWritten = [&]() {
        return memcmp(reinterpret_cast<const void *>(address), updateFirmware.data, updateFirmware.len) == 0;
    };

    // The chunk is sent again when the response was lost, flash can't be programmed twice
    outResponse.result = isWritten() ||
                         (mFlash.write(address, updateFirmware.data, updateFirmware.len) && isWritten());
    return true;
}

bool Bootloader::isWaiting() {
    // Return true if we're still within the waiting period
    // This checks if current time is less than (mTime + cWaitTime)
    return (mTime + cWaitTime > getTime());
}

#pragma GCC pop_options
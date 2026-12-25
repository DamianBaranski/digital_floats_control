#include "bsp.h"
#include "stm32f1xx_hal.h"
#include "gpio.h"
#include "i2c_master.h"
#include "uart.h"

Bsp::Bsp()
{
  HAL_Init();
  __HAL_RCC_AFIO_CLK_ENABLE();
  __HAL_RCC_PWR_CLK_ENABLE();
	initClock();
  relaysOff();
	mRxPin.reset(new Gpio(GPIOA, GPIO_PIN_9, GPIO_MODE_AF_PP, GPIO_NOPULL, 0));
	mTxPin.reset(new Gpio(GPIOA, GPIO_PIN_10, GPIO_MODE_INPUT, GPIO_NOPULL, 0));
  uartBus.reset(new Uart(USART1, 115200));

  ledPin.reset(new Gpio(GPIOC, GPIO_PIN_13, GPIO_MODE_OUTPUT_PP, GPIO_NOPULL, 0));
  ledPin->reset();
}

// The bus is used only once, so it is driven by GPIO instead of adding the I2C driver
static void i2cDelay()
{
  for (volatile int i = 0; i < 10; i = i + 1) {
  }
}

static void i2cSet(uint16_t pin, bool state)
{
  HAL_GPIO_WritePin(GPIOB, pin, state ? GPIO_PIN_SET : GPIO_PIN_RESET);
  i2cDelay();
}

void Bsp::relaysOff()
{
  static constexpr uint16_t cScl = GPIO_PIN_6;
  static constexpr uint16_t cSda = GPIO_PIN_7;
  static constexpr uint8_t cAddresses[] = {0x20, 0x21, 0x22};
  static constexpr uint8_t cRelaysOff = 0x0F; // Lower bits are inputs, upper bits are relays

  __HAL_RCC_GPIOB_CLK_ENABLE();
  HAL_GPIO_WritePin(GPIOB, cScl | cSda, GPIO_PIN_SET);
  GPIO_InitTypeDef gpio = {};
  gpio.Pin = cScl | cSda;
  gpio.Mode = GPIO_MODE_OUTPUT_OD;
  gpio.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(GPIOB, &gpio);

  // Finish a transfer interrupted by the reset
  for (int i = 0; i < 9; i++) {
    i2cSet(cScl, false);
    i2cSet(cScl, true);
  }

  for (uint8_t address : cAddresses) {
    // Start
    i2cSet(cSda, true);
    i2cSet(cScl, true);
    i2cSet(cSda, false);
    i2cSet(cScl, false);

    const uint8_t frame[] = {static_cast<uint8_t>(address << 1), cRelaysOff};
    for (uint8_t byte : frame) {
      for (int bit = 7; bit >= 0; bit--) {
        i2cSet(cSda, byte & (1 << bit));
        i2cSet(cScl, true);
        i2cSet(cScl, false);
      }
      // ACK
      i2cSet(cSda, true);
      i2cSet(cScl, true);
      i2cSet(cScl, false);
    }

    // Stop
    i2cSet(cSda, false);
    i2cSet(cScl, true);
    i2cSet(cSda, true);
  }

  HAL_GPIO_DeInit(GPIOB, cScl | cSda);
}

void Bsp::reset()
{
  NVIC_SystemReset();
}

void Bsp::initClock()
{
	  RCC_OscInitTypeDef RCC_OscInitStruct = {0};
  RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};

  /** Initializes the RCC Oscillators according to the specified parameters
  * in the RCC_OscInitTypeDef structure.
  */
  RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSI;
  RCC_OscInitStruct.HSIState = RCC_HSI_ON;
  RCC_OscInitStruct.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;
  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_NONE;
  HAL_RCC_OscConfig(&RCC_OscInitStruct);

  /** Initializes the CPU, AHB and APB buses clocks
  */
  RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK|RCC_CLOCKTYPE_SYSCLK
                              |RCC_CLOCKTYPE_PCLK1|RCC_CLOCKTYPE_PCLK2;
  RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_HSI;
  RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;
  RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV1;
  RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV1;
  HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_0);
}

extern "C"
{
  void defaultHandler() {
    NVIC_SystemReset();
  }

  void SysTick_Handler()
  {
    HAL_IncTick();
    HAL_SYSTICK_IRQHandler();
  }
  
  void NMI_Handler(void) __attribute__((weak, alias("defaultHandler")));
  void HardFault_Handler(void) __attribute__((weak, alias("defaultHandler")));
  void MemManage_Handler(void) __attribute__((weak, alias("defaultHandler")));
  void BusFault_Handler(void) __attribute__((weak, alias("defaultHandler")));
  void UsageFault_Handler(void) __attribute__((weak, alias("defaultHandler")));
  void SVC_Handler(void) __attribute__((weak, alias("defaultHandler")));
  void DebugMon_Handler(void) __attribute__((weak, alias("defaultHandler")));
  void PendSV_Handler(void) __attribute__((weak, alias("defaultHandler")));
  void WWDG_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void PVD_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void TAMPER_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void RTC_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void FLASH_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void RCC_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void EXTI0_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void EXTI1_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void EXTI2_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void EXTI3_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void EXTI4_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void DMA1_Channel1_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void DMA1_Channel2_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void DMA1_Channel3_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void DMA1_Channel4_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void DMA1_Channel5_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void DMA1_Channel6_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void ADC1_2_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void USB_HP_CAN1_TX_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void USB_LP_CAN1_RX0_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void CAN1_RX1_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void CAN1_SCE_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void EXTI9_5_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void TIM1_BRK_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void TIM1_UP_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void TIM1_TRG_COM_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void TIM1_CC_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void TIM2_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void TIM3_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void TIM4_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void I2C1_EV_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void I2C1_ER_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void I2C2_EV_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void I2C2_ER_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void SPI1_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void SPI2_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void USART2_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void USART3_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void EXTI15_10_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void RTC_Alarm_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
  void USBWakeUp_IRQHandler(void) __attribute__((weak, alias("defaultHandler")));
}

void sleep(uint32_t time_ms) {
    HAL_Delay(time_ms);
}

uint32_t getTime() {
  return HAL_GetTick();
}
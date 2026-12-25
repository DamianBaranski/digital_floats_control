add_unit_test(TARGET_NAME utest_application
    SOURCES
        test_application.cpp
        ../app/application.cpp
        ../app/control_channel.cpp
        ../app/expander.cpp
        ../app/uart_communication.cpp
        ../../common/drivers/adc121c.cpp
        ../../common/drivers/pcf8574.cpp
        ../../common/sup/base64.cpp
    INCLUDES
        ../app
        ../bsp/stm32f103
        ../../common/drivers
        ../../common/sup
        ../../common/itf/hal
        ../../common/itf/drivers)

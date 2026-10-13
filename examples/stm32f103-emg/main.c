#include "sys.h"
#include "delay.h"
#include "usart.h"
#include "emg.h"

/* STM32F103C8, 8 MHz HSE. See EMG_README.txt for wiring and modes. */
int main(void)
{
    SystemCoreClockUpdate();
    NVIC_PriorityGroupConfig(NVIC_PriorityGroup_2);
    delay_init();
    uart_init(EMG_UART_BAUDRATE);
    /* This ADC demo is transmit-only; dongle commands are not implemented. */
    USART_ITConfig(USART1, USART_IT_RXNE, DISABLE);
    if (!EMG_Init()) {
        printf("ERROR: EMG init failed; check clock/ADC/DMA.\r\n");
        while (1) {}
    }
    /* No startup text in EMG2 mode: the stream contains binary packets only. */
    while (1) {
        EMG_Process();
    }
}


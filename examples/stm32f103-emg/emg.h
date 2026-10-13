#ifndef AAW_EMG_H
#define AAW_EMG_H

#include "stm32f10x.h"

#define EMG_MODE_TELEPLOT 0
#define EMG_MODE_EMG2     1
#ifndef EMG_OUTPUT_MODE
#define EMG_OUTPUT_MODE EMG_MODE_TELEPLOT
#endif

#define EMG_UART_BAUDRATE 921600UL
#define EMG_SAMPLE_RATE_HZ 1000U
#define EMG_ADC_VDDA_MV 3300UL /* Replace with measured VDDA for calibration. */

/* Watch these variables in the debugger. No hidden sample loss. */
extern volatile uint32_t emg_dropped_samples;
extern volatile uint32_t emg_dma_errors;

int EMG_Init(void);
void EMG_Process(void);

#endif


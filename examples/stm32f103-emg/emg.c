#include "emg.h"
#include "delay.h"
#include "usart.h"
#include "stm32f10x_adc.h"
#include "stm32f10x_dma.h"
#include "stm32f10x_tim.h"

#if EMG_OUTPUT_MODE != EMG_MODE_TELEPLOT && EMG_OUTPUT_MODE != EMG_MODE_EMG2
#error Invalid EMG_OUTPUT_MODE
#endif

#define RING_SIZE 256U
#define RING_MASK (RING_SIZE - 1U)
#define BATCH_SIZE 50U

typedef struct {
    uint16_t signal;
    uint16_t reference;
    uint32_t index;
} Sample;

/* Two ADC scan sequences, each ordered PA0 then PA1. */
static volatile uint16_t dma_samples[4];
static volatile Sample ring[RING_SIZE];
static volatile uint32_t head;
static volatile uint32_t tail;
static uint32_t next_index;
volatile uint32_t emg_dropped_samples;
volatile uint32_t emg_dma_errors;

static void enqueue(uint32_t offset)
{
    uint32_t next = (head + 1U) & RING_MASK;
    uint32_t index = next_index++;
    if (next == tail) {
        ++emg_dropped_samples;
        return;
    }
    ring[head].signal = dma_samples[offset];
    ring[head].reference = dma_samples[offset + 1U];
    ring[head].index = index;
    __DMB();
    head = next;
}

void DMA1_Channel1_IRQHandler(void)
{
    if (DMA_GetITStatus(DMA1_IT_TE1) != RESET) {
        DMA_ClearITPendingBit(DMA1_IT_GL1);
        TIM_Cmd(TIM3, DISABLE);
        DMA_Cmd(DMA1_Channel1, DISABLE);
        ++emg_dma_errors;
        return;
    }
    /* Both flags together mean service was delayed too long to trust the
       circular buffer. Stop instead of silently publishing overwritten data. */
    if (DMA_GetITStatus(DMA1_IT_HT1) != RESET &&
        DMA_GetITStatus(DMA1_IT_TC1) != RESET) {
        DMA_ClearITPendingBit(DMA1_IT_GL1);
        TIM_Cmd(TIM3, DISABLE);
        DMA_Cmd(DMA1_Channel1, DISABLE);
        ++emg_dma_errors;
        return;
    }
    if (DMA_GetITStatus(DMA1_IT_HT1) != RESET) {
        DMA_ClearITPendingBit(DMA1_IT_HT1);
        enqueue(0);
    }
    if (DMA_GetITStatus(DMA1_IT_TC1) != RESET) {
        DMA_ClearITPendingBit(DMA1_IT_TC1);
        enqueue(2);
    }
}

int EMG_Init(void)
{
    GPIO_InitTypeDef gpio;
    ADC_InitTypeDef adc;
    DMA_InitTypeDef dma;
    TIM_TimeBaseInitTypeDef timer;
    NVIC_InitTypeDef nvic;
    RCC_ClocksTypeDef clocks;
    uint32_t timer_clock;
    uint32_t timeout;

    RCC_GetClocksFreq(&clocks);
    timer_clock = clocks.PCLK1_Frequency;
    if (clocks.PCLK1_Frequency != clocks.HCLK_Frequency)
        timer_clock *= 2U;
    /* Existing board clock configuration: 72 MHz SYSCLK from 8 MHz HSE. */
    if (clocks.SYSCLK_Frequency != 72000000UL ||
        timer_clock % 1000000UL != 0U)
        return 0;

    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA | RCC_APB2Periph_ADC1, ENABLE);
    RCC_AHBPeriphClockCmd(RCC_AHBPeriph_DMA1, ENABLE);
    RCC_APB1PeriphClockCmd(RCC_APB1Periph_TIM3, ENABLE);
    RCC_ADCCLKConfig(RCC_PCLK2_Div6); /* 12 MHz, below the 14 MHz ADC limit. */

    gpio.GPIO_Pin = GPIO_Pin_0 | GPIO_Pin_1;
    gpio.GPIO_Mode = GPIO_Mode_AIN;
    gpio.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_Init(GPIOA, &gpio);

    TIM_DeInit(TIM3);
    TIM_TimeBaseStructInit(&timer);
    timer.TIM_Prescaler = (uint16_t)(timer_clock / 1000000UL - 1U);
    timer.TIM_Period = 1000000UL / EMG_SAMPLE_RATE_HZ - 1U;
    timer.TIM_CounterMode = TIM_CounterMode_Up;
    TIM_TimeBaseInit(TIM3, &timer);
    TIM_SelectOutputTrigger(TIM3, TIM_TRGOSource_Update);
    TIM_ClearFlag(TIM3, TIM_FLAG_Update);

    DMA_DeInit(DMA1_Channel1);
    DMA_StructInit(&dma);
    dma.DMA_PeripheralBaseAddr = (uint32_t)&ADC1->DR;
    dma.DMA_MemoryBaseAddr = (uint32_t)dma_samples;
    dma.DMA_DIR = DMA_DIR_PeripheralSRC;
    dma.DMA_BufferSize = 4;
    dma.DMA_PeripheralInc = DMA_PeripheralInc_Disable;
    dma.DMA_MemoryInc = DMA_MemoryInc_Enable;
    dma.DMA_PeripheralDataSize = DMA_PeripheralDataSize_HalfWord;
    dma.DMA_MemoryDataSize = DMA_MemoryDataSize_HalfWord;
    dma.DMA_Mode = DMA_Mode_Circular;
    dma.DMA_Priority = DMA_Priority_High;
    DMA_Init(DMA1_Channel1, &dma);
    DMA_ITConfig(DMA1_Channel1, DMA_IT_HT | DMA_IT_TC | DMA_IT_TE, ENABLE);

    ADC_DeInit(ADC1);
    ADC_StructInit(&adc);
    adc.ADC_Mode = ADC_Mode_Independent;
    adc.ADC_ScanConvMode = ENABLE;
    adc.ADC_ContinuousConvMode = DISABLE;
    adc.ADC_ExternalTrigConv = ADC_ExternalTrigConv_T3_TRGO;
    adc.ADC_DataAlign = ADC_DataAlign_Right;
    adc.ADC_NbrOfChannel = 2;
    ADC_Init(ADC1, &adc);
    ADC_RegularChannelConfig(ADC1, ADC_Channel_0, 1, ADC_SampleTime_239Cycles5);
    ADC_RegularChannelConfig(ADC1, ADC_Channel_1, 2, ADC_SampleTime_239Cycles5);
    ADC_Cmd(ADC1, ENABLE);
    delay_us(10);
    ADC_ResetCalibration(ADC1);
    timeout = 1000000UL;
    while (ADC_GetResetCalibrationStatus(ADC1) != RESET) {
        if (--timeout == 0U) return 0;
    }
    ADC_StartCalibration(ADC1);
    timeout = 1000000UL;
    while (ADC_GetCalibrationStatus(ADC1) != RESET) {
        if (--timeout == 0U) return 0;
    }

    nvic.NVIC_IRQChannel = DMA1_Channel1_IRQn;
    nvic.NVIC_IRQChannelPreemptionPriority = 0;
    nvic.NVIC_IRQChannelSubPriority = 0;
    nvic.NVIC_IRQChannelCmd = ENABLE;
    NVIC_Init(&nvic);
    DMA_Cmd(DMA1_Channel1, ENABLE);
    ADC_DMACmd(ADC1, ENABLE);
    ADC_ExternalTrigConvCmd(ADC1, ENABLE);
    TIM_SetCounter(TIM3, 0);
    TIM_Cmd(TIM3, ENABLE);
    return 1;
}

static uint16_t to_mv(uint16_t raw)
{
    return (uint16_t)(((uint32_t)raw * EMG_ADC_VDDA_MV + 2047U) / 4095U);
}

#if EMG_OUTPUT_MODE == EMG_MODE_EMG2
/* Explicit byte encoding avoids C struct padding and endianness assumptions. */
static uint8_t packet[29U + BATCH_SIZE * 2U];
static uint32_t sequence;
static uint32_t first_index;
static uint16_t batch_count;

static void put16(uint32_t at, uint16_t value)
{
    packet[at] = (uint8_t)value;
    packet[at + 1U] = (uint8_t)(value >> 8);
}

static void put32(uint32_t at, uint32_t value)
{
    put16(at, (uint16_t)value);
    put16(at + 2U, (uint16_t)(value >> 16));
}

static void send_batch(void)
{
    uint32_t i;
    put32(0, 0x32474D45UL);
    packet[4] = 2; /* version */
    packet[5] = 4; /* data */
    packet[6] = 1; /* device */
    packet[7] = 1; /* channel count */
    put32(8, 1);   /* network */
    put32(12, sequence++);
    put32(16, first_index);
    put16(20, batch_count);
    put16(22, EMG_SAMPLE_RATE_HZ);
    put16(24, 1);  /* samples are signed int16 millivolts, like ESP32 */
    packet[26] = 0xFF;
    packet[27] = 0xFF;
    packet[28] = 0xFF;
    for (i = 0; i < 29U + batch_count * 2U; ++i) {
        while (USART_GetFlagStatus(USART1, USART_FLAG_TXE) == RESET) {}
        USART_SendData(USART1, packet[i]);
    }
    batch_count = 0;
}
#endif

void EMG_Process(void)
{
    Sample sample;
    uint32_t slot;
    static uint8_t fault_reported;
    if (emg_dma_errors != 0U) {
        if (!fault_reported) {
#if EMG_OUTPUT_MODE == EMG_MODE_TELEPLOT
            printf(">dma_error:%lu\r\n", (unsigned long)emg_dma_errors);
#endif
            fault_reported = 1;
        }
        return; /* Halt output; reset required. Never send stale DMA data. */
    }
    slot = tail;
    if (slot == head) return;
    __DMB();
    sample.signal = ring[slot].signal;
    sample.reference = ring[slot].reference;
    sample.index = ring[slot].index;
    __DMB();
    tail = (slot + 1U) & RING_MASK;

#if EMG_OUTPUT_MODE == EMG_MODE_TELEPLOT
    {
        uint16_t mv = to_mv(sample.signal);
        uint16_t ref_mv = to_mv(sample.reference);
        printf(">emg:%u\r\n>emg_v:%u.%03u\r\n>ref_v:%u.%03u\r\n",
               (unsigned int)sample.signal,
               (unsigned int)(mv / 1000U), (unsigned int)(mv % 1000U),
               (unsigned int)(ref_mv / 1000U), (unsigned int)(ref_mv % 1000U));
        if (sample.index % EMG_SAMPLE_RATE_HZ == 0U)
            printf(">dropped:%lu\r\n", (unsigned long)emg_dropped_samples);
    }
#else
    /* A gap must not be disguised as consecutive samples within one packet. */
    if (batch_count != 0U && sample.index != first_index + batch_count)
        send_batch();
    if (batch_count == 0U) first_index = sample.index;
    put16(29U + batch_count * 2U, to_mv(sample.signal));
    ++batch_count;
    if (batch_count == BATCH_SIZE) send_batch();
#endif
}

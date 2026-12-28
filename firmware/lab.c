/* Experimental polling image. For bench supply + shield box + dummy loads only.
 * All DMA storage lives in RAM. Debugger watch variables constitute the event log.
 */
#include "nrf.h"
#include "audio.h"
#define I NRF_I2S20_S
#define R NRF_RADIO_S
#include "pins.h"
#include "fixture.h"
#ifdef LOCAL_ONLY
#if DESKTOP
volatile uint32_t capture[4096], captured;
#endif
#endif
#define ADC NRF_SAADC_S
#define X NRF_CLOCK_S
#ifndef DESKTOP
#define DESKTOP 0
#endif
#ifndef PAIR_ID
#error Build both ends with the same nonzero PAIR_ID
#endif
// Machine-readable personality in its own read-only ELF section.
__attribute__((section(".identity"), used)) const uint32_t personality[] = {
#ifdef BARE_PROBE
    0x49454d38u,
#else
    0x49454d36u,
#endif
    PAIR_ID,     DESKTOP,  FRAMES,
#ifdef XIAO_BENCH
    1,
#else
    0,
#endif
#ifdef LOCAL_ONLY
    1,
#else
    0,
#endif
#ifdef TRACE_DMA
    1,
#else
    0,
#endif
    DATA_PIN,    BCLK_PIN, LRCLK_PIN, SENSE_PIN, ARM_PIN, LINK_PIN, AMP_PIN, XSMT_PIN, VA_PIN};
#define T NRF_TIMER20_S
#define W NRF_WDT30_S
extern void configure_timing(bool desktop);
#ifdef XIAO_BENCH
// A10 only: R18 158k / R19 10k, 900 mV reference, single ended gain 2.
#define SENSE_GAIN SAADC_CH_CONFIG_GAIN_Gain2
#define NOMINAL_Q16 120960
#else
#define SENSE_GAIN SAADC_CH_CONFIG_GAIN_Gain2_6
#define NOMINAL_Q16 86400
#endif
#ifndef BAT_GAIN_Q16
#define BAT_GAIN_Q16 NOMINAL_Q16
#define BAT_OFFSET_Q16 0
#endif
static unsigned battery_mv(int raw) {
    if (raw <= 0 || raw >= 4095)
        return 0;
    int mv = (raw * BAT_GAIN_Q16 + BAT_OFFSET_Q16 + 32768) >> 16;
    return mv > 0 && mv <= 4300 ? (unsigned)mv : 0;
}

static Receiver rx;
static uint8_t wire[WIRE] __attribute__((aligned(4)));
static uint32_t dma[2][FRAMES];
static volatile int16_t sense __attribute__((aligned(4)));

volatile struct {
    int32_t raw_code;
    uint32_t hfxo_cap, reset_reason, ms, slots, crc, missed, blocks, mv, failed, max_cycles,
        max_dma_lag_ticks, max_service_ticks, late_blocks, idle_wakes;
    uint16_t depth;
    Mode mode;
    uint32_t tx_end, tx_incomplete, max_setup_ticks;
} logbook;
#ifdef TRACE_DMA
// Set trace_start=1 by debugger in a steady state. Freeze after 2048 blocks.
// Dump exactly sizeof(trace_data) bytes from trace_data with SWD after trace_done.
typedef struct {
    uint32_t boundary, lag, service, slots, missed, crc, state, depth, end_or_lost,
        setup_or_rejected, format, pair;
} Trace;

_Static_assert(sizeof(Trace) == 48, "trace layout");
volatile Trace trace_data[2048];
volatile unsigned trace_start, trace_done, trace_count;
#endif
extern void apply_rx(const Receiver *, unsigned);
extern void configure_radio(void);
extern void configure_i2s(bool);
extern bool arm_slot(bool, uint8_t *, uint16_t, uint32_t);
extern void next_dma(bool, uint32_t *, unsigned);
extern uint32_t _stack;
void boot(void);

static void trip(void) {
#ifdef BARE_PROBE
    drive(SWITCH_PWR, false);
#else
    if (!DESKTOP) {
        silence();
        I->ENABLE = 0;
        drive(DATA_PIN, false);
        drive(LRCLK_PIN, false);
        drive(BCLK_PIN, false);
        drive(VA_PIN, false);
    }
#endif
#ifndef LOCAL_ONLY
    R->SUBSCRIBE_TXEN = 0;
    if (R->STATE)
        R->TASKS_DISABLE = 1;
#endif
    logbook.failed++;
    for (;;)
        __WFE();
}

__attribute__((section(".vectors"), used))
const uintptr_t vector[256] = {(uintptr_t)&_stack, (uintptr_t)boot, [2 ... 255] = (uintptr_t)trip};

void __aeabi_memclr4(void *p, unsigned len) {
    volatile unsigned char *q = p;
    while (len--)
        *q++ = 0;
}

void __aeabi_memclr(void *p, unsigned len) {
    __aeabi_memclr4(p, len);
}

// Cortex-M33 WFI with PRIMASK set wakes on a pending enabled interrupt.
// Clear both peripheral and NVIC pending bits before restoring PRIMASK.
// Use TIMER20 elapsed ticks, since the core SysTick counter can halt in WFI.
static unsigned idle_wait(unsigned mhz, unsigned *prev) {
    uint32_t mask = __get_PRIMASK();
    __disable_irq();
    T->TASKS_CAPTURE[3] = 1;
    uint32_t start = T->CC[3];
    T->CC[5] = start + 16000u;
    T->EVENTS_COMPARE[5] = 0;
    (void)T->EVENTS_COMPARE[5];
    NVIC_ClearPendingIRQ(TIMER20_IRQn);
    T->INTENSET = TIMER_INTENSET_COMPARE5_Msk;
    NVIC_EnableIRQ(TIMER20_IRQn);
    __DSB();
    __WFI();
    __ISB();
    NVIC_DisableIRQ(TIMER20_IRQn);
    T->INTENCLR = TIMER_INTENCLR_COMPARE5_Msk;
    T->EVENTS_COMPARE[5] = 0;
    (void)T->EVENTS_COMPARE[5];
    __DSB();
    NVIC_ClearPendingIRQ(TIMER20_IRQn);
    __set_PRIMASK(mask);
    T->TASKS_CAPTURE[3] = 1;
    uint32_t ticks = T->CC[3] - start;
    *prev = SysTick->VAL;
    logbook.idle_wakes++;
    if (ticks > 160000u)
        trip();
    return ticks * (mhz / 16);
}

static void sample(void) {
    ADC->CH[0].PSELP = (SAADC_CH_PSELP_CONNECT_AnalogInput << SAADC_CH_PSELP_CONNECT_Pos) |
                       (1u << SAADC_CH_PSELP_PORT_Pos) | (SENSE_PIN & 31);
    ADC->CH[0].CONFIG = (SENSE_GAIN << SAADC_CH_CONFIG_GAIN_Pos) |
                        (200u << SAADC_CH_CONFIG_TACQ_Pos) | (4u << SAADC_CH_CONFIG_TCONV_Pos);
    ADC->RESOLUTION = SAADC_RESOLUTION_VAL_12bit;
    ADC->ENABLE = 1;
    ADC->RESULT.PTR = (uint32_t)&sense;
    ADC->RESULT.MAXCNT = 2;
    ADC->EVENTS_STARTED = ADC->EVENTS_END = 0;
    ADC->TASKS_START = 1;
}

// Integer-only reset.S has prepared RAM and allowed FPU access before C entry.
void app_start(void) {
    // The MDK may discard other flags if a cumulative pin-reset flag is present.
    // Keep raw flags for diagnostics and err on the side of inhibition on DOG.
    logbook.reset_reason = NRF_RESET_S->RESETREAS;
    SystemInit();
    SystemCoreClockUpdate();
    unsigned mhz = SystemCoreClock / 1000000u;
    if (mhz != 64 && mhz != 128)
        trip();
    uint32_t dog = logbook.reset_reason & (RESET_RESETREAS_DOG0_Msk | RESET_RESETREAS_DOG1_Msk);
    NRF_RESET_S->RESETREAS = logbook.reset_reason; // acknowledge sampled W1C bits
#ifndef BARE_PROBE
    if (!DESKTOP) {
#ifndef XIAO_BENCH
        // These two pins share the NFC pads. Select GPIO before driving ARM.
        NRF_NFCT_S->PADCONFIG = NFCT_PADCONFIG_ENABLE_Disabled << NFCT_PADCONFIG_ENABLE_Pos;
        if (NRF_NFCT_S->PADCONFIG & NFCT_PADCONFIG_ENABLE_Msk)
            trip();
#endif
        PORT(LINK_PIN)->PIN_CNF[LINK_PIN & 31] = 0;
        init_rx(&rx, PAIR_ID, 0);
#ifdef XIAO_BENCH
        rx.mode = OFF;
#endif
        if (dog)
            rx.mode = FAULT;
        apply_rx(&rx, 255);
    }
#ifdef XIAO_BENCH
    drive(SWITCH_CTL, false);
#ifdef LOCAL_ONLY
    drive(SWITCH_PWR, false);
#else
    drive(SWITCH_PWR, true);
#endif
#endif
#else
    drive(SWITCH_CTL, false);
    drive(SWITCH_PWR, false);
#endif
    PORT(KEY_PIN)->PIN_CNF[KEY_PIN & 31] = GPIO_PIN_CNF_PULL_Pullup << GPIO_PIN_CNF_PULL_Pos;
#ifdef XIAO_BENCH
    logbook.hfxo_cap = cap_code(NRF_FICR_NS->XOSC32MTRIM);
    if (!logbook.hfxo_cap || logbook.hfxo_cap > 63)
        trip();
    NRF_OSCILLATORS_S->XOSC32M.CONFIG.INTCAP = logbook.hfxo_cap;
#endif
    X->EVENTS_XOSTARTED = 0;
    X->TASKS_XOSTART = 1;
    unsigned timeout = 4000000;
    while (!X->EVENTS_XOSTARTED)
        if (!--timeout)
            trip();
#ifdef BARE_PROBE
    extern void run_probe(void);
    run_probe();
    trip();
#else
    SysTick->LOAD = 0xffffff;
    SysTick->VAL = 0;
    SysTick->CTRL = 5;
#ifndef LOCAL_ONLY
    configure_radio();
#endif
    if (DESKTOP)
        configure_i2s(true);
    configure_timing(DESKTOP);
    W->CRV = 8192;
    W->RREN = 1;
    W->CONFIG = WDT_CONFIG_SLEEP_Run;
    W->TASKS_START = 1;
    const unsigned block = DESKTOP ? FRAMES : 4;
    unsigned powered_at = 0, last_dma = 0;
    unsigned phase = 0, prev = SysTick->VAL, ms = 0, frac = 0, age = 0, adc_age = 0;
    Key key = {0};
    bool measuring = false;
    bool tx_pending = false, canceling = false;
    bool first = true, enabled = false, stream = !dog, waiting = false;
#ifdef XIAO_BENCH
    stream = false;
#endif
#ifdef LOCAL_ONLY
    unsigned due = 0, remainder = 0;
    bool generating = false;
#endif
    unsigned bank = 0, voltage = 0, arrival_clock = 0, expected_end = 0;
    uint16_t seq = 0;
    const unsigned period_ticks = (FRAMES * 16000u + 24u) / 48u;
    if (DESKTOP) {
        next_dma(true, dma[0], block);
        I->TASKS_START = 1;
        enabled = true;
    }
    for (;;) {
        unsigned clock = SysTick->VAL, dt = (prev - clock) & 0xffffff;
        prev = clock;
        frac += dt;
        age += dt;
        if (!DESKTOP && ADC->EVENTS_STARTED) {
            ADC->EVENTS_STARTED = 0;
            ADC->TASKS_SAMPLE = 1;
        }
        if (!DESKTOP && ADC->EVENTS_END) {
            ADC->EVENTS_END = 0;
            ADC->TASKS_STOP = 1;
            measuring = false;
            logbook.raw_code = sense;
            voltage = battery_mv(sense);
            logbook.mv = voltage;
            adc_age = 0;
        }
        if (frac >= mhz * 1000) {
            frac -= mhz * 1000;
            ms++;
            logbook.ms = ms;
            if (enabled && ms - last_dma > 3 && (!DESKTOP || ms > 2500))
                trip();
            W->RR[0] = WDT_RR_RR_Reload;
            bool button = edge(&key, !read_pin(KEY_PIN));
            if (!DESKTOP) {
                if ((ms == 35 || ms % 500 == 0) && !measuring) {
                    sample();
                    measuring = true;
                }
                adc_age++;
                rx.contact = read_pin(LINK_PIN);
                if (voltage || ms > 50)
                    tick(&rx, ms, voltage, button, adc_age > 1200);
                logbook.mode = rx.mode;
                logbook.depth = (uint16_t)(rx.wr - rx.rd);
            } else if (button)
                stream = !stream;
        }
        if (!DESKTOP) {
            if (!rx.power) {
                if (enabled) {
                    // Assert both mutes and stop digital outputs before dropping VA.
                    silence();
                    I->EVENTS_STOPPED = 0;
                    I->TASKS_STOP = 1;
                    unsigned spins = mhz * 200;
                    while (!I->EVENTS_STOPPED)
                        if (!--spins)
                            trip();
                    I->ENABLE = 0;
                    enabled = false;
                }
                powered_at = ms;
            }
            apply_rx(&rx, (frac * 256) / (mhz * 1000));
            if (!enabled && rx.power && ms - powered_at >= 3) {
                configure_i2s(false);
                first = true;
                bank = 0;
                last_dma = ms;
                for (int i = 0; i < 2; i++)
                    for (unsigned j = 0; j < block; j++)
                        dma[i][j] = 0;
                next_dma(false, dma[0], block);
                I->EVENTS_TXPTRUPD = 0;
                I->TASKS_START = 1;
                enabled = true;
            }
            bool scan =
                voltage >= 3350 && (rx.mode == SEEK || (rx.mode == REJOIN && rx.arm) ||
                                    rx.mode == SETTLE || rx.mode == RAMP || rx.mode == PLAY);
#ifdef LOCAL_ONLY
            if (!scan)
                generating = false;
            else {
                T->TASKS_CAPTURE[3] = 1;
                unsigned now = T->CC[3];
                if (!generating) {
                    due = now;
                    generating = true;
                }
                if ((int32_t)(now - due) >= 0) {
                    if (now - due >= period_ticks)
                        trip();
                    fixture_packet(wire, PAIR_ID, seq++, &phase);
                    if (receive(&rx, ms, wire, WIRE, true)) {
                        logbook.slots++;
                        arrival_clock = due;
                    }
                    due += advance(&remainder);
                }
            }
#else
            if (waiting && R->EVENTS_DISABLED) {
                waiting = false;
                bool canceled = canceling;
                canceling = false;
                if (!canceled && scan && R->EVENTS_END) {
                    __DMB();
                    if (R->CRCSTATUS) {
                        if (receive(&rx, ms, wire, WIRE, true)) {
                            logbook.slots++;
                            seq = rx.expect;
                            arrival_clock = T->CC[0];
                            expected_end = arrival_clock + period_ticks;
                        } else if (!rx.locked)
                            phase += 16;
                    } else {
                        logbook.crc++;
                        if (rx.locked) {
                            seq++;
                            expected_end += period_ticks;
                        }
                    }
                }
            }
            // Predict the next END from the last good capture, not from late software RXEN.
            // Give END four us of lateness and don't race PHYEND->DISABLED.
            if (waiting && rx.locked)
                T->TASKS_CAPTURE[3] = 1;
            bool late = waiting &&
                        (rx.locked ? (int32_t)(T->CC[3] - expected_end) > 64 : age > SCAN_US * mhz);
            if (waiting && !canceling && (!scan || late) && !R->EVENTS_END && !R->EVENTS_DISABLED) {
                if (rx.locked) {
                    seq++;
                    expected_end += period_ticks;
                } else
                    phase += 16;
                canceling = true;
                R->TASKS_DISABLE = 1;
                age = 0;
                logbook.missed++;
            }
            if (scan && !waiting && !R->STATE) {
                waiting = arm_slot(false, wire, rx.locked ? seq : (uint16_t)phase, rx.id);
                age = 0;
            }
#endif
        }
        if (!DESKTOP && frac < mhz * 1000 && !measuring && !waiting && !enabled && !rx.power &&
            (rx.mode == OFF || rx.mode == FAULT || rx.mode == SLEEP)) {
            frac += idle_wait(mhz, &prev);
            continue;
        }
        if (!enabled || !(DESKTOP ? I->EVENTS_RXPTRUPD : I->EVENTS_TXPTRUPD))
            continue;
        last_dma = ms;
#ifndef LOCAL_ONLY
        if (DESKTOP) {
            R->SUBSCRIBE_TXEN = 0;
            // Count previous events before arm_slot clears them for the next transfer.
            bool tx_finished = tx_pending && R->EVENTS_DISABLED && R->EVENTS_END;
            if (tx_pending) {
                if (tx_finished)
                    logbook.tx_end++;
                else {
                    logbook.tx_incomplete++;
                    logbook.missed++;
                }
                tx_pending = false;
            }
#ifdef TRACE_DMA
            // Finalize the preceding trace row, including the last slot, one boundary later.
            if (trace_count && !trace_done) {
                trace_data[trace_count - 1].depth = tx_finished;
                trace_data[trace_count - 1].end_or_lost = logbook.tx_end;
                if (trace_count == 2048) {
                    __DMB();
                    trace_done = 1;
                    trace_start = 0;
                }
            }
#endif
        }
#endif
        I->EVENTS_RXPTRUPD = 0;
        I->EVENTS_TXPTRUPD = 0;
        unsigned before = SysTick->VAL;
        uint32_t boundary = T->CC[1], setup_ticks = 0;
        T->TASKS_CAPTURE[3] = 1;
        uint32_t lag = T->CC[3] - boundary;
        if (!first) {
            if (DESKTOP) {
#ifdef LOCAL_ONLY
#if DESKTOP
                if (stream && ms > 2500)
                    for (unsigned i = 0; i < FRAMES && captured < 4096; i++) {
                        capture[captured] = dma[bank][i];
                        captured++;
                    }
#endif
#else
                Stereo input[FRAMES];
                for (int i = 0; i < FRAMES; i++)
                    input[i] = (Stereo){(int16_t)dma[bank][i], (int16_t)(dma[bank][i] >> 16)};
                if (stream && ms > 2500) {
                    if (!R->STATE) {
                        tx_encode(wire, PAIR_ID, seq, input);
                        __DMB();
                        tx_pending = arm_slot(true, wire, seq, PAIR_ID);
                        // Conservative bound includes return from arm_slot and peripheral write completion.
                        __DSB();
                        T->TASKS_CAPTURE[3] = 1;
                        setup_ticks = T->CC[3] - boundary;
                        if (setup_ticks > logbook.max_setup_ticks)
                            logbook.max_setup_ticks = setup_ticks;
                    }
                    if (tx_pending)
                        logbook.slots++;
                    else
                        logbook.missed++;
                }
                seq++;
#endif
            } else {
                arrival(&rx, (float)(int32_t)(T->CC[1] - arrival_clock) * .0625f);
                for (unsigned i = 0; i < block; i++) {
                    Stereo v = render_frame(&rx);
                    dma[bank][i] = (uint16_t)v.l | ((uint32_t)(uint16_t)v.r << 16);
                }
            }
        } else {
            first = false;
            bank = 1;
        }
        next_dma(DESKTOP, dma[bank], block);
        bank ^= 1;
        T->TASKS_CAPTURE[3] = 1;
        uint32_t service = T->CC[3] - boundary;
        if (lag > logbook.max_dma_lag_ticks)
            logbook.max_dma_lag_ticks = lag;
        if (service > logbook.max_service_ticks)
            logbook.max_service_ticks = service;
#ifdef TRACE_DMA
        if (trace_start && !trace_done && trace_count < 2048) {
            trace_data[trace_count] = (Trace){boundary,
                                              lag,
                                              service,
                                              logbook.slots,
                                              logbook.missed,
                                              logbook.crc,
                                              DESKTOP ? (unsigned)stream : (unsigned)rx.mode,
                                              DESKTOP ? 0 : (uint16_t)(rx.wr - rx.rd),
                                              DESKTOP ? logbook.tx_end : rx.lost,
                                              DESKTOP ? setup_ticks : rx.rejected + rx.late,
                                              0x49390000u | (DESKTOP << 8) | FRAMES,
                                              PAIR_ID};
            if (++trace_count == 2048 && !DESKTOP) {
                __DMB();
                trace_done = 1;
                trace_start = 0;
            }
        }
#endif
        if (service >= (DESKTOP ? period_ticks : 1344u) || boundary != T->CC[1]) {
            logbook.late_blocks++;
            trip();
        }
        unsigned elapsed = (before - SysTick->VAL) & 0xffffff;
        if (elapsed > logbook.max_cycles)
            logbook.max_cycles = elapsed;
        if (elapsed > mhz * (DESKTOP ? FRAMES * 20 : 80))
            trip();
        logbook.blocks++;
    }
#endif
}

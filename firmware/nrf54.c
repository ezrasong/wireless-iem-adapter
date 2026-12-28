/* nRF54L15 application-core peripheral adapter. Secure context, HFXO already on.
 * No RF activity at reset. Board timing, regulatory coverage and RF settings unqualified.
 * Caller owns interrupts, power domains and DMA buffers (aligned RAM, retained to completion).
 */
#include "audio.h"
#include "nrf54l15_types.h"
#include "nrf54l15_global.h"
#define I NRF_I2S20_S
#define R NRF_RADIO_S
#include "pins.h"
#define T NRF_TIMER20_S

// Independent hardware captures in shared 16 MHz time; PPIB bridges radio and peripheral domains.
void configure_timing(bool desktop) {
    T->MODE = TIMER_MODE_MODE_Timer;
    T->BITMODE = TIMER_BITMODE_BITMODE_32Bit;
    T->PRESCALER = 0;
    T->TASKS_CLEAR = 1;
#ifdef LOCAL_ONLY
    if (desktop)
        I->PUBLISH_RXPTRUPD = I2S_PUBLISH_RXPTRUPD_EN_Msk | 1;
    else
        I->PUBLISH_TXPTRUPD = I2S_PUBLISH_TXPTRUPD_EN_Msk | 1;
    NRF_DPPIC20_S->CHENSET = 2;
#else
    if (desktop) {
        I->PUBLISH_RXPTRUPD = I2S_PUBLISH_RXPTRUPD_EN_Msk | 1;
        T->PUBLISH_COMPARE[2] = TIMER_PUBLISH_COMPARE_EN_Msk;
        NRF_PPIB21_S->SUBSCRIBE_SEND[0] = PPIB_SUBSCRIBE_SEND_EN_Msk;
        NRF_PPIB11_S->PUBLISH_RECEIVE[0] = PPIB_PUBLISH_RECEIVE_EN_Msk;
    } else {
        I->PUBLISH_TXPTRUPD = I2S_PUBLISH_TXPTRUPD_EN_Msk | 1;
        R->PUBLISH_END = RADIO_PUBLISH_END_EN_Msk;
        NRF_PPIB11_S->SUBSCRIBE_SEND[0] = PPIB_SUBSCRIBE_SEND_EN_Msk;
        NRF_PPIB21_S->PUBLISH_RECEIVE[0] = PPIB_PUBLISH_RECEIVE_EN_Msk;
        T->SUBSCRIBE_CAPTURE[0] = TIMER_SUBSCRIBE_CAPTURE_EN_Msk;
    }
    NRF_DPPIC10_S->CHENSET = 1;
    NRF_DPPIC20_S->CHENSET = 3;
#endif
    T->SUBSCRIBE_CAPTURE[1] = TIMER_SUBSCRIBE_CAPTURE_EN_Msk | 1;
    T->TASKS_START = 1;
}

void apply_rx(const Receiver *s, unsigned pwm_phase) {
    bool unmute = s->unmute && s->power, amp = s->amp && s->power, arm = s->arm && amp && unmute;
    if (!arm)
        drive(ARM_PIN, false);
    if (!unmute)
        drive(XSMT_PIN, false);
    if (!amp)
        drive(AMP_PIN, false);
    drive(VA_PIN, s->power);
    if (unmute)
        drive(XSMT_PIN, true);
    if (amp)
        drive(AMP_PIN, true);
    if (arm)
        drive(ARM_PIN, true);
    drive(LED_PIN, (pwm_phase < s->led) != LED_LOW);
}

void configure_i2s(bool desktop) {
    I->ENABLE = 0;
    I->CONFIG.MODE = desktop ? I2S_CONFIG_MODE_MODE_Slave : I2S_CONFIG_MODE_MODE_Master;
    I->CONFIG.RXEN = desktop;
    I->CONFIG.TXEN = !desktop;
    I->CONFIG.MCKEN = !desktop;
    I->CONFIG.MCKFREQ = I2S_CONFIG_MCKFREQ_MCKFREQ_32MDIV21;
    I->CONFIG.RATIO = I2S_CONFIG_RATIO_RATIO_32X;
    I->CONFIG.SWIDTH =
        desktop ? I2S_CONFIG_SWIDTH_SWIDTH_16BitIn32 : I2S_CONFIG_SWIDTH_SWIDTH_16Bit;
    I->CONFIG.FORMAT = I2S_CONFIG_FORMAT_FORMAT_I2S;
    I->CONFIG.ALIGN = 0;
    I->CONFIG.CHANNELS = 0;
    I->PSEL.MCK = 0x80000000u;
    I->PSEL.SCK = BCLK_PIN;
    I->PSEL.LRCK = LRCLK_PIN;
    I->PSEL.SDIN = desktop ? DATA_PIN : 0x80000000u;
    I->PSEL.SDOUT = desktop ? 0x80000000u : DATA_PIN;
    const unsigned bus[] = {BCLK_PIN, LRCLK_PIN, DATA_PIN};
    for (unsigned j = 0; j < 3; j++) {
        unsigned n = bus[j];
        if (desktop)
            PORT(n)->PIN_CNF[n & 31] = 0;
        else
            drive(n, false);
    }
    I->ENABLE = 1;
}

void next_dma(bool desktop, uint32_t *buffer, unsigned words) {
    // nRF54L15 I2S_RXTXD_MAXCNT counts bytes, unlike earlier Nordic parts.
    I->RXTXD.MAXCNT = words * sizeof(*buffer);
    if (desktop)
        I->RXD.PTR = (uint32_t)buffer;
    else
        I->TXD.PTR = (uint32_t)buffer;
}
#ifndef LOCAL_ONLY
void configure_radio(void) {
    R->MODE = RADIO_MODE_MODE_Nrf_4Mbit_0BT6;
    R->TXPOWER = RADIO_TXPOWER_TXPOWER_0dBm;
    R->TIMING = RADIO_TIMING_RU_Fast << RADIO_TIMING_RU_Pos;
    R->BASE0 = 0xd2ba6384u;
    R->PREFIX0 = 0xa7;
    R->TXADDRESS = 0;
    R->RXADDRESSES = 1;
    R->PCNF0 = RADIO_PCNF0_PLEN_16bit << RADIO_PCNF0_PLEN_Pos;
    R->PCNF1 = WIRE | (WIRE << RADIO_PCNF1_STATLEN_Pos) | (4u << RADIO_PCNF1_BALEN_Pos) |
               RADIO_PCNF1_WHITEEN_Msk;
    R->CRCCNF = RADIO_CRCCNF_LEN_Three;
    R->CRCINIT = 0xffffff;
    R->CRCPOLY = 0x100065b;
    R->SHORTS = RADIO_SHORTS_READY_START_Msk | RADIO_SHORTS_PHYEND_DISABLE_Msk;
}

bool arm_slot(bool desktop, uint8_t *buf, uint16_t seq, uint32_t id) {
    if (R->STATE || ((uintptr_t)buf & 3u))
        return false;
    unsigned channel = hop_mhz(seq, id) - 2400;
    R->FREQUENCY = channel;
    R->DATAWHITE = (R->DATAWHITE & ~RADIO_DATAWHITE_IV_Msk) |
                   (((channel & 63u) | 64u) << RADIO_DATAWHITE_IV_Pos);
    R->PACKETPTR = (uint32_t)buf;
    R->EVENTS_END = 0;
    R->EVENTS_DISABLED = 0;
    if (desktop) {
        // Reject stale DMA work. Enable only after preparing the complete transfer.
        uint32_t deadline = T->CC[1] + 18u * 16;
        T->CC[2] = deadline;
        T->EVENTS_COMPARE[2] = 0;
        T->TASKS_CAPTURE[3] = 1;
        int32_t left = (int32_t)(deadline - T->CC[3]);
        if (left < 48 || left > 18 * 16)
            return false;
        R->SUBSCRIBE_TXEN = RADIO_SUBSCRIBE_TXEN_EN_Msk;
    } else
        R->TASKS_RXEN = 1;
    return true;
}
#endif

#pragma once
// Global 32*port+pin encoding is also the I2S PSEL value on this target.
#define DATA_PIN 42
#define BCLK_PIN 43
#define VA_PIN 37
#define AMP_PIN 38
#ifdef XIAO_BENCH
#define LRCLK_PIN 39
#define KEY_PIN 0
#define LED_PIN 64
#define LED_LOW 1
#define ARM_PIN 65
#define LINK_PIN 68
#define XSMT_PIN 66
#define SENSE_PIN 36
#define SWITCH_PWR 67
#define SWITCH_CTL 69
#else
#define LRCLK_PIN 44
#define KEY_PIN 41
#define LED_PIN 36
#define LED_LOW 0
#define ARM_PIN 34
#define LINK_PIN 35
#define XSMT_PIN 45
#define SENSE_PIN 46
#endif
#define PORT(pin) ((pin) < 32 ? NRF_P0_S : ((pin) < 64 ? NRF_P1_S : NRF_P2_S))
#define BIT(pin) (1u << ((pin) & 31))

static inline void drive(unsigned pin, bool high) {
    if (high)
        PORT(pin)->OUTSET = BIT(pin);
    else
        PORT(pin)->OUTCLR = BIT(pin);
    PORT(pin)->DIRSET = BIT(pin);
}

static inline bool read_pin(unsigned pin) {
    return (PORT(pin)->IN & BIT(pin)) != 0;
}

static inline void silence(void) {
    drive(ARM_PIN, false);
    drive(AMP_PIN, false);
    drive(XSMT_PIN, false);
}

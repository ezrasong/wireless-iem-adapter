#pragma once

// One update per elapsed millisecond. Require stable release even on watchdog reboot.
typedef struct {
    unsigned released, pressed;
    bool ready;
} Key;

static inline bool edge(Key *k, bool down) {
    if (!down) {
        k->pressed = 0;
        if (k->released < 40 && ++k->released == 40)
            k->ready = true;
    } else {
        k->released = 0;
        if (k->ready && ++k->pressed == 40) {
            k->ready = false;
            return true;
        }
    }
    return false;
}

// nRF54L FICR_HFXO_CAP_CALCULATE, nrfx 5822caf0, integer rounding.
// 8 pF is X1 CL on the V1.2 schematic. Residual PCB capacitance needs measurement.
static inline unsigned cap_code(unsigned trim) {
    int slope = (int)((trim & 511u) ^ 256u) - 256;
    unsigned offset = (trim >> 16) & 1023;
    return (2500u * (unsigned)(791 + slope) + 4000u * offset + 128000u) / 256000u;
}
#ifdef LOCAL_ONLY
// Digital identification stimulus, -30.10 dBFS peak, L 1 kHz and R 2 kHz at 48 kHz.
static inline void fixture_packet(uint8_t *wire, uint32_t id, uint16_t seq, unsigned *phase) {
    static const int16_t sine[48] = {0,    134,  265,  392,  512,  623,   724,   812,   887,  946,
                                     989,  1015, 1024, 1015, 989,  946,   887,   812,   724,  623,
                                     512,  392,  265,  134,  0,    -134,  -265,  -392,  -512, -623,
                                     -724, -812, -887, -946, -989, -1015, -1024, -1015, -989, -946,
                                     -887, -812, -724, -623, -512, -392,  -265,  -134};
    Stereo x[FRAMES];
    for (unsigned j = 0; j < FRAMES; j++) {
        x[j] = (Stereo){sine[*phase], sine[(*phase * 2) % 48]};
        *phase = (*phase + 1) % 48;
    }
    tx_encode(wire, id, seq, x);
}

// Bresenham period in peripheral clock ticks. No accumulating 1/3 tick error.
static inline unsigned advance(unsigned *rem) {
    unsigned n = FRAMES * 1000u + *rem;
    *rem = n % 3;
    return n / 3;
}
#endif

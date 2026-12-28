#include <assert.h>
#include <stdio.h>
#include "audio.h"
#define LOCAL_ONLY
#define XIAO_BENCH
#include "fixture.h"

typedef struct {
    unsigned OUTSET, OUTCLR, DIRSET, IN;
} Port;

static Port ports[3];
#define NRF_P0_S (&ports[0])
#define NRF_P1_S (&ports[1])
#define NRF_P2_S (&ports[2])
#include "pins.h"

int main(void) {
    assert(KEY_PIN == 0 && LED_PIN == 64 && LED_LOW && SWITCH_PWR == 67 && SWITCH_CTL == 69);
    assert(LRCLK_PIN == 39 && DATA_PIN == 42 && BCLK_PIN == 43 && SENSE_PIN == 36);
    assert(LINK_PIN == 68 && ARM_PIN == 65 && AMP_PIN == 38 && XSMT_PIN == 66 && VA_PIN == 37);
    silence();
    assert(ports[1].OUTCLR == 64 && ports[2].OUTCLR == 4);
    ports[2].IN = 16;
    assert(read_pin(LINK_PIN));
    for (int s = -256; s <= 255; s++)
        for (unsigned off = 0; off < 1024; off++) {
            unsigned t = (off << 16) | ((unsigned)s & 511);
            double expected = ((8. - 5.5) * (791 + s) + 4. * off) / 256.;
            assert(cap_code(t) == (unsigned)(expected + .5));
        }
    Key k = {0};
    for (int i = 0; i < 5000; i++)
        assert(!edge(&k, true));
    for (int i = 0; i < 3; i++) {
        for (int j = 0; j < 39; j++)
            assert(!edge(&k, false));
        for (int j = 0; j < 50; j++)
            assert(!edge(&k, true));
        for (int j = 0; j < 40; j++)
            assert(!edge(&k, false));
        for (int j = 0; j < 1000; j++)
            assert(edge(&k, true) == (j == 39));
    }
    unsigned rem = 0, phase = 0, due = 0, now = 0, frame = 0;
    uint8_t wire[WIRE];
    Receiver r;
    init_rx(&r, 123, 0);
    r.mode = OFF;
    tick(&r, 0, 3800, true, false);
    assert(r.mode == SEEK);
    unsigned pos[2] = {0}, samples = 0;
    Stereo prev = {0};
    for (unsigned t = 0; t < 16 * 2000000; t += 16) {
        if (t % 16000 == 0) {
            now = t / 16000;
            r.contact = r.arm;
            tick(&r, now, 3800, false, false);
        }
        if (t >= due) {
            fixture_packet(wire, 123, (uint16_t)(65533 + frame++), &phase);
            assert(receive(&r, now, wire, WIRE, true));
            due += advance(&rem);
            assert(due == frame * FRAMES * 1000 / 3);
        }
        if (t >= 48000 && t % 1344 == 0) {
            arrival(&r, (float)((int)t - (int)((frame - 1) * FRAMES * 1000 / 3)) * .0625f);
            for (int j = 0; j < 4; j++) {
                Stereo v = render_frame(&r);
                if (now >= 1500) {
                    assert(r.mode == PLAY && r.arm && r.contact && r.amp && r.unmute);
                    pos[0] += prev.l <= 0 && v.l > 0;
                    pos[1] += prev.r <= 0 && v.r > 0;
                    samples++;
                    prev = v;
                }
            }
        }
    }
    assert(pos[0] >= 498 && pos[0] <= 502 && pos[1] >= 998 && pos[1] <= 1002);
    r.contact = false;
    tick(&r, 2000, 3800, true, false);
    assert(r.mode == FAULT && !r.amp && !r.arm && !r.unmute && !r.power);
    tick(&r, 2001, 3800, true, false);
    assert(r.mode == SEEK);
    printf("PASS local fixture %u frames, 524288 trims, key, %u samples, L/R crossings %u/%u, trip "
           "and restart\n",
           FRAMES, samples, pos[0], pos[1]);
    return 0;
}

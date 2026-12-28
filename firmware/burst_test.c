/* Receiver bench simulation. Inject packet erasures after PLAY. One event per
 * completed packet. Scan timeout is rounded up to a packet boundary. No RF model. */
#include "audio.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#define PAIR 0x2222u

static void prime(Receiver *s) {
    init_rx(s, PAIR, 0);
    s->mode = PLAY;
    s->gain = 1;
    s->arm = s->contact = s->amp = s->unmute = s->power = s->locked = s->primed = true;
    s->wr = TARGET;
    s->last_out = (Stereo){8000, -8000};
    for (int i = 0; i < 256; i++)
        s->ring[i] = s->last_out;
}

static void exercise(FILE *f, int erased, unsigned start, int drift) {
    Receiver s;
    prime(&s);
    s.expect = (uint16_t)start;
    Stereo samples[FRAMES];
    for (int i = 0; i < FRAMES; i++)
        samples[i] = s.last_out;
    unsigned seq = start, scan = 0, first = 0, again = 0;
    int high = 0, low = 0, settled = -1, slot = 0;
    double rate = 32000000. / 672 * (1 + drift * 1.e-6);
    unsigned old = 0;
    for (int frame = 0; frame < rate * .12; frame += 4) {
        double t = frame / rate;
        unsigned ms = (unsigned)(t * 1000), us = (unsigned)(t * 1e6);
        if (ms != old) {
            s.contact = s.arm;
            tick(&s, ms, 3800, false, false);
            old = ms;
        }
        assert(s.mode != FAULT);
        while ((slot + 1.) * FRAMES / 48000 <= t) {
            if (s.mode == REJOIN && !first) {
                first = us;
                scan = us;
            }
            if (s.mode == REJOIN && us - scan >= SCAN_US) {
                scan = us;
                again += 16;
            }
            if (slot >= erased &&
                (s.locked || (s.mode == REJOIN &&
                              hop_mhz((uint16_t)again, PAIR) == hop_mhz((uint16_t)seq, PAIR)))) {
                uint8_t wire[WIRE];
                tx_encode(wire, PAIR, (uint16_t)seq, samples);
                receive(&s, ms, wire, WIRE, true);
            }
            seq++;
            slot++;
        }
        for (int i = 0; i < 4; i++) {
            Stereo y = render_frame(&s);
            assert(y.l == -y.r && abs(y.l) < 8200);
            if (!s.arm)
                low++;
            if (s.mode == REJOIN)
                assert(!y.l);
            if (s.mode != PLAY)
                high = 1;
            if (high && s.mode == PLAY && settled < 0)
                settled = (int)us;
        }
    }
    if (erased == 1) {
        assert(!high && s.lost == 1);
        settled = 0;
    } else if (erased * FRAMES < 48 * 40) {
        if (s.mode != PLAY)
            fprintf(stderr, "miss %d %d %u %d %u %d\n", FRAMES, erased, start, drift, s.warm_joins,
                    s.mode);
        assert(s.mode == PLAY && s.warm_joins == 1 && settled >= 0 && !low);
    } else
        assert(!s.arm && !s.amp && s.mode == SEEK);
    fprintf(f, "%d,%d,%u,%d,%d,%u,%d\n", FRAMES, erased, start, drift, settled, s.warm_joins, low);
}

int main(void) {
    FILE *f = fopen(FRAMES == 10  ? "simulation/bursts10.csv"
                    : FRAMES == 8 ? "simulation/bursts8.csv"
                                  : "simulation/bursts12.csv",
                    "w");
    assert(f);
    fprintf(
        f,
        "frames,erased_packets,start_sequence,ppm,play_restored_us,warm_joins,disarmed_samples\n");
    int loss[] = {1, 2, 5, 16, 64, 600};
    for (int i = 0; i < 6; i++)
        for (int j = 0; j < 8; j++)
            for (int drift = -100; drift <= 100; drift += 100)
                exercise(f, loss[i], 65535u - j * 16, drift);
    fclose(f);
    Receiver s;
    prime(&s);
    s.mode = REJOIN;
    s.locked = false;
    s.contact = false;
    tick(&s, 1, 3800, true, false);
    assert(s.mode == FAULT && !s.power && !s.arm);
    prime(&s);
    s.mode = REJOIN;
    s.locked = false;
    tick(&s, 1, 3800, true, false);
    tick(&s, 10, 3800, false, false);
    assert(s.mode == OFF && !s.power && !s.arm);
    // One valid packet must not renew the armed recovery window indefinitely.
    prime(&s);
    s.mode = REJOIN;
    s.locked = false;
    Stereo x[FRAMES] = {0};
    uint8_t w[WIRE];
    tx_encode(w, PAIR, 0, x);
    assert(receive(&s, 59, w, WIRE, true) && s.recovering);
    tick(&s, 61, 3800, false, false);
    tick(&s, 64, 3800, false, false);
    assert(!s.arm && s.amp && !s.unmute && s.mode == FADE);
    tick(&s, 68, 3800, false, false);
    assert(!s.amp && s.power);
    tick(&s, 69, 3800, false, false);
    assert(!s.power && !s.recovering && s.mode == SEEK);
    for (int key = 0; key <= 1; key++) {
        prime(&s);
        if (!key) {
            s.mode = REJOIN;
            s.locked = false;
        }
        unsigned clear = key ? 3 : 60;
        for (unsigned t = 0; t <= clear + 5; t++) {
            tick(&s, t, 3800, key && t == 0, false);
            assert(s.arm == (t < clear) && s.unmute == s.arm);
            assert(s.amp == (t < clear + 4) && s.power == (t < clear + 5));
            if (t == clear) {
                assert(!receive(&s, t, w, WIRE, true));
                Receiver interrupted = s;
                tick(&interrupted, t + 1, 3800, false, true);
                assert(!interrupted.power && !interrupted.amp && interrupted.mode == FAULT);
                s.contact = false;
            }
        }
        assert(s.mode == (key ? OFF : SEEK));
    }
    printf("PASS %u-frame 144 burst cases, failed re-prime, stuck-low feedback and off while "
           "searching\n",
           FRAMES);
}

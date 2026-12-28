/* Coprime impulse spacings explore positions within a packet. Software only. */
#include "audio.h"
#include <math.h>
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>

int main(void) {
    char name[96];
    sprintf(name, "simulation/phase%u.csv", FRAMES);
#ifdef QUEUE_CONTROL
    sprintf(name, "simulation/phase10-control.csv");
#endif
    FILE *f = fopen(name, "w");
    assert(f);
    fprintf(
        f,
        "frames,ppm,phase_us,processing_us,packet_offset,digital_ms,with_filters_ms,peak,depth\n");

    enum { START = 240000, STEP = 1201, COUNT = 72 };

    for (int extra = 75; extra <= 125; extra += 25)
        for (int drift = -100; drift <= 100; drift += 100)
            for (int phase = 0; phase < 84; phase += 21) {
                const double service = extra * 1e-6;
                int pk[COUNT] = {0}, depth[COUNT] = {0};
                double delay[COUNT] = {0};
                double rate = 32000000. / 672 * (1. + drift * 1e-6);
                Receiver s;
                init_rx(&s, 0, 0);
                uint8_t wire[WIRE];
                Stereo x[FRAMES];
                int src = 0, seq = 0;
                for (int k = 0; k < 7 * rate; k += 4) {
                    double t = k / rate + phase * 1.e-6;
                    unsigned now = (unsigned)(t * 1000);
                    s.contact = s.arm;
                    tick(&s, now, 3850, false, false);
                    while ((src + FRAMES) / 48000. + (WIRE + 10) * .000002 + service <= t) {
                        for (int j = 0; j < FRAMES; j++, src++)
                            x[j] =
                                (Stereo){src >= START && (src - START) % STEP == 0 ? 24000 : 0, 0};
                        tx_encode(wire, 717, (uint16_t)seq++, x);
                        assert(receive(&s, now, wire, WIRE, true));
                    }
                    arrival(&s,
                            (float)((t - (src / 48000. + (WIRE + 10) * .000002 + service)) * 1e6));
                    for (int j = 0; j < 4; j++) {
                        Stereo y = render_frame(&s);
                        double played = t + (j + 4) / rate;
                        int pulse = (int)floor((played * 48000 - START) / STEP);
                        if (pulse >= 0 && pulse < COUNT && abs(y.l) > pk[pulse]) {
                            assert(y.r == 0);
                            pk[pulse] = abs(y.l);
                            delay[pulse] = played - (START + pulse * STEP) / 48000.;
                            depth[pulse] = (uint16_t)(s.wr - s.rd);
                        }
                    }
                }
                assert(s.mode == PLAY && !s.underruns && !s.overruns && s.joins == 1);
                for (int n = 0; n < COUNT; n++) {
                    assert(pk[n] > 10000 && delay[n] > 0 && delay[n] < .004);
                    fprintf(f, "%d,%d,%d,%d,%d,%.6f,%.6f,%d,%d\n", FRAMES, drift, phase, extra,
                            (START + n * STEP) % FRAMES, delay[n] * 1e3,
                            delay[n] * 1e3 + 17.4 / 48 + 3500 / rate, pk[n], depth[n]);
                }
            }
    fclose(f);
    printf("PASS %u-frame distributed impulse sweep\n", FRAMES);
}

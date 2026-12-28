/* Event model of TX packet and RX four-frame DMA boundaries. Time base in seconds. */
#include "audio.h"
#include <math.h>
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>

int main(void) {
    FILE *f = fopen(FRAMES == 10  ? "simulation/timing10.csv"
                    : FRAMES == 8 ? "simulation/timing.csv"
                                  : "simulation/timing-control.csv",
                    "w");
    assert(f);
    fprintf(f, "ppm,phase_us,digital_ms,with_filters_ms,depth,underruns\n");
    for (int drift = -100; drift <= 100; drift += 100)
        for (int phase = 0; phase < 84; phase += 7) {
            double rate = 32000000. / 672 * (1. + drift * 1e-6);
            Receiver s;
            init_rx(&s, 0, 0);
            uint8_t wire[WIRE];
            Stereo x[FRAMES];
            int src = 0, seq = 0, pk = 0;
            double delay = 0;
            for (int k = 0; k < 6 * rate; k += 4) {
                double t = k / rate + phase * 1.e-6;
                unsigned now = (unsigned)(t * 1000);
                s.contact = s.arm;
                tick(&s, now, 3850, false, false);
                while ((src + FRAMES) / 48000. + (WIRE + 10) * .000002 + .000075 <= t) {
                    for (int j = 0; j < FRAMES; j++, src++)
                        x[j] = (Stereo){src == 264000 ? 24000 : 0, 0};
                    tx_encode(wire, 717, (uint16_t)seq++, x);
                    assert(receive(&s, now, wire, WIRE, true));
                }
                arrival(&s, (float)((t - (src / 48000. + (WIRE + 10) * .000002 + .000075)) * 1e6));
                for (int j = 0; j < 4; j++) {
                    Stereo y = render_frame(&s);
                    if (abs(y.l) > pk) {
                        pk = abs(y.l);
                        delay = t + (j + 4) / rate - 5.5;
                    }
                }
            }
            assert(s.mode == PLAY && !s.underruns && pk > 10000);
            fprintf(f, "%d,%d,%.6f,%.6f,%u,%u\n", drift, phase, delay * 1e3,
                    delay * 1e3 + 17.4 / 48 + 3500 / rate, (uint16_t)(s.wr - s.rd), s.underruns);
        }
    fclose(f);
    puts("36 timed impulse trials passed");
}

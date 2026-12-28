/* Synthetic oscillator reversal after lock, wrapped 32-bit timestamps and sequences. */
#include "audio.h"
#include <assert.h>
#include <stdio.h>
#include <math.h>

int main(void) {
    int total = 0, probes = 0, failures = 0, holds = 0;
    for (int phase = 0; phase < 84; phase += 7)
        for (int sign = -1; sign <= 1; sign += 2) {
            Receiver s;
            init_rx(&s, 52, 0);
            uint8_t w[WIRE];
            Stereo x[FRAMES] = {0};
            for (unsigned j = 0; j < FRAMES; j++)
                x[j] = (Stereo){12000, -12000};
            int lo = 256, hi = 0, src = 0;
            unsigned seq = 65500;
            int erased = 0, last = 0;
            double t = phase * .000001, clock = 4294900000.;
            for (int k = 0; k < 18 * 47619; k += 4) {
                unsigned now = (unsigned)(t * 1000);
                double ratio = 1. + sign * (t < 6 ? 100e-6 : t < 12 ? -100e-6 : 0);
                s.contact = s.arm;
                tick(&s, now, 3880, false, false);
                while ((src + FRAMES) / 48000. + (WIRE + 10) * .000002 + .000075 <= t) {
                    src += FRAMES;
                    tx_encode(w, 52, (uint16_t)seq++, x);
                    if (t > 2.0 && seq % 251 == 0) {
                        erased++;
                        continue;
                    }
                    if (receive(&s, now, w, WIRE, true))
                        last = src;
                }
                double age = t - last / 48000. - (WIRE + 10) * .000002 - .000075;
                uint32_t a = (uint32_t)(uint64_t)clock,
                         b = (uint32_t)(uint64_t)(clock - age * 16e6 * ratio);
                arrival(&s, (float)(int32_t)(a - b) * .0625f);
                if (t > 2) {
                    int d = (uint16_t)(s.wr - s.rd);
                    if (d < lo)
                        lo = d;
                    if (d > hi)
                        hi = d;
                    if (s.mode != PLAY) {
                        failures++;
                        break;
                    }
                }
                for (int j = 0; j < 4; j++) {
                    Stereo y = render_frame(&s);
                    if (t > 2 && s.mode == PLAY)
                        assert(y.l == 12000 && y.r == -12000);
                }
                clock += 1344;
                t += 1344 / (16e6 * ratio);
            }
            holds += s.tail_holds;
            total++;
            probes += erased;
            if (!failures && s.lost != erased)
                return 2;
            if (phase == 0)
                printf("Reversal %+d ppm, depth %d..%d, joins %u, underruns %u, overruns %u\n",
                       sign * 100, lo, hi, s.joins, s.underruns, s.overruns);
        }
    printf("Isolated erasures | %d frames target %d | %d probes | interrupted %d/%d runs | tail "
           "holds %d\n",
           FRAMES, TARGET, probes, failures, total, holds);
#ifdef STRICT_HISTORY
    return failures == total ? 0 : 1;
#else
    return failures ? 1 : 0;
#endif
}

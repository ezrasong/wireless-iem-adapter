#include "audio.h"
#include <stdio.h>
#include <assert.h>
#include <math.h>
#include <stdlib.h>

static void test(int ppm) {
    Receiver s;
    init_rx(&s, 0, 0);
    uint8_t packet[WIRE];
    Stereo x[FRAMES];
    unsigned seq = 65500, src = 0;
    double peak = 0, energy = 0;
    const double hz = 32000000. / 672 * (1. + ppm * 1.e-6);
    int total = 0;
    for (unsigned i = 0; i < 20 * hz; i++) {
        unsigned now = (unsigned)(i * 1000. / hz);
        s.contact = s.arm;
        tick(&s, now, 3850, false, false);
        while (src <= i * 48000. / hz) {
            for (int j = 0; j < FRAMES; j++, src++)
                x[j] = (Stereo){(int16_t)(12500 * sin(6.283185307 * src * 997 / 48000)), 0};
            tx_encode(packet, 1234, (uint16_t)seq++, x);
            if (seq == 71000)
                continue;
            assert(receive(&s, now, packet, WIRE, true));
            if (seq == 66000)
                assert(!receive(&s, now, packet, WIRE, true));
        }
        if (now < 3) {
            assert(s.wr == 0);
            continue;
        }
        Stereo y = render_frame(&s);
        assert(y.r == 0);
        if (now > 1600) {
            if (fabs(y.l) > peak)
                peak = fabs(y.l);
            energy += (double)y.l * y.l;
            total++;
        }
    }
    printf(
        "%d ppm | depth %u | joins %u | late %u | lost %u | underrun %u | peak %.0f | rms %.1f\n",
        ppm, (uint16_t)(s.wr - s.rd), s.joins, s.late, s.lost, s.underruns, peak,
        sqrt(energy / total));
    assert(s.mode == PLAY && s.amp && s.joins == 1 && s.late == 1 && s.lost == 1 && !s.underruns &&
           !s.overruns);
    assert(peak > 12400 && peak < 12600 && sqrt(energy / total) > 8800);
    tick(&s, 20003, 3800, false, false);
    assert(s.mode == FADE);
    for (int j = 0; j < 144; j++)
        render_frame(&s);
    assert(abs(s.last_out.l) < 3);
    tick(&s, 20012, 3800, false, false);
    assert(s.amp && s.arm && s.mode == REJOIN);
    tx_encode(packet, 1, 0, x);
    assert(!receive(&s, 20014, packet, WIRE, true));
    tx_encode(packet, 1234, 0, x);
    assert(!receive(&s, 20014, packet, WIRE, false));
    assert(receive(&s, 20014, packet, WIRE, true) && s.joins == 2);
    tick(&s, 20015, 3300, false, false);
    assert(s.mode == FAULT && !s.amp);
    tick(&s, 20016, 3800, true, false);
    assert(s.mode == SEEK);
    tick(&s, 51000, 3800, false, false);
    assert(s.mode == SLEEP);
    tick(&s, 53000, 3800, false, false);
    assert(s.mode == SEEK);
}

static void underrun(void) {
    Receiver s;
    init_rx(&s, 42, 0);
    s.mode = PLAY;
    s.amp = s.power = s.primed = s.locked = s.unmute = true;
    s.gain = 1;
    s.wr = 64;
    s.last_out = (Stereo){20000, -20000};
    for (int i = 0; i < 256; i++)
        s.ring[i] = i < 64 ? s.last_out : (Stereo){-32768, 32767};
    for (int i = 0; i < 9; i++) {
        Stereo y = render_frame(&s);
        assert(s.mode == PLAY && y.l == 20000 && y.r == -20000 && s.wr == 64);
    }
    assert(s.tail_holds == 8 && s.rd == 9);
    for (int i = 0; i < 120; i++) {
        Stereo old = s.last_out, y = render_frame(&s);
        assert(y.l == -y.r && y.l >= 0 && y.l <= old.l && old.l - y.l <= 1201);
    }
    assert(s.underruns == 1 && s.mode == FADE && s.last_out.l < 20);
    tick(&s, 9, 3900, false, false);
    assert(!s.amp && !s.power && s.mode == SEEK);
}

static void interlock(void) {
    Receiver s;
    init_rx(&s, 314, 0);
    s.mode = SETTLE;
    s.locked = s.primed = s.power = true;
    for (unsigned n = 0; n <= 1253; n++) {
        s.last = n;
        tick(&s, n, 3850, false, false);
        if (n < 1250)
            assert(!s.arm && !s.gain);
        if (n == 1250)
            assert(s.arm && s.amp && s.unmute);
    }
    assert(s.mode == FAULT && !s.power && !s.arm);
    tick(&s, 1254, 3850, false, false);
    assert(s.mode == FAULT);
    tick(&s, 1255, 3850, true, false);
    assert(s.mode == SEEK);
    s.mode = SETTLE;
    s.last = 2505;
    s.primed = s.contact = true;
    tick(&s, 2505, 3850, false, false);
    assert(s.mode == FAULT && !s.arm);
    s.mode = PLAY;
    s.arm = s.power = s.amp = true;
    s.contact = false;
    s.last = 2506;
    tick(&s, 2506, 3850, false, false);
    assert(s.mode == FAULT && !s.arm && !s.amp && !s.power);
    puts("Guard timeout, stuck feedback, deliberate restart and asynchronous trip passed");
}

int main(void) {
    interlock();
    underrun();
    test(0);
    test(-100);
    test(100);
    puts("PASS");
}

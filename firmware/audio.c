#include "audio.h"
static const float taps[257][64] = {
#include "fir.inc"
};

static unsigned depth(Receiver *s) {
    return (uint16_t)(s->wr - s->rd);
}

static void state(Receiver *s, Mode m, uint32_t now) {
    s->mode = m;
    s->since = now;
}

static void reset_fifo(Receiver *s) {
    s->primed = false;
    s->acquired = 0;
    s->base_trim = s->residue1 = s->residue2 = 0;
    s->rd = 0;
    s->wr = 0;
    s->frac = 0;
    s->arrival_phase = s->smooth = s->smooth2 = 0;
    s->correction = 0;
    for (int i = 0; i < 256; i++)
        s->ring[i] = (Stereo){0, 0};
}

static void put(uint8_t *p, uint16_t v) {
    p[0] = (uint8_t)v;
    p[1] = (uint8_t)(v >> 8);
}

static uint16_t get(const uint8_t *p) {
    return p[0] | (uint16_t)(p[1] << 8);
}

unsigned hop_mhz(uint16_t seq, uint32_t id) {
    // 16 packets per dwell. Channel set for shield-box experiments only.
    static const uint8_t channel[] = {6, 49, 19, 74, 37, 59, 12, 69};
    return 2400 + channel[((seq >> 4) ^ id) & 7];
}

void tx_encode(uint8_t *w, uint32_t id, uint16_t seq, const Stereo *x) {
    put(w, 0xa201);
    put(w + 2, (uint16_t)id);
    put(w + 4, (uint16_t)(id >> 16));
    put(w + 6, seq);
    for (unsigned i = 0; i < FRAMES; i++) {
        put(w + 8 + 4 * i, (uint16_t)x[i].l);
        put(w + 10 + 4 * i, (uint16_t)x[i].r);
    }
}

void init_rx(Receiver *s, uint32_t id, uint32_t now) {
    *s = (Receiver){0};
    s->id = id;
    s->pairing = !id;
    s->brightness = 18;
    s->last = now;
    state(s, SEEK, now);
}

static void stop(Receiver *s, Mode m, uint32_t now) {
    s->recovering = false;
    s->next_scan = 0;
    s->arm = s->amp = s->power = s->unmute = s->locked = false;
    s->gain = 0;
    s->last_out = (Stereo){0, 0};
    reset_fifo(s);
    state(s, m, now);
}

void tick(Receiver *s, uint32_t now, unsigned mv, bool key, bool fault) {
    // now in ms, key is a debounced edge. A fault requires deliberate restart.
    if (fault || mv < 3350) {
        s->next_scan = 0;
        stop(s, FAULT, now);
        s->led = 0;
        return;
    }
    // A missing latch while armed must win over a coincident key or radio timeout.
    if (s->arm && !s->contact && (s->mode != SETTLE || now - s->since >= 1253)) {
        stop(s, FAULT, now);
        return;
    }
    if (key) {
        if (s->mode == OFF || s->mode == FAULT || s->mode == SLEEP) {
            state(s, SEEK, now);
            s->last = now;
        } else if (s->amp) {
            state(s, FADE, now);
            s->next_scan = 1;
        } else
            stop(s, OFF, now);
    }
    uint32_t age = now - s->last, d = now - s->since;
    if (s->mode == SETTLE) {
        if (d >= 10)
            s->unmute = true;
        if (age >= 2) {
            stop(s, s->arm ? FAULT : SEEK, now);
            return;
        }
        if (d >= 30)
            s->amp = true;
        // Charge the DC detectors at zero programme level. Reject stuck-high feedback.
        if (d >= 1250 && !s->arm) {
            if (!s->primed || s->contact) {
                stop(s, FAULT, now);
                return;
            }
            s->arm = true;
            s->since = now - 1250;
        } else if (d >= 1253 && s->arm) {
            if (!s->contact) {
                stop(s, FAULT, now);
                return;
            }
            state(s, RAMP, now);
        }
    }
    if ((s->mode == RAMP || s->mode == PLAY) && age >= 2)
        state(s, FADE, now);
    if (s->mode == FADE && now - s->since >= 3) {
        // Never re-clock the latch for a short erasure. Continue rendering digital silence.
        if (!s->recovering && !s->next_scan && s->arm && s->contact && s->amp && s->unmute &&
            s->power) {
            s->gain = 0;
            s->last_out = (Stereo){0, 0};
            s->locked = false;
            reset_fifo(s);
            state(s, REJOIN, now);
        } else {
            // A10: XSMT also drops CLEAR. Let both contacts open before EN.
            s->arm = s->unmute = false;
            if (now - s->since >= 7)
                s->amp = false;
            if (now - s->since >= 8)
                stop(s, s->next_scan ? OFF : SEEK, now);
        }
    }
    if (s->mode == REJOIN && now - s->since >= 60) {
        s->arm = s->unmute = false;
        if (now - s->since >= 64)
            s->amp = false;
        if (now - s->since >= 65)
            stop(s, SEEK, now);
    }
    if (s->mode == SEEK && age > 30000)
        state(s, SLEEP, now);
    else if (s->mode == SLEEP && d >= 1800) {
        state(s, SEEK, now);
        s->last = now - 29750;
    }
    s->led = s->mode == OFF || s->mode == SLEEP || s->mode == FAULT
                 ? 0
                 : ((now % (mv < 3600 ? 500 : 4000)) < 70 ? s->brightness : 0);
}

bool receive(Receiver *s, uint32_t now, const uint8_t *w, unsigned len, bool crc) {
    if (!crc || len != WIRE || get(w) != 0xa201) {
        s->rejected++;
        return false;
    }
    if (s->mode == OFF || s->mode == FAULT || s->mode == SLEEP || s->mode == FADE)
        return false;
    uint32_t id = get(w + 2) | ((uint32_t)get(w + 4) << 16);
    if (!id || (!s->pairing && id != s->id)) {
        s->rejected++;
        return false;
    }
    uint16_t seq = get(w + 6);
    if (s->mode == REJOIN && (!s->arm || !s->contact || !s->power || now - s->since >= 60))
        return false;
    if (!s->locked) {
        bool warm = s->mode == REJOIN;
        if (warm) {
            s->warm_joins++;
            s->recovering = true;
        }
        s->id = id;
        s->pairing = false;
        s->locked = true;
        s->joins++;
        s->power = true;
        reset_fifo(s);
        state(s, warm ? RAMP : SETTLE, now);
        s->expect = seq;
    }
    // Until VA and I2S have started, track the sender without building a stale queue.
    if (s->mode == SETTLE && now - s->since < 5) {
        s->last = now;
        s->expect = (uint16_t)(seq + 1);
        return true;
    }
    uint16_t gap = (uint16_t)(seq - s->expect);
    if (gap >= 32768) {
        s->late++;
        return false;
    }
    if (gap > 1 || depth(s) + FRAMES * (1 + gap) > 172) {
        s->lost += gap;
        s->overruns += gap <= 1;
        state(s, FADE, now);
        return false;
    }
    s->last = now;
    s->expect = (uint16_t)(seq + 1);
    if (gap) {
        s->lost++;
        Stereo a = s->ring[(s->wr - 1) & 255];
        int l = (int16_t)get(w + 8), r = (int16_t)get(w + 10);
        for (int i = 1; i <= FRAMES; i++)
            s->ring[s->wr++ & 255] = (Stereo){(int16_t)(a.l + (l - a.l) * i / (FRAMES + 1)),
                                              (int16_t)(a.r + (r - a.r) * i / (FRAMES + 1))};
    }
    for (int i = 0; i < FRAMES; i++)
        s->ring[s->wr++ & 255] =
            (Stereo){(int16_t)get(w + 8 + 4 * i), (int16_t)get(w + 10 + 4 * i)};
    return true;
}

static int16_t clip(float x) {
    return (int16_t)(x >= 32767 ? 32767 : x <= -32768 ? -32768 : x + (x < 0 ? -.5f : .5f));
}

static Stereo decay(Receiver *s) {
    s->last_out.l = (int16_t)(s->last_out.l * .94f);
    s->last_out.r = (int16_t)(s->last_out.r * .94f);
    return s->last_out;
}

// Compensated updates keep sub-tick errors when the steady offset is several frames.
static void smooth_update(float *v, float *res, float delta) {
    float d = delta - *res, next = *v + d;
    *res = (next - *v) - d;
    *v = next;
}

// Interpolate producer position at each DMA service to remove the packet staircase.
void arrival(Receiver *s, float age_us) {
    float a = age_us * .048f;
    s->arrival_phase = (a >= -1 && a <= FRAMES + 1) ? a - FRAMES * .5f : 0;
}

Stereo render_frame(Receiver *s) {
    // Call whether muted or not. rd is the oldest of the 64 FIR taps.
    if (s->mode == FADE)
        return decay(s);
    if (!s->locked)
        return (Stereo){0, 0};
    unsigned n = depth(s);
    if (!s->primed && n < PRIME)
        return (Stereo){0, 0};
    s->primed = true;
    // On late data the centre of the filter may still be fully available.
    // Extend only the unknown right edge. Never advance wr or fabricate packets.
    // The next receive overwrites the extension before publishing real data.
#ifndef STRICT_HISTORY
    if (n >= 56 && n < 64) {
        Stereo edge = s->ring[(s->wr - 1) & 255];
        for (unsigned i = n; i < 64; i++)
            s->ring[(s->rd + i) & 255] = edge;
        s->tail_holds++;
    }
    if (n < 56) {
#else
    if (n < 65) {
#endif
        if (s->amp) {
            s->underruns++;
            state(s, FADE, s->last);
            return decay(s);
        }
        return (Stereo){0, 0};
    }
    // Two-pole fill servo. Include sub-frame position and avoid rounding the 1.008 step.
    float position = (s->frac >> 8) * 0x1p-24f;
    // Fast acquisition followed by a narrower tracking loop. Preserve instantaneous trim.
    if (s->acquired < 190476 && ++s->acquired == 190476)
        s->base_trim = s->smooth2 * (.000055f - .000009f);
    if (s->acquired == 190476 && (s->smooth2 > 5.f || s->smooth2 < -5.f)) {
        s->acquired = 0;
        s->base_trim = 0;
    }
    bool tracking = s->acquired == 190476;
    float pole = tracking ? .000070f : .00030f;
    smooth_update(&s->smooth, &s->residue1,
                  pole * (((float)n - (TARGET - .5f)) + s->arrival_phase - position - s->smooth));
    smooth_update(&s->smooth2, &s->residue2, pole * (s->smooth - s->smooth2));
    float trim = s->base_trim + s->smooth2 * (tracking ? .000009f : .000055f);
    s->correction = trim > .00045f ? .00045f : trim < -.00045f ? -.00045f : trim;
    float l = 0, r = 0, p = position * 256;
    int k = (int)p;
    float f = p - k;
    for (int i = 0; i < 64; i++) {
        float a = taps[k][i] + f * (taps[k + 1][i] - taps[k][i]);
        Stereo v = s->ring[(s->rd + i) & 255];
        l += a * v.l;
        r += a * v.r;
    }
    uint32_t prev = s->frac;
    s->frac += 34359738u + (int32_t)(s->correction * 4294967296.f);
    s->rd = (uint16_t)(s->rd + 1 + (s->frac < prev));
    if (s->mode == RAMP) {
        s->gain += 1.f / 480;
        if (s->gain >= 1) {
            s->gain = 1;
            s->recovering = false;
            s->mode = PLAY;
        }
    }
    if (!s->amp)
        return (Stereo){0, 0};
    s->last_out = (Stereo){clip(l * s->gain), clip(r * s->gain)};
    return s->last_out;
}

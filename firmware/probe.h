#pragma once
// Bare-board transport test. Unique framing prevents accidental delivery to an audio peer.
#include "audio.h"

static inline unsigned slot_ticks(unsigned *rem) {
    unsigned v = FRAMES * 1000u + *rem;
    *rem = v % 3u;
    return v / 3;
}

static inline uint8_t pattern(unsigned i, uint32_t id, uint16_t seq) {
    if (i < 2)
        return i ? 0x72 : 0x55;
    if (i < 6)
        return (uint8_t)(id >> (8 * (i - 2)));
    if (i < 8)
        return (uint8_t)(seq >> (8 * (i - 6)));
    return (uint8_t)((i * 73u) ^ (seq * 31u) ^ (seq >> 8) ^ (id >> ((i & 3) * 8)));
}

static inline uint8_t tagged(unsigned i, uint32_t id, uint16_t seq, uint32_t run) {
    return i >= 8 && i < 12 ? (uint8_t)(run >> (8 * (i - 8))) : pattern(i, id, seq);
}

static inline bool valid_probe(const uint8_t *data, uint32_t id, uint32_t run, uint16_t *seq) {
    *seq = (uint16_t)(data[6] + 256u * data[7]);
    for (unsigned i = 0; i < WIRE; i++)
        if (data[i] != tagged(i, id, *seq, run))
            return false;
    return true;
}

#define PROBE_MAGIC 0x384D4549u
#define PERMISSION 0x504f4b31u
#define SHOT_SLOTS ((3999u * 48u - 1u) / FRAMES)
#define RECORDS 24000u
_Static_assert(SHOT_SLOTS <= RECORDS, "report capacity");

typedef struct {
    uint32_t magic, tx, frames, pair, run, state, armed, completed, skipped, crc, bad, holes,
        relocks;
    uint32_t last_ticks, started, min_elapsed, max_elapsed, channels, interior_timeouts;
    // 0 denotes missing. Slots store time relative to start + 1 in 16 MHz ticks.
    uint32_t stamp[RECORDS];
} Report;

_Static_assert(sizeof(Report) == 96076, "probe format");

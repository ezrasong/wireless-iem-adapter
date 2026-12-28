#pragma once
#include <stdint.h>
#include <stdbool.h>
#if defined(MID_SLOT) && defined(LONG_SLOT)
#error Choose one slot
#elif defined(MID_SLOT)
#define FRAMES 10
#define PRIME 90
#ifdef QUEUE_CONTROL
#define TARGET 84
#else
#define TARGET 82
#endif
#elif defined(LONG_SLOT)
#define FRAMES 12
#define PRIME 96
#define TARGET 90
#else
#define FRAMES 8
#define PRIME 88
#define TARGET 82
#endif
// Remain on one channel for a complete eight-dwell cycle plus 1 ms guard.
#define SCAN_US ((128u * FRAMES * 1000u + 47u) / 48u + 1000u)
// Packet bytes: 2-byte marker, 4-byte pair ID, 2-byte sequence, then 16-bit left/right pairs.
#define WIRE (8 + 4 * FRAMES)

typedef struct {
    int16_t l, r;
} Stereo;

typedef enum { OFF, SEEK, SETTLE, RAMP, PLAY, FADE, SLEEP, FAULT, REJOIN } Mode;

typedef struct {
    uint32_t id, last, next_scan, since;
    // Next packet sequence and the ring buffer read/write counters (in stereo frames).
    uint16_t expect, rd, wr;
    uint32_t lost, late, rejected, overruns, underruns, tail_holds, joins, warm_joins;
    bool primed, locked, pairing, power, amp, unmute, arm, contact, recovering;
    uint8_t brightness, led;
    Mode mode;
    // frac is the fractional source position. Each wrap advances the read counter once more.
    uint32_t frac, acquired;
    float base_trim, residue1, residue2;
    float correction, gain, smooth, smooth2, arrival_phase;
    Stereo ring[256], last_out;
} Receiver;

void tx_encode(uint8_t *w, uint32_t id, uint16_t seq, const Stereo *x);
void init_rx(Receiver *s, uint32_t id, uint32_t now);
void tick(Receiver *s, uint32_t now, unsigned battery_mv, bool key, bool fault);
bool receive(Receiver *s, uint32_t now, const uint8_t *w, unsigned len, bool crc);
void arrival(Receiver *s, float age_us);
Stereo render_frame(Receiver *s);
unsigned hop_mhz(uint16_t seq, uint32_t id);

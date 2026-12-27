#pragma once
// Bare-board transport test. Unique framing prevents accidental delivery to an audio peer.
#include "audio.h"
static inline unsigned slot_ticks(unsigned *rem){
    unsigned v=FRAMES*1000u+*rem;
    *rem=v%3u;return v/3;
}
static inline uint8_t pattern(unsigned i,uint32_t id,uint16_t seq){
    if(i<2)return i?0x71:0x55;
    if(i<6)return (uint8_t)(id>>(8*(i-2)));
    if(i<8)return (uint8_t)(seq>>(8*(i-6)));
    return (uint8_t)((i*73u)^(seq*31u)^(seq>>8)^(id>>((i&3)*8)));
}
static inline bool valid_probe(const uint8_t *data,uint32_t id,uint16_t *seq){
    *seq=(uint16_t)(data[6]+256u*data[7]);
    for(unsigned i=0;i<WIRE;i++)if(data[i]!=pattern(i,id,*seq))return false;
    return true;
}
typedef struct {uint32_t ticks,sequence,channel,elapsed;} Observation;
typedef struct {
    uint32_t state,armed,completed,skipped,crc,bad,holes,relocks,last_ticks,n,started;
    Observation event[4096];
} Report;
_Static_assert(sizeof(Report)==65580,"probe format");

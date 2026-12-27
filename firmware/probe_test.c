/* Native peripheral event mock. Does not model the radio PHY or instruction timing. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "probe.h"
#define BARE_PROBE
#define PROBE_TEST
#define PAIR_ID 0xdeda883bu
#define __DMB()
#define WDT_RR_RR_Reload 1
static struct {unsigned EVENTS_END,EVENTS_DISABLED,SUBSCRIBE_TXEN,CRCSTATUS,FREQUENCY,TASKS_DISABLE,STATE;} radio;
static struct {unsigned CC[6];} timer;
static struct {unsigned RR[1];} watchdog;
#define T (&timer)
#define R (&radio)
#define W (&watchdog)
#include "probe.c"

static const unsigned start=0xff123450u;
static unsigned ticks,when,seqno,acc,scenario;
static bool tx;
bool arm_slot(bool desktop,uint8_t *buf,uint16_t seq,uint32_t id){
    assert(!R->STATE&&buf==packet&&id==PAIR_ID&&desktop==tx);
    R->EVENTS_DISABLED=R->EVENTS_END=0;R->STATE=1;
    R->FREQUENCY=hop_mhz(seq,id)-2400;
    if(tx){
        uint16_t got;
        assert(valid_probe(packet,id,&got)&&got==seq);
        when=T->CC[1]-start+16*(18+40+2*(WIRE+10)+2);
    }
    return true;
}
static uint32_t now(void){
    ticks+=16;
    if(R->TASKS_DISABLE){R->TASKS_DISABLE=0;R->EVENTS_DISABLED=1;R->STATE=0;}
    if(tx){
        if(R->STATE&&ticks>=when){R->EVENTS_END=R->EVENTS_DISABLED=1;R->STATE=0;}
    }else if(ticks>=when){
        if(R->STATE&&R->FREQUENCY==hop_mhz((uint16_t)seqno,PAIR_ID)-2400&&
                !(scenario==1&&seqno==80)&&!(scenario==2&&seqno>=80&&seqno<150)){
            T->CC[0]=start+when;
            for(unsigned i=0;i<WIRE;i++)packet[i]=pattern(i,PAIR_ID,(uint16_t)seqno);
            R->CRCSTATUS=!(scenario==1&&seqno==100);
            if(scenario==1&&seqno==129)packet[WIRE-1]^=4;
            R->EVENTS_END=R->EVENTS_DISABLED=1;R->STATE=0;
        }
        when+=slot_ticks(&acc);seqno++;
        if(seqno==6000)permit=0;
    }
    return start+ticks;
}
static void reset_model(void){
    memset(&radio,0,sizeof radio);memset((void*)&report,0,sizeof report);
    ticks=seqno=acc=0;when=30000;permit=1;
}
static void save_shot(int desk){
    char file[80];
    sprintf_s(file,sizeof file,".tools/probe-%u-%s.bin",FRAMES,desk?"tx":"rx");
    FILE *f=NULL;
    assert(!fopen_s(&f,file,"wb")&&f);
    // The mock stops RX early. Supply nominal run metadata for the report decoder.
    report.state=3;report.started=start;report.last_ticks=start+(desk?ticks:192000000u);
    assert(fwrite((const void*)&report,sizeof report,1,f)==1);
    fclose(f);
}
int main(void){
    unsigned rem=0,stamp=0;
    for(unsigned k=0;k<100000;k++){stamp+=slot_ticks(&rem);assert(stamp==(k+1)*FRAMES*1000u/3u);}
    for(unsigned i=0;i<WIRE;i++)packet[i]=pattern(i,PAIR_ID,65535);
    uint16_t got=0;
    assert(valid_probe(packet,PAIR_ID,&got)&&got==65535);
    for(unsigned i=0;i<WIRE;i++){packet[i]^=1;assert(!valid_probe(packet,PAIR_ID,&got));packet[i]^=1;}
    reset_model();tx=true;transmit(start);
    assert(report.armed==report.completed&&report.completed>=3999*48/FRAMES-1&&report.completed<=3999*48/FRAMES);
    assert(!report.skipped&&!report.bad&&report.n==4096);
    save_shot(1);
    printf("TX %u scheduled completions, ",report.completed);
    tx=false;
    for(scenario=0;scenario<=2;scenario++){
        reset_model();listen(start);
        assert(report.n==4096);
        if(!scenario){save_shot(0);}
        if(!scenario)assert(report.completed==5999&&!report.holes&&!report.bad&&!report.crc&&!report.relocks);
        if(scenario==1)assert(report.crc==1&&report.bad==1&&report.holes==3&&report.completed==5996);
        if(scenario==2)assert(report.relocks==1&&report.holes>=70&&report.completed+report.holes==5999);
    }
    printf("PASS bare %u frames, timer rollover, 5999 RX events, loss, CRC, malformed body and reacquisition\n",FRAMES);
    return 0;
}

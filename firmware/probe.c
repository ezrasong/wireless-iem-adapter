/* Bare XIAO only. No card I/O, amplifier, simulated feedback or I2S.
 * The timer stands in for DMA only at the transmitter. One bounded shot per reset.
 */
#ifdef BARE_PROBE
#ifndef PROBE_TEST
#include "nrf.h"
#include "probe.h"
#include "fixture.h"
#include "pins.h"
#define R NRF_RADIO_S
#define T NRF_TIMER20_S
#define W NRF_WDT30_S
#endif
extern void configure_timing(bool);
extern void configure_radio(void);
extern bool arm_slot(bool,uint8_t*,uint16_t,uint32_t);
volatile Report report;
volatile uint32_t permit;
_Alignas(4) static uint8_t packet[WIRE];
#ifdef PROBE_TEST
static uint32_t now(void);
#else
static inline uint32_t now(void){T->TASKS_CAPTURE[3]=1;return T->CC[3];}
#endif
static void push(unsigned t,unsigned seq,unsigned elapsed){
    unsigned i=report.n;
    if(i<4096){
        report.event[i]=(Observation){t,seq,hop_mhz((uint16_t)seq,PAIR_ID),elapsed};
        report.n=i+1;
    }
}
static void transmit(uint32_t begin){
    unsigned next=begin+16000,rem=0;
    uint16_t seq=0,active=0;bool pending=false;
    while(1){
        unsigned t=now();
        if(t-begin>=64000000u||!permit)return;
        if(pending&&R->EVENTS_DISABLED){
            R->SUBSCRIBE_TXEN=0;
            if(R->EVENTS_END){report.completed++;push(t,active,t-T->CC[1]);}
            else report.bad++;
            pending=false;
        }
        if((int32_t)(t-next)<0)continue;
        if(next-begin+(FRAMES*1000u+2)/3>=64000000u)return;
        if(pending){report.skipped++;return;}
        T->CC[1]=next; // replaces the hardware ADC boundary
        next+=slot_ticks(&rem);
        for(unsigned i=0;i<WIRE;i++)packet[i]=pattern(i,PAIR_ID,seq);
        __DMB();
        if(arm_slot(true,packet,seq,PAIR_ID)){
            pending=true;active=seq;report.armed++;
        }else report.skipped++;
        seq++;W->RR[0]=WDT_RR_RR_Reload;
    }
}
static void listen(uint32_t begin){
    unsigned anchor=0,expected=0,phase=0,last=0;
    const unsigned period=(FRAMES*1000u+1)/3;
    bool locked=false,pending=false,cancel=false,seen=false;
    uint16_t seq=0,prev=0;
    while(1){
        unsigned t=now();
        if(t-begin>=192000000u||!permit)return;
        if(pending&&R->EVENTS_DISABLED){
            pending=false;__DMB();t=now();
            uint16_t got=0;
            if(!cancel&&R->EVENTS_END){
                if(!R->CRCSTATUS){report.crc++;if(locked){seq++;expected+=period;}}
                else if(!valid_probe(packet,PAIR_ID,&got)||hop_mhz(got,PAIR_ID)!=2400+R->FREQUENCY)
                    report.bad++;
                else{
                    uint32_t stamp=T->CC[0];
                    if(seen){
                        unsigned delta=(uint16_t)(got-prev);
                        if(!delta||delta>=32768){report.bad++;locked=false;continue;}
                        report.holes+=delta-1;
                    }
                    if(seen&&!locked)report.relocks++;
                    last=stamp;seen=true;prev=got;seq=(uint16_t)(got+1);
                    locked=true;expected=stamp+period;
                    report.completed++;push(stamp,got,t-stamp);
                }
            }
            cancel=false;
        }
        if(locked&&t-last>period*10u)locked=false;
        if(pending&&!cancel&&!R->EVENTS_END&&!R->EVENTS_DISABLED&&
            (locked?(int32_t)(t-expected)>64:t-anchor>SCAN_US*16)){
            if(locked){seq++;expected+=period;report.skipped++;}
            else phase+=16;
            cancel=true;R->TASKS_DISABLE=1;
        }
        if(!pending&&!R->STATE){
            anchor=t;pending=arm_slot(false,packet,locked?seq:(uint16_t)phase,PAIR_ID);
            if(pending)report.armed++;
            W->RR[0]=WDT_RR_RR_Reload;
        }
    }
}
#ifndef PROBE_TEST
void run_probe(void){
    configure_timing(DESKTOP);
    report.state=1;
    unsigned last=now(),ms=0,armed_at=0;Key k={0};
    while(1){
        unsigned t=now();
        if(t-last<16000)continue;
        last+=16000;ms++;
        drive(LED_PIN,(ms%1000)>=100);
        if(permit!=0x504f4b31u){armed_at=0;k=(Key){0};continue;}
        if(!armed_at)armed_at=ms;
        if(ms-armed_at>=15000){permit=0;continue;}
        if(edge(&k,!read_pin(KEY_PIN)))break;
    }
    drive(SWITCH_CTL,false);drive(SWITCH_PWR,true);
    unsigned t=now();while(now()-t<16000){}
    configure_radio();R->BASE0=0x926cad57u;
    W->CRV=8192;W->RREN=1;W->CONFIG=WDT_CONFIG_SLEEP_Run;W->TASKS_START=1;
    report.state=2;report.started=now();
    if(DESKTOP)transmit(report.started);else listen(report.started);
    R->SUBSCRIBE_TXEN=0;permit=0;
    if(R->STATE)R->TASKS_DISABLE=1;
    t=now();while(R->STATE&&now()-t<16000){}
    drive(SWITCH_PWR,false);drive(LED_PIN,true);
    report.last_ticks=now();report.state=R->STATE?4:3;
    for(;;)W->RR[0]=WDT_RR_RR_Reload;
}
#endif
#endif

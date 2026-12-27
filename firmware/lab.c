/* Experimental polling image. For bench supply + shield box + dummy loads only.
 * All DMA storage lives in RAM. Debugger watch variables constitute the event log.
 */
#include "nrf.h"
#include "audio.h"
#define I NRF_I2S20_S
#define R NRF_RADIO_S
#define P NRF_P1_S
#define ADC NRF_SAADC_S
#define X NRF_CLOCK_S
#ifndef DESKTOP
#define DESKTOP 0
#endif
#define PAIR_ID 0x41320001u
static Receiver rx;
static uint8_t wire[WIRE] __attribute__((aligned(4)));
static uint32_t dma[2][FRAMES];
static volatile int16_t sense __attribute__((aligned(4)));
volatile struct {uint32_t ms,slots,crc,missed,blocks,mv,failed,max_cycles;uint16_t depth;Mode mode;} logbook;
extern void apply_rx(const Receiver *,unsigned);
extern void configure_radio(void);
extern void configure_i2s(bool);
extern bool arm_slot(bool,uint8_t*,uint16_t,uint32_t);
extern void next_dma(bool,uint32_t*,unsigned);
extern uint32_t _stack,_load,_data,_edata,_bss,_end;
void boot(void);
void _start(void) __attribute__((alias("boot")));
static void trip(void){
    if(!DESKTOP){P->OUTCLR=(1<<6)|(1<<13)|(1<<5);P->DIRSET=(1<<6)|(1<<13)|(1<<5);}
    logbook.failed++;
    for(;;)__WFE();
}
__attribute__((section(".vectors"),used))
const uintptr_t vector[256]={(uintptr_t)&_stack,(uintptr_t)boot,[2 ... 255]=(uintptr_t)trip};
void __aeabi_memclr4(void *p,unsigned len){volatile unsigned char *q=p;while(len--)*q++=0;}
void __aeabi_memclr(void *p,unsigned len){__aeabi_memclr4(p,len);}
static void sample(void){
    ADC->CH[0].PSELP=(SAADC_CH_PSELP_CONNECT_AnalogInput<<SAADC_CH_PSELP_CONNECT_Pos)|(1u<<SAADC_CH_PSELP_PORT_Pos)|14;
    ADC->CH[0].CONFIG=(SAADC_CH_CONFIG_GAIN_Gain2_6<<SAADC_CH_CONFIG_GAIN_Pos)|(200u<<SAADC_CH_CONFIG_TACQ_Pos)|(4u<<SAADC_CH_CONFIG_TCONV_Pos);
    ADC->RESOLUTION=SAADC_RESOLUTION_VAL_12bit;ADC->ENABLE=1;
    ADC->RESULT.PTR=(uint32_t)&sense;ADC->RESULT.MAXCNT=2;
    ADC->EVENTS_STARTED=ADC->EVENTS_END=0;ADC->TASKS_START=1;
}
void boot(void){
    uint32_t *src=&_load;
    for(uint32_t *p=&_data;p<&_edata;)*p++=*src++;
    for(uint32_t *p=&_bss;p<&_end;)*p++=0;
    SystemInit();SystemCoreClockUpdate();
    unsigned mhz=SystemCoreClock/1000000u;
    if(mhz!=64&&mhz!=128)trip();
    if(!DESKTOP){init_rx(&rx,0,0);apply_rx(&rx,255);}
    P->PIN_CNF[9]=GPIO_PIN_CNF_PULL_Pullup<<GPIO_PIN_CNF_PULL_Pos;
    X->EVENTS_XOSTARTED=0;X->TASKS_XOSTART=1;
    unsigned timeout=4000000;
    while(!X->EVENTS_XOSTARTED)if(!--timeout)trip();
    SysTick->LOAD=0xffffff;SysTick->VAL=0;SysTick->CTRL=5;
    configure_radio();configure_i2s(DESKTOP);
    const unsigned block=DESKTOP?FRAMES:4;
    unsigned powered_at=0;
    unsigned phase=0,prev=SysTick->VAL,ms=0,frac=0,age=0,adc_age=0,button=0;
    bool first=true,enabled=false,stream=true,waiting=false;
    unsigned bank=0,voltage=0,arrival_clock=0;uint16_t seq=0;
    if(DESKTOP){next_dma(true,dma[0],block);I->TASKS_START=1;enabled=true;}
    for(;;){
        unsigned clock=SysTick->VAL,dt=(prev-clock)&0xffffff;prev=clock;
        frac+=dt;age+=dt;
        if(!DESKTOP&&ADC->EVENTS_STARTED){ADC->EVENTS_STARTED=0;ADC->TASKS_SAMPLE=1;}
        if(!DESKTOP&&ADC->EVENTS_END){
            ADC->EVENTS_END=0;ADC->TASKS_STOP=1;
            voltage=sense>0?(unsigned)sense*5400/4096:0;logbook.mv=voltage;adc_age=0;
        }
        if(frac>=mhz*1000){
            frac-=mhz*1000;ms++;logbook.ms=ms;
            button=(P->IN&(1u<<9))?0:button+1;
            if(!DESKTOP){
                if(ms==35||ms%500==0)sample();
                adc_age++;
                if(voltage||ms>50)tick(&rx,ms,voltage,button==40,adc_age>1200);
                logbook.mode=rx.mode;logbook.depth=(uint16_t)(rx.wr-rx.rd);
                if(rx.mode==SEEK&&button==2000){rx.id=0;rx.pairing=true;}
            }else if(button==40)stream=!stream;
        }
        if(!DESKTOP){
            if(!rx.power){
                if(enabled){
                    // Assert both mutes and stop digital outputs before dropping VA.
                    P->OUTCLR=(1u<<6)|(1u<<13);
                    I->EVENTS_STOPPED=0;I->TASKS_STOP=1;
                    unsigned spins=mhz*200;
                    while(!I->EVENTS_STOPPED)if(!--spins)trip();
                    I->ENABLE=0;enabled=false;
                }
                powered_at=ms;
            }
            apply_rx(&rx,(frac*256)/(mhz*1000));
            if(!enabled&&rx.power&&ms-powered_at>=3){
                I->ENABLE=1;
                first=true;bank=0;
                for(int i=0;i<2;i++)for(unsigned j=0;j<block;j++)dma[i][j]=0;
                next_dma(false,dma[0],block);I->EVENTS_TXPTRUPD=0;I->TASKS_START=1;enabled=true;
            }
            bool scan=voltage>=3350 && (rx.mode==SEEK||rx.mode==SETTLE||rx.mode==RAMP||rx.mode==PLAY);
            if(waiting&&R->EVENTS_DISABLED){
                waiting=false;
                if(scan&&R->EVENTS_END){
                    if(R->CRCSTATUS){
                        if(receive(&rx,ms,wire,WIRE,true)){logbook.slots++;seq=rx.expect;arrival_clock=clock;}
                    }else {logbook.crc++;if(rx.locked)seq++;}
                }
            }
            if(waiting&&(!scan||age>(rx.locked?FRAMES*21+12:4500)*mhz)){
                if(rx.locked)seq++;else phase+=16;
                R->TASKS_DISABLE=1;age=0;logbook.missed++;
            }
            if(scan&&!waiting&&!R->STATE){
                waiting=arm_slot(false,wire,rx.locked?seq:(uint16_t)phase,rx.id);age=0;
            }
        }
        if(!enabled||!(DESKTOP?I->EVENTS_RXPTRUPD:I->EVENTS_TXPTRUPD))continue;
        I->EVENTS_RXPTRUPD=0;I->EVENTS_TXPTRUPD=0;
        unsigned before=SysTick->VAL;
        if(!first){
            if(DESKTOP){
                Stereo input[FRAMES];
                for(int i=0;i<FRAMES;i++)input[i]=(Stereo){(int16_t)dma[bank][i],(int16_t)(dma[bank][i]>>16)};
                if(stream&&ms>2500&&!R->STATE){
                    tx_encode(wire,PAIR_ID,seq,input);
                    if(arm_slot(true,wire,seq,PAIR_ID))logbook.slots++;
                }else logbook.missed++;
                seq++;
            }else{
                arrival(&rx,(float)((arrival_clock-clock)&0xffffff)/mhz);
                for(unsigned i=0;i<block;i++){
                    Stereo v=render_frame(&rx);dma[bank][i]=(uint16_t)v.l|((uint32_t)(uint16_t)v.r<<16);
                }
            }
        }else {first=false;bank=1;}
        next_dma(DESKTOP,dma[bank],block);bank^=1;
        unsigned elapsed=(before-SysTick->VAL)&0xffffff;
        if(elapsed>logbook.max_cycles)logbook.max_cycles=elapsed;
        if(elapsed>mhz*(DESKTOP?FRAMES*20:80))trip();
        logbook.blocks++;
    }
}

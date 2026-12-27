/* nRF54L15 application-core peripheral adapter. Secure context, HFXO already on.
 * No RF activity at reset. Board timing, regulatory coverage and RF settings unqualified.
 * Caller owns interrupts, power domains and DMA buffers (aligned RAM, retained to completion).
 */
#include "audio.h"
#include "nrf54l15_types.h"
#include "nrf54l15_global.h"
#define I NRF_I2S20_S
#define R NRF_RADIO_S
#define P NRF_P1_S
static void drive(unsigned pin,bool high){
    if(high)P->OUTSET=1u<<pin;else P->OUTCLR=1u<<pin;
    P->DIRSET=1u<<pin;
}
void apply_rx(const Receiver *s,unsigned pwm_phase){
    if(!s->amp)drive(6,false);
    if(!s->unmute)drive(13,false);
    drive(5,s->power);
    if(s->unmute&&s->power)drive(13,true);
    if(s->amp&&s->unmute&&s->power)drive(6,true);
    drive(4,pwm_phase<s->led);
}
void configure_i2s(bool desktop){
    I->ENABLE=0;
    I->CONFIG.MODE=desktop?I2S_CONFIG_MODE_MODE_Slave:I2S_CONFIG_MODE_MODE_Master;
    I->CONFIG.RXEN=desktop;I->CONFIG.TXEN=!desktop;
    I->CONFIG.MCKEN=!desktop;I->CONFIG.MCKFREQ=I2S_CONFIG_MCKFREQ_MCKFREQ_32MDIV21;
    I->CONFIG.RATIO=I2S_CONFIG_RATIO_RATIO_32X;
    I->CONFIG.SWIDTH=desktop?I2S_CONFIG_SWIDTH_SWIDTH_16BitIn32:I2S_CONFIG_SWIDTH_SWIDTH_16Bit;
    I->CONFIG.FORMAT=I2S_CONFIG_FORMAT_FORMAT_I2S;
    I->CONFIG.ALIGN=0;I->CONFIG.CHANNELS=0;
    I->PSEL.MCK=0x80000000u;I->PSEL.SCK=32+11;I->PSEL.LRCK=32+12;
    I->PSEL.SDIN=desktop?42:0x80000000u;I->PSEL.SDOUT=desktop?0x80000000u:42;
    for(unsigned n=10;n<=12;n++){
        if(desktop)P->PIN_CNF[n]=0;else drive(n,false);
    }
    I->ENABLE=1;
}
void next_dma(bool desktop,uint32_t *buffer,unsigned words){
    // nRF54L15 I2S_RXTXD_MAXCNT counts bytes, unlike earlier Nordic parts.
    I->RXTXD.MAXCNT=words*sizeof(*buffer);
    if(desktop)I->RXD.PTR=(uint32_t)buffer;
    else I->TXD.PTR=(uint32_t)buffer;
}
void configure_radio(void){
    R->MODE=RADIO_MODE_MODE_Nrf_4Mbit_0BT6;
    R->TXPOWER=RADIO_TXPOWER_TXPOWER_0dBm;
    R->TIMING=RADIO_TIMING_RU_Fast<<RADIO_TIMING_RU_Pos;
    R->BASE0=0xd2ba6384u;R->PREFIX0=0xa7;R->TXADDRESS=0;R->RXADDRESSES=1;
    R->PCNF0=RADIO_PCNF0_PLEN_16bit<<RADIO_PCNF0_PLEN_Pos;
    R->PCNF1=WIRE|(WIRE<<RADIO_PCNF1_STATLEN_Pos)|(4u<<RADIO_PCNF1_BALEN_Pos)|RADIO_PCNF1_WHITEEN_Msk;
    R->CRCCNF=RADIO_CRCCNF_LEN_Three;R->CRCINIT=0xffffff;R->CRCPOLY=0x100065b;
    R->SHORTS=RADIO_SHORTS_READY_START_Msk|RADIO_SHORTS_PHYEND_DISABLE_Msk;
}
bool arm_slot(bool desktop,uint8_t *buf,uint16_t seq,uint32_t id){
    if(R->STATE||((uintptr_t)buf&3u))return false;
    unsigned channel=hop_mhz(seq,id)-2400;
    R->FREQUENCY=channel;R->DATAWHITE=(R->DATAWHITE&~RADIO_DATAWHITE_IV_Msk)|(((channel&63u)|64u)<<RADIO_DATAWHITE_IV_Pos);
    R->PACKETPTR=(uint32_t)buf;
    R->EVENTS_END=0;R->EVENTS_DISABLED=0;
    if(desktop)R->TASKS_TXEN=1;else R->TASKS_RXEN=1;
    return true;
}

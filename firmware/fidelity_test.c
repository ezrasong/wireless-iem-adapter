/* Measure residual of complete packet, queue and clock correction chain on host. */
#include "audio.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
int main(void){
    uint8_t wire[WIRE]; Stereo x[FRAMES];
    for(int jitter=0;jitter<=2;jitter+=2)for(int ppm=-100;ppm<=100;ppm+=100){
        uint32_t random=21957;
        Receiver s;init_rx(&s,0,0);
        double rate=32000000./672*(1.+ppm*1.e-6);
        char name[100];sprintf(name,".tools/tone%d-%d.raw",ppm,jitter);
        FILE *file=fopen(name,"wb");assert(file);
        unsigned src=0,seq=0;
        for(int k=0;k<10*rate;k+=4){
            double t=k/rate+.000037;
            unsigned now=(unsigned)(t*1000);tick(&s,now,3850,false,false);
            while((src+FRAMES)/48000.+(WIRE+10)*.000002+.000075<=t){
                for(int j=0;j<FRAMES;j++,src++){
                    double phase=6.283185307179586*src/48000;
                    x[j]=(Stereo){(int16_t)lround(29000*sin(997*phase)),(int16_t)lround(29000*sin(19001*phase))};
                }
                tx_encode(wire,717,(uint16_t)seq++,x);
                assert(receive(&s,now,wire,WIRE,true));
            }
            random=random*1664525u+1013904223u;
            float noise=jitter*((float)(random>>8)/8388608.f-1.f);
            arrival(&s,(float)((t-(src/48000.+(WIRE+10)*.000002+.000075))*1e6)+noise);
            for(int j=0;j<4;j++){
                Stereo y=render_frame(&s);
                assert(fwrite(&y,sizeof(y),1,file)==1);
            }
        }
        assert(s.mode==PLAY&&!s.underruns&&!s.overruns);
        fclose(file);
    }
}

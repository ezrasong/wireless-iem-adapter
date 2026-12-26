"""Offline wired reference vs radio capture. Requires numpy and scipy."""
import sys
from scipy.io import wavfile
from scipy import signal
import numpy as np
fs=48000
if len(sys.argv)==1:
    x=np.zeros((fs*5,2))
    for i in range(2):
        t=np.arange(fs)/fs
        x[(1+2*i)*fs:(2+2*i)*fs,i]=.05*signal.chirp(t,300,1,12000)*np.hanning(fs)
    wavfile.write('probe.wav',fs,(x*32767).astype('int16'))
    print('Created probe.wav. Play with IEMs disconnected.')
    quit()
rate,x=wavfile.read(sys.argv[1])
if x.ndim!=2 or x.shape[1]!=2: sys.exit('Use two simultaneous capture channels.')
a,b=x.astype(float).T
a-=a.mean(); b-=b.mean()
if min(a.std(),b.std())==0:sys.exit('Missing signal')
cc=signal.correlate(b,a,mode='full',method='fft')/(np.linalg.norm(a)*np.linalg.norm(b))
lags=signal.correlation_lags(len(b),len(a))
idx=np.argmax(abs(cc))
print('Delay %.3f ms, correlation %.3f'%(1000*lags[idx]/rate,cc[idx]))
if abs(cc[idx])<.6 or abs(lags[idx])>rate*.2:print('Unreliable. Check routing and levels.')

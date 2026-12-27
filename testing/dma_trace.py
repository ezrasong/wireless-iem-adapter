"""Decode frozen ARM trace_data. Checks observations, never infers actual RF or audio latency."""
import argparse,json,struct,math
from pathlib import Path
fmt=struct.Struct('<8I')
def delta(a,b):return (a-b)&0xffffffff
def analyze(raw,side,frames):
    if len(raw)!=2048*fmt.size:raise ValueError('expected exactly 65536 bytes')
    rows=list(fmt.iter_unpack(raw))
    expected=frames*16000/48 if side=='tx' else 1344
    periods=[delta(r[0],p[0]) for p,r in zip(rows,rows[1:])]
    if not any(periods) or any(r[1]>r[2] for r in rows):raise ValueError('blank or inconsistent capture')
    def stats(y):
        a=sorted(y)
        return dict(min=a[0]/16,p50=a[len(a)//2]/16,p99=a[math.ceil(.99*len(a))-1]/16,max=a[-1]/16)
    c=[delta(rows[-1][i],rows[0][i]) for i in range(3,6)]
    if max(c)>4096:raise ValueError('counter reset or invalid capture')
    return dict(side=side,frames=frames,interval_us=stats(periods),lag_us=stats([r[1] for r in rows]),
        service_us=stats([r[2] for r in rows]),interval_outside_2ticks=sum(abs(x-expected)>2 for x in periods),
        late=sum(r[2]>=expected for r in rows),accepted_or_armed=c[0],missed=c[1],crc=c[2],
        nonstreaming=sum(r[6]!=(1 if side=='tx' else 4) for r in rows),
        depth=[min(r[7] for r in rows),max(r[7] for r in rows)],
        tx_lag_over_15us=sum(r[1]>=240 for r in rows) if side=='tx' else None)
def test():
    for side in ['tx','rx']:
        for frames in [8,10,12]:
            ts=frames*16000/48 if side=='tx' else 1344
            def synth(fault=False):
                return b''.join(fmt.pack((0xffffff00+round((i+int(fault and i>=40))*ts))&0xffffffff,
                    7,5000 if i==100 and fault else 100,(0xffffff00+i)&0xffffffff,int(fault and i>90),0,
                    1 if side=='tx' else 4,0 if side=='tx' else 80) for i in range(2048))
            for f in [True,False]:
                r=analyze(synth(f),side,frames)
                assert r['late']==r['missed']==r['interval_outside_2ticks']==int(f)
                assert r['accepted_or_armed']==2047 and r['nonstreaming']==0
            for bad in [bytes(65536),synth()[:-1]]:
                try:analyze(bad,side,frames)
                except ValueError:continue
                raise AssertionError()
    print('PASS DMA trace regression, wraps, skipped boundaries, late service, blank and truncated captures')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture',type=Path,nargs='?')
    p.add_argument('--side',choices=['tx','rx'])
    p.add_argument('--frames',type=int,choices=[8,10,12])
    p.add_argument('--self-test',action='store_true')
    a=p.parse_args()
    if a.self_test:test()
    elif not (a.capture and a.side and a.frames):p.error('capture, --side and --frames required')
    else:print(json.dumps(analyze(a.capture.read_bytes(),a.side,a.frames),indent=2))
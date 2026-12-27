"""Analyze bounded bare-board report dumps. This script has no programmer or radio interface."""
from pathlib import Path
import argparse,struct,json
HEADER=struct.Struct('<11I')
EVENT=struct.Struct('<4I')
SIZE=HEADER.size+4096*EVENT.size
def channel(seq,pair):return 2400+[6,49,19,74,37,59,12,69][((seq>>4)^pair)&7]
def delta(t,u):return (t-u)&0xffffffff
def planned(n):return (3999*48-1)//n
def analyze(raw,tx,n,pair):
    if len(raw)!=SIZE:raise ValueError('dump exactly 65580 bytes')
    state,armed,total,skips,crc,bad,holes,relocks,end,count,start=HEADER.unpack_from(raw)
    if state!=3 or count!=min(total,4096) or total>armed:raise ValueError('not a completed shot or corrupt counters')
    rows=[EVENT.unpack_from(raw,HEADER.size+i*16) for i in range(count)]
    if any(seq>65535 or channel(seq,pair)!=freq or delta(t,start)>delta(end,start) for t,seq,freq,lag in rows):
        raise ValueError('channel, identity or timestamp mismatch')
    times=[delta(y[0],x[0]) for x,y in zip(rows,rows[1:])]
    gaps=[(y[1]-x[1])&65535 for x,y in zip(rows,rows[1:])]
    if any(not a or a>=32768 for a in gaps) or any(not t for t in times):raise ValueError('duplicate or late')
    if not tx and sum(g-1 for g in gaps)>holes:raise ValueError('lost count inconsistent')
    residual=[abs(t-n*1000*g/3)/16 for g,t in zip(gaps,times)]
    skew=max(residual,default=None)
    max_elapsed=max((r[3]/16 for r in rows),default=None)
    k=planned(n)
    ok=bool(count==4096 and not (crc or bad or holes or relocks) and
            all(g==1 for g in gaps) and skew is not None and skew<=4 and
            max_elapsed<n*1000/48 and (not tx or max_elapsed>=18+2*(8+4*n+10)))
    duration_ms=delta(end,start)/16000
    if tx:ok=ok and armed==total==k and not skips and 3999<=duration_ms<=4002
    else:ok=ok and k-256<=total<=k and 11999<=duration_ms<=12002
    return dict(side='TX' if tx else 'RX',frames=n,clean_window=ok,duration_ms=duration_ms,armed=armed,
        completed=total,planned_tx=k,timeouts_or_skips=skips,crc=crc,bad=bad,missing_after_first=holes,
        reacquisitions=relocks,events=count,max_interval_error_us=skew,max_elapsed_us=max_elapsed,
        first_sequence=rows[0][1] if rows else None)
def mock_bridge():
    for n in (8,10,12):
        for side in ['tx','rx']:
            a=analyze(Path(f'.tools/probe-{n}-{side}.bin').read_bytes(),side=='tx',n,0xdeda883b)
            if side=='tx':assert a['clean_window'],a
            else:
                # C mock stops after 5999 completed packets. Intentionally too short for acceptance.
                assert a['completed']==5999 and a['max_interval_error_us']<.1 and not a['clean_window'],a
    print('PASS six C mock dumps decoded, all three truncated RX shots rejected')

def test():
    for n in (8,10,12):
        for tx in (True,False):
            pair=501;start=0xfffda000
            def sample():
                raw=bytearray(SIZE);total=planned(n)
                HEADER.pack_into(raw,0,3,total,total,0,0,0,0,0,(start+16000000*(4 if tx else 12))&0xffffffff,4096,start)
                for i in range(4096):
                    t=(start+24000+i*n*1000//3)&0xffffffff
                    EVENT.pack_into(raw,HEADER.size+i*16,t,i,channel(i,pair),16*(96+8*n) if tx else 32)
                return raw
            raw=sample()
            assert analyze(raw,tx,n,pair)['clean_window']
            for index in (4,5,6,7):
                data=bytearray(raw);struct.pack_into('<I',data,index*4,1)
                assert not analyze(data,tx,n,pair)['clean_window']
            for idx in (0,HEADER.size+8,HEADER.size+20,-1):
                data=bytearray(raw)
                if idx<0:data.pop()
                else:struct.pack_into('<I',data,idx,0)
                try:analyze(data,tx,n,pair)
                except ValueError:pass
                else:raise AssertionError(idx)
    print('PASS probe parser, 6 synthetic windows and 48 negative controls')
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('side',choices=['tx','rx','test','mock'])
    parser.add_argument('file',nargs='?',type=Path)
    parser.add_argument('--frames',type=int,choices=[8,10,12],default=10)
    parser.add_argument('--pair',type=int)
    a=parser.parse_args()
    if a.side=='test':test()
    elif a.side=='mock':mock_bridge()
    else:
        if not a.file:parser.error('supply binary report dump')
        r=analyze(a.file.read_bytes(),a.side=='tx',a.frames,a.pair or int(Path('firmware/build/pair-id.txt').read_text()))
        print(json.dumps(r,indent=2))
        raise SystemExit(0 if r['clean_window'] else 1)

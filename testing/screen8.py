"""Offline guard incoming inspection. No argument runs self-tests and emits a BLANK template."""
import sys,csv,math
from pathlib import Path
from itertools import product
fields='ref deg_C bias_V metric specimen value uncertainty_plus_drift'.split()
def rules():
    for temp in (15,25,35):
        for i,r in enumerate((100000,100000,100000,100000,10000,200,10000),29):
            tol=.0015 if i==34 else .0005
            yield ('R'+str(i),str(temp),'-','ohm'),(r*(1-tol),r*(1+tol))
        for i,bias in product(('C32','C33'),('1.55','1.65','1.75')):
            yield (i,str(temp),bias,'effective_uF'),(1.5,2.45)
            yield (i,str(temp),bias,'leakage_nA'),(-3.,3.)
limits=dict(rules())
def inspect(rows):
    seen=set();ids={}
    for row in rows:
        if len(row)!=7:raise ValueError('invalid column count')
        key=tuple(row[:4]);ref=row[0]
        if key in seen or key not in limits:raise ValueError(f'duplicate or unknown {key}')
        seen.add(key)
        sn=row[4].strip()
        if not sn or ids.setdefault(ref,sn)!=sn or len(set(ids.values()))!=len(ids):
            raise ValueError('invalid or reused specimen '+ref)
        v,u=map(float,row[-2:]);lo,hi=limits[key]
        if not (math.isfinite(v) and 0<u<math.inf and lo<=v-u and v+u<=hi):
            raise ValueError(f'out of bounds {key}')
    if seen!=set(limits):raise ValueError('incomplete screen')
def test():
    rows=[[*k,k[0]+'-test',str((lo+hi)/2),str((hi-lo)/8)] for k,(lo,hi) in rules()]
    inspect(rows)
    cases=[rows[1:],rows+[rows[0]]]
    for i,col,v in [(0,0,'R01'),(0,4,''),(0,4,'R30-test'),(0,5,'100051'),(5,5,'200.4'),
            (7,5,'2.5'),(8,5,'-3.0'),(8,5,'3.0'),(7,5,'nan'),(1,6,'0'),(1,6,'inf'),(0,6,'-1')]:
        bad=[r[:] for r in rows];bad[i][col]=v;cases.append(bad)
    for bad in cases:
        try:inspect(bad)
        except ValueError:continue
        raise AssertionError('bad inputs accepted')
    print('A8 simulated incoming inspection',len(rows),'points and',len(cases),'negative controls passed')
    with open('testing/guard8-blank.csv','w',newline='') as f:
        w=csv.writer(f);w.writerow(fields);w.writerows([*k,'','',''] for k in limits)
if __name__=='__main__':
    if len(sys.argv)==1:test()
    elif len(sys.argv)==2:
        with Path(sys.argv[1]).open(encoding='utf-8-sig',newline='') as f:
            data=csv.reader(f)
            if next(data,None)!=fields:raise ValueError('wrong header')
            inspect(data)
        print('Incoming data in model limits only. Verify installed transfer, faults and protection separately.')
    else:raise SystemExit('Provide one completed CSV or no argument for self-tests')

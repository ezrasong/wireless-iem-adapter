"""Independent A6 cross-checks against plotted features and linked ARM files."""
from pathlib import Path
from struct import unpack_from
from hashlib import sha256
import re,csv,json
from local import selftest
from probe import test
if not __debug__:raise RuntimeError('Run without -O')
selftest();test()
root=Path('firmware/build')
identity=int((root/'pair-id.txt').read_text().strip())
assert 0<identity<2**32
images=[['file','sha256','pair','frames','board','transport','trace','swd_address_hex','bytes','symbol']]
for card in ['receiver','transmitter']:
    for variant in ['.','xiao-local-10']+[f'xiao-probe-{n}' for n in (8,10,12)]+['xiao-rf-'+str(n)+suffix for n in (8,10,12) for suffix in ('','-trace')]:
        path=root/variant/(card+'.elf')
        probe='probe' in variant;xiao=variant!='.';local='local' in variant;trace='trace' in variant;tx=card=='transmitter'
        frames=int(variant.split('-')[2]) if xiao else 8
        raw=path.read_bytes()
        assert raw[:6]==b'\x7fELF\x01\x01' and unpack_from('<H',raw,18)[0]==40
        sh=unpack_from('<I',raw,32)[0];size,n,idx=unpack_from('<HHH',raw,46)
        def section(i):return unpack_from('<10I',raw,sh+i*size)
        def body(i):
            a=section(i)
            return raw[a[4]:a[4]+a[5]]
        def string(buf,i):return buf[i:buf.index(b'\0',i)].decode()
        sections={string(body(idx),section(i)[0]):i for i in range(n)}
        v=sections['.vectors']
        assert section(v)[3]==0 and len(body(v))==1024
        stack,entry=unpack_from('<II',body(v))
        assert stack==0x20020000 and entry==unpack_from('<I',raw,24)[0] and entry&1
        pins=[42,43,39,36,65,68,38,66,37] if xiao else [42,43,44,46,34,35,38,45,37]
        assert list(unpack_from('<16I',body(sections['.identity'])))==[0x49454d38 if probe else 0x49454d36,identity,tx,frames,xiao,local,trace,*pins]
        table=sections['.symtab'];symbols={}
        for o in range(0,len(body(table)),16):
            name,addr,count=unpack_from('<III',body(table),o)
            symbols[string(body(section(table)[6]),name)]=(addr,count)
        assert ('configure_radio' in symbols)==('arm_slot' in symbols)==(not local)
        assert ('trace_data' in symbols)==trace and ('capture' in symbols)==(local and tx)
        if probe:
            assert all(s not in symbols for s in ('apply_rx','configure_i2s','next_dma','render_frame'))
            assert symbols['report'][1]==96076 and symbols['permit'][1]==symbols['run_id'][1]==4
        for sym in (['permit','run_id','report'] if probe else [])+['logbook']+(['capture','captured'] if local and tx else [])+(['trace_data','trace_start','trace_done','trace_count'] if trace else []):
            addr,count=symbols[sym]
            assert 0x20000000<=addr and addr+count<=0x2001e000
            if sym=='trace_data':assert count==98304
            if sym=='capture':assert count==16384
            images.append([path.as_posix(),sha256(raw).hexdigest(),identity,frames,'XIAO' if xiao else 'A5','probe' if probe else 'local' if local else 'RF',trace,hex(addr),count,sym])
with open(root/'images.csv','w',newline='') as f:csv.writer(f).writerows(images)
print('22 ARM images, reset and personality, matched pair, capture symbols, RF functions absent from local pair')
for board in ['bench_rx','bench_tx','bench_rx10']:
    a10=board=='bench_rx10'
    fab=Path('manufacturing/A10-HOLD' if a10 else 'manufacturing/A6-HOLD',board,'fab')
    rx=board!='bench_tx'
    drl=(fab/(board+'-PTH.drl')).read_text()
    assert 'T2C1.000' in drl
    holes=[(round(float(x)-80,2),round(-float(y)-50,2)) for x,y in re.findall(r'X([.0-9]+)Y(-[.0-9]+)',drl.split('\nT2\n')[1])]
    expected=[(round(10.15+2.54*i,2),y) for i in range(8) for y in (2.41,4.95)]
    expected+=([(2.5,24),(2.5,26.54)] if rx else [(3.5,15),(6.04,15)])
    assert sorted(holes)==sorted(expected)
    # Independent nominal land dimensions. KiCad positive plot, no mirror, 4.6 mm format.
    lands=[]
    if not rx:
        lands=[(x,y,.85,1.09) for x in (34.635,37.365) for y in (32.005,33.795)]
    else:
        for yc in (39.25,41.7):
            for sign in (-1,1):
                lands.extend([(25,yc+sign*.75,.6,.4),(26.325,yc+sign*.5125,.95,.6)])
        lands.extend([(x,y,.6,.24) for x in (30.6,33.4) for y in (31,31.5,32,32.5,33)])
    if a10:
        lands.append((15.3,45,1.1,.6))
        for x,y,s in ((14,45,1),(23.1,15.75,-1)):
            lands.extend([(x+s*i*1.3,y+s*j*.95,1.1,.6) for i,j in ((-1,-1),(-1,0),(-1,1),(1,1),(1,-1))])
        lands.extend([(x,y,.9,.4) for x in (3.4,5.6) for y in (15.15,15.8,16.45)])
    for ext in ('gtl','gtp','gts'):
        layer=next(fab.glob('*.'+ext)).read_text()
        assert '%FSLAX46Y46*%' in layer and '%LPC*%' not in layer
        shapes={int(k):(float(w),float(h)) for k,w,h in re.findall(r'%ADD(\d+)R,([.0-9]+)X([.0-9]+)\*%',layer)}
        rects=set()
        for l in layer.splitlines():
            m=re.fullmatch(r'D(\d+)\*',l)
            if m:active=int(m[1])
            m=re.fullmatch(r'X(\d+)Y(-\d+)D03\*',l)
            if m and active in shapes:rects.add((int(m[1]),int(m[2]),*shapes[active]))
        add=([(32,31.37,1.5,1.06),(32,32.63,1.5,1.06)] if ext=='gtp' else [(32,32,1.65,2.4)]) if rx else []
        for x,y,w,h in lands+add:
            assert (round((x+80)*1e6),-round((y+50)*1e6),w,h) in rects,(board,ext,x,y,w,h)
    print(board,'18 plated holes and',len(lands),'peripheral lands in copper, paste and mask checked')
    fit=json.loads(Path('mechanical/bench/fit10.json' if a10 else 'mechanical/bench/fit.json').read_text())
    assert fit[board]['overlap_mm3']==0 and fit[board]['underside_leads_modeled']==18
    assert fit['centered_min_side_clearance_mm']>0 and fit['J3_min_rail_clearance_mm']>0
    if a10:continue
    groups=list(csv.DictReader((fab.parent/'grouped-review.csv').open()))
    assert all(r['A6 candidate MPN'] for r in groups)
# Worst-case screening bounds while V33 is on and all other IC pins are modeled open.
v=3.4
def off(r,*feed):
    g=sum(1/(s*.999) for s in feed)
    return v*g/(g+1/(r*1.001))
pre=off(330,22100,100000) # capacitor could retain V33
neg=off(1200,41600)
assert pre<.065 and neg<.1
sweeps=list(csv.DictReader(open('simulation/ac-bench.csv')))
assert len(sweeps)==6*421 and max(float(r['buffer_dB']) for r in sweeps)<3
log=Path('simulation/bench.log').read_text()
assert len(re.findall('sweep ',log))==6
noise=float(re.search(r'onoise_total = (\S+)',log)[1])
assert 0<noise<1e-6
print('Off-state resistor model PRE <= %.2f mV, NEG <= %.2f mV. Simulated amp noise %.3f uV.'%(1000*pre,1000*neg,noise*1e6))

out=json.loads(Path('simulation/output-bench.json').read_text())
pair=[out[k]['total_ohms_typ_excluding_return_contacts_solder'] for k in ['LEFT','RIGHT']]
assert all(.37<x<.38 for x in pair)
print('A6 predicted signal paths %.4f and %.4f ohm before contacts and return. Cradle reports checked.'%tuple(pair))

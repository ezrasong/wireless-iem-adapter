import pcbnew as p
b=p.BOARD()
mm=p.FromMM
def v(x,y):return p.VECTOR2I(mm(x+80),mm(y+60))
ns={}
for n in 'G V+ V- L R Lin Rin Lbuf Rbuf Lo Ro'.split():
 ns[n]=p.NETINFO_ITEM(b,n);b.Add(ns[n])
def part(ref,val,x,y,nets,rot=0):
 d,name={'U':('Package_SO','SOIC-8_3.9x4.9mm_P1.27mm'),'R':('Resistor_SMD','R_0805_2012Metric'),'C':('Capacitor_SMD','C_0805_2012Metric'),'J':('Connector_PinHeader_2.54mm','PinHeader_1x03_P2.54mm_Vertical')}[ref[0]]
 f=p.FootprintLoad('/usr/share/kicad/footprints/'+d+'.pretty',name);f.SetReference(ref);f.SetValue(val);f.SetPosition(v(x,y));f.SetOrientationDegrees(rot);b.Add(f)
 f.Reference().SetVisible(False);f.Value().SetVisible(False)
 for i,n in enumerate(nets.split()):f.FindPadByNumber(str(i+1)).SetNet(ns[n])
def path(n,*pts,layer=p.F_Cu):
 for a,c in zip(pts,pts[1:]):
  t=p.PCB_TRACK(b);t.SetLayer(layer);t.SetStart(v(*a));t.SetEnd(v(*c));t.SetWidth(mm(.35));t.SetNet(ns[n]);b.Add(t)
def via(n,x,y):
 t=p.PCB_VIA(b);t.SetPosition(v(x,y));t.SetDrill(mm(.35));t.SetWidth(mm(.75));t.SetNet(ns[n]);b.Add(t)
def label(s,x,y):
 t=p.PCB_TEXT(b);t.SetText(s);t.SetPosition(v(x,y));t.SetTextSize(vv);t.SetTextThickness(mm(.12));t.SetLayer(p.F_SilkS);b.Add(t)
vv=p.VECTOR2I(mm(.85),mm(.85))
e=p.PCB_SHAPE(b);e.SetShape(p.SHAPE_T_RECT);e.SetStart(v(0,0));e.SetEnd(v(40,30));e.SetLayer(p.Edge_Cuts);e.SetWidth(mm(.05));b.Add(e)
part('U1','OPA1688ID',20,15,'Lbuf Lbuf Lin V- Rin Rbuf Rbuf V+')
for i,s,ch in [(1,-1,'L'),(2,1,'R')]:
 X=lambda d:20+s*d
 y=15.635 if s<0 else 16.905; o=13.095 if s<0 else 14.365
 part('J'+str(i),ch,X(17),10.555,ch+'o G '+ch)
 part('R'+str(i),'0.47',X(12),10.555,ch+'buf '+ch+'o',180 if s<0 else 0)
 part('C'+str(i),'2.2u',X(12),y,ch+'in '+ch,180 if s<0 else 0)
 part('R'+str(i+2),'10k',X(9),19,ch+'in G',-90)
 path(ch,(X(17),15.635),(X(13),y))
 path(ch+'in',(X(11),y),(X(9),y),(X(2.5),y))
 path(ch+'in',(X(9),y),(X(9),18))
 path(ch+'buf',(X(2.5),13.095 if s<0 else 14.365),(X(4),o),(X(7),o),(X(10),10.555),(X(11),10.555))
 path(ch+'buf',(X(4),o),(X(4),o+1.27),(X(2.5),o+1.27))
 path(ch+'o',(X(13),10.555),(X(17),10.555))
 via('G',X(9),20.9);path('G',(X(9),20),(X(9),20.9))
 for a,h in [('O',10.55),('G',13.095),('IN',15.635)]:label(a,X(14.25),h)
 label(ch, X(17),7);label('R'+str(i),X(11.5),8.6);label('C'+str(i),X(11),13.8);label('R'+str(i+2),X(11.6),19)
part('J3','POWER',17.46,26,'V- G V+',90)
for i,s,n,y in [(3,1,'V+',10),(4,-1,'V-',20)]:
 x=20+s*2.54
 part('C'+str(i),'100n',x,y,n+' G',-90 if s<0 else 90)
 a=y+s;b1=y-s
 path(n,(x,a),(x,15-s*1.905))
 via('G',x,b1-s);path('G',(x,b1),(x,b1-s))
 if s>0:
  via(n,24,11);path(n,(x,11),(24,11));path(n,(24,11),(24,23),(x,26),layer=p.B_Cu)
 else:path(n,(x,19),(x+2,19),(x+2,23),(x,26))
 label('C'+str(i),x-2.3,y)
label('V-   G   V+',20,28.65);label('IEM   /   A1',20,4);label('U1',20,18.6)
z=p.ZONE(b);z.SetLayer(p.B_Cu);z.SetNet(ns['G']);z.SetLocalClearance(mm(.3));z.SetPadConnection(p.ZONE_CONNECTION_FULL)
z.Outline().NewOutline()
for a,c in [(0,0),(40,0),(40,30),(0,30)]:z.Outline().Append(v(a,c))
b.Add(z);p.ZONE_FILLER(b).Fill(b.Zones());p.SaveBoard('kit/Buffer.kicad_pcb',b)

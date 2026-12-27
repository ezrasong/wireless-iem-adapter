"""Dimensional substitutes where KiCad lacks a solid. Local +Y toward top of footprint."""
import FreeCAD as F, Part
from pathlib import Path
V=F.Vector
root=Path('hardware/libraries')
def save(n,s):s.exportStep(str(root/(n+'.step')))
def box(w,d,h):return Part.makeBox(w,d,h,V(-w/2,-d/2,0))
save('ME54BS01_DRAFT',box(17.4,23.2,.8).fuse(Part.makeBox(15.5,16,1.35,V(-7.75,-11.3,.8))))
for name in ['DRC0010J','RGT0016B']:save(name,box(3,3,1))
for name,w,d,h in [('DYY0014A',3.26,4.2,1.1),('DCU0008A',3.95,2.1,.9),('TSON4',1.95,1.8,.8)]:save(name,box(w,d,h))
def bore(r):return Part.makeCylinder(r,16,V(-9,0,2.5),V(1,0,0))
jack=Part.makeBox(12.1,6.1,5,V(-6.35,-3.05,0)).fuse(Part.makeCylinder(2.5,2,V(-8.35,0,2.5),V(1,0,0))).cut(bore(1.8))
save('PJ320D_trim',jack)
save('ASE3225',box(3.2,2.5,1.2))

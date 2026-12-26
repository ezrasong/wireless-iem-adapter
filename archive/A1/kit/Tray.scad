// Open bench tray. Dimensions in mm. Wires exit via open top.
// Pockets measured from inside faces. Keep antenna away from metal.
buffer=[40,30]; rx=[38,18]; gap=0.6; wall=1.8; h=7;
module pocket(x,y,sz) {
 translate([x,y,1.5])cube([sz.x+2*gap,sz.y+2*gap,h+2]);
}
w=max(buffer.x,rx.x)+2*gap+2*wall;
d=buffer.y+rx.y+4*gap+3*wall;
difference(){
 cube([w,d,h]);
 pocket(wall,wall,buffer);
 pocket(wall,2*wall+buffer.y+2*gap,rx);
 translate([w/2-5,-1,3])cube([10,d+2,10]);
}

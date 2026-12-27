// Outer signals, dedicated ground, 3V3 pour with secondary routing. 50 um lattice.
// Conservative clearance stamps. Route nearest pin pairs before longer runs.
#include <algorithm>
#include <sstream>
#include <random>
#include <cmath>
#include <iostream>
#include <fstream>
#include <map>
#include <queue>
#include <vector>
#include <string>
using namespace std;
constexpr int W=841,H=1001,A=W*H,N=3*A;
int through[A]; int blocked[N],via[A],prevnode[N],cost[N],direction[N],seen[N],pass;
int dx(int p){return p%W;} int dy(int p){return p%A/W;}
int pt(double x,double y){return (int)round(x*20)+W*(int)round(y*20);}
int metric(int a,int b){
 int x=abs(dx(a)-dx(b)),y=abs(dy(a)-dy(b));return 10*max(x,y)+4*min(x,y);
}
void mark(int &a,int net){a=(!a||a==net)?net:-1;}
void stamp(double x,double y,double w,double h,int side,int net,bool pad=false,bool hole=false){
 int r=int(20*(w/2+.8)),s=int(20*(h/2+.8));
 for(int i=max(0,int(x*20)-r);i<=min(W-1,int(x*20)+r);i++)
 for(int j=max(0,int(y*20)-s);j<=min(H-1,int(y*20)+s);j++){
  double a=max(0.,abs(i*.05-x)-w*.5),b=max(0.,abs(j*.05-y)-h*.5);
  double dist=sqrt(a*a+b*b),rad=pad?0:hole?.225:.065;
  int t=i+j*W;
  if(dist<rad+.204){
   for(int k=0;k<3;k++)if(side==3||side==k)mark(blocked[t+A*k],net);
  }
  if(dist<rad+.366)mark(via[t],pad||hole?-1:net);
 }
}
struct Pad{int loc,id;string ref,no,name;double x,y,w,h;int hole;};
struct Job{int a,b,priority;};
vector<Pad> pads;
ostringstream out;
int dirs[]={1,-1,W,-W,W+1,W-1,-W+1,-W-1};
bool dir_forbid(const string& n){
 return n=="V33"||n=="GND"||n=="SD"||n=="BCLK"||n=="MCLK"||n=="LRCLK"||n=="BL"||n=="BR"||n=="LEFT"||n=="RIGHT"||n=="PRELEFT"||n=="PRERIGHT";
}
bool route(Job j){
 auto a=pads[j.a];int start=a.loc,goal=pads[j.b].loc,id=a.id;
 bool plane=j.a==j.b;
 priority_queue<pair<int,int>> q;pass++;
 auto offer=[&](int pos,int parent,int g,int dir){
   if(seen[pos]==pass&&cost[pos]<=g)return;
   seen[pos]=pass;cost[pos]=g;prevnode[pos]=parent;direction[pos]=dir;
   q.emplace(-g-(plane?0:metric(pos,goal)*14/10),pos);
 };
 offer(start,-1,0,0);int end=-1;
 while(!q.empty()){
  int p=q.top().second;q.pop();
  if(seen[p]==-pass)continue;
  seen[p]=-pass;
  if((!plane&&p==goal)||(plane&&(via[p%A]==0||through[p%A]==id))){end=p;break;}
  for(int i=0;i<8;i++){
   int t=p+dirs[i];
   if(seen[t]==-pass||(blocked[t]&&blocked[t]!=id))continue;
   offer(t,p,cost[p]+(p>=2*A?6:0)+(i<4?10:14)+((direction[p]&&direction[p]!=dirs[i])?38:0),dirs[i]);
  }
  if(!plane&&!via[p%A]){
   for(int k=0;k<3;k++){
     if(k==2 && (dir_forbid(a.name)))continue;
     int t=p%A+k*A;
     if(t!=p&&seen[t]!=-pass)offer(t,p,cost[p]+(k==2?880:425),0);
   }
  }
 }
 if(end<0)return false;
 auto emitvia=[&](int p){
   out<<a.name<<" 2 "<<dx(p)*.05<<" "<<dy(p)*.05<<" 0 0 0\n";
   stamp(dx(p)*.05,dy(p)*.05,0,0,3,id,false,true);
 };
 if(plane&&!through[end%A]){emitvia(end);through[end%A]=id;}
 for(int p=end;p!=start;){
  int t=prevnode[p],d=t-p;
  if(abs(d)>=A){emitvia(p);p=t;continue;}
  while(t!=start&&prevnode[t]-t==d)t+=d;
  out<<a.name<<" "<<(p/A==2?3:p/A)<<" "<<dx(p)*.05<<" "<<dy(p)*.05<<" "<<dx(t)*.05<<" "<<dy(t)*.05<<" 0.13\n";
  for(int m=p;;m+=d){
   stamp(dx(m)*.05,dy(m)*.05,0,0,m/A,id);
   if(m==t)break;
  }
  p=t;
 }
 return true;
}
int main(int argc,char**argv){
 string dir=argv[1];ifstream db(dir+"/pads.txt");ofstream write_to(dir+"/routes.txt");
 map<string,int> ids; map<int,vector<int>> groups;
 for(int p=0;p<A;p++){
  int x=dx(p),y=dy(p);
  if(x<9||y<10||x>831||y>991)blocked[p]=blocked[p+A]=blocked[p+2*A]=-1;
  if(x<13||y<16||x>827||y>987)via[p]=-1;
  // Reserve antenna edge and disallow traces through module on front.
  if(x>269&&x<571&&y<347)blocked[p]=-1;
  if(x>269&&x<571&&y<347)via[p]=-1;
 }
 Pad p;
 while(db>>p.ref>>p.no>>p.name>>p.x>>p.y>>p.w>>p.h>>p.hole){
   if(!ids.count(p.name))ids[p.name]=int(ids.size())+1;
   p.id=p.name=="-"?-1:ids[p.name];p.loc=pt(p.x,p.y);
   stamp(p.x,p.y,p.w,p.h,p.hole?3:0,p.id,true);
   if(p.id>0)groups[p.id].push_back((int)pads.size());
   pads.push_back(p);
 }
 for(auto &p:pads)if(p.ref=="U1"&&(p.name=="SENSE"||p.name=="AMP_EN"||p.name=="AUDIO_EN"||p.name=="XSMT"||p.name=="ARM"||p.name=="LINK")){
   double y=dy(p.loc)*.05;
   out<<p.name<<" 0 12.3 "<<y<<" 10.65 "<<y<<" 0.13\n"<<p.name<<" 2 10.65 "<<y<<" 0 0 0\n";
   stamp(10.65,y,0,0,3,p.id,false,true);
   for(int i=214;i<=246;i++)stamp(i*.05,y,0,0,0,p.id);
   p.loc=pt(10.65,y)+A;
 }
 out<<"V33 0 10.3 15.9 12.3 15.9 0.3\n";
 for(int i=206;i<=246;i++)stamp(i*.05,15.9,.17,.17,0,ids["V33"]);
 // Short wide returns independent of the signal router. Reserve drill and trace clearance.
 auto ground_return=[&](double x,double y,double xx,double yy,double width){
   out<<"GND 2 "<<x<<" "<<y<<" 0 0 0\nGND 0 "<<x<<" "<<y<<" "<<xx<<" "<<yy<<" "<<width<<"\n";
   stamp(x,y,0,0,3,ids["GND"],false,true);
   stamp((x+xx)/2,(y+yy)/2,abs(x-xx)+width-.13,abs(y-yy)+width-.13,0,ids["GND"]);
 };
 ground_return(34.65,39.5,34.65,38.35,.6);
 ground_return(35.85,39.5,35.85,38.35,.6);
 ground_return(9.45,14.65,10.3,14.65,.25);
 vector<Job> jobs;
 for(auto &[net,group]:groups){
  auto n=pads[group.front()].name;
  if(n=="GND"||n=="V33"){
   for(int a:group)if(!pads[a].hole){
    if(pads[a].ref=="J2"&&pads[a].no=="S")continue;
    // Ground epad uses filled capped via. Tie nearby pins to epad where possible.
    if(pads[a].ref=="U7"&&pads[a].no=="17"){
     via[pads[a].loc]=0;
     route({a,a,0});continue;
    }
    jobs.push_back({a,a,(pads[a].ref[0]=='U'||pads[a].ref=="J1")?-650:850});
   }
   continue;
  }
  vector<int> done{group.back()};group.pop_back();
  while(!group.empty()){
   int best=9999999,u=0,v=0;
   for(int a:done)for(int b:group){
    int d=metric(pads[a].loc,pads[b].loc);
    if(d<best){best=d;u=a;v=b;}
   }
   done.push_back(v);group.erase(find(group.begin(),group.end(),v));
   int priority=best;
   if(n=="BL"||n=="BR"||n=="PRELEFT"||n=="PRERIGHT")priority-=850;
   if(n=="PHI"||n=="PLO"||n=="PL"||n=="PR")priority-=1250;
   if(n=="ARM"||n=="LINK")priority-=6500;
   if(n=="DR"||n=="DL"||n=="LED")priority-=3000;
   if(n=="AMP_EN")priority-=3200;
   if(n=="CLEAR")priority-=1450;
   if(n=="DLO"||n=="DHI"||n=="DSL"||n=="DSR")priority-=1050;
   if(n=="SENSE")priority-=3900;
   if(n=="SD"||n=="BCLK"||n=="LRCLK")priority-=2100;
   if(pads[u].ref[0]=='U'||pads[v].ref[0]=='U')priority-=350;
   if(n=="VBUS"||n=="VA"||n=="SYS"||n=="NEG")priority-=300;
   jobs.push_back({u,v,priority});
  }
 }
 vector<int> blocked0(blocked,blocked+N), via0(via,via+A), through0(through,through+A);
 string prefix=out.str(),best_result,report;
 int best=999;
 mt19937 rng(312);
 for(int rep=0;rep<45&&best;rep++){
   copy(blocked0.begin(),blocked0.end(),blocked);copy(via0.begin(),via0.end(),via);
   copy(through0.begin(),through0.end(),through);out.str("");out.clear();out<<prefix;
   stable_sort(jobs.begin(),jobs.end(),[](auto a,auto b){return a.priority<b.priority;});
   ostringstream errors;int opens=0;
   for(auto &j:jobs){
    if(!route(j)){
     auto a=pads[j.a],b=pads[j.b];errors<<"OPEN "<<a.name<<" "<<a.ref<<"."<<a.no<<" "<<b.ref<<"."<<b.no<<"\\n";
     opens++;j.priority-=650+(rng()%600);
    }else if(rep>1) j.priority+=int(rng()%221)-70;
   }
   if(opens<best){best=opens;best_result=out.str();report=errors.str();cerr<<"Pass "<<rep<<" open "<<opens<<endl;}
 }
 write_to<<best_result;cerr<<report;return best?1:0;
}

// One net through finished copper: A* on a grid over NL layers. After ECP5-white-rabbit tools/onenet/maze.cpp. Binary-free text protocol on stdin.
#include <cstdio>
#include <vector>
#include <queue>
#include <cmath>
#include <algorithm>
#include <string>
#include <iostream>
using namespace std;
static double X0,Y0,G; static int NX,NY,L;
static inline int id(int l,int x,int y){return (l*NY+y)*NX+x;}
static double seg(double px,double py,double ax,double ay,double bx,double by){
  double dx=bx-ax,dy=by-ay,q=dx*dx+dy*dy,t=q?max(0.,min(1.,((px-ax)*dx+(py-ay)*dy)/q)):0; return hypot(px-ax-t*dx,py-ay-t*dy);}
static double poly(double px,double py,const vector<double>&v){
  bool in=false; double d=1e9; int n=v.size()/2;
  for(int i=0,j=n-1;i<n;j=i++){double xi=v[2*i],yi=v[2*i+1],xj=v[2*j],yj=v[2*j+1];
    if((yi>py)!=(yj>py)&&px<(xj-xi)*(py-yi)/(yj-yi)+xi)in=!in; d=min(d,seg(px,py,xi,yi,xj,yj));}
  return in?0:d;}
int main(){
  ios::sync_with_stdio(false);
  double viacost,bend; int plane; cin>>X0>>Y0>>G>>NX>>NY>>L>>viacost>>bend>>plane;   // plane: a legal via anywhere is the goal (a ground pad)
  vector<double> lc(L); for(auto&q:lc)cin>>q;                                         // cost per mm on each layer
  size_t C=size_t(L)*NX*NY; vector<unsigned char> no(C,0),novia(size_t(NX)*NY,0); vector<float> dear(C,0),dv(size_t(NX)*NY,0);
  string k; vector<int> from; vector<char> goal(C,0); long goals=0; double gx0=1e9,gx1=-1e9,gy0=1e9,gy1=-1e9;
  while(cin>>k){
    int m,n; double a,b,soft; cin>>m>>a>>b>>soft>>n; vector<double> v(n); for(auto&q:v)cin>>q;
    if(k=="from"||k=="to"){
      for(int l=0;l<L;l++)if(m>>l&1)for(size_t i=0;i+1<v.size();i+=2){int x=lround((v[i]-X0)/G),y=lround((v[i+1]-Y0)/G); if(x<0||y<0||x>=NX||y>=NY)continue;
        if(k=="from")from.push_back(id(l,x,y)); else if(!goal[id(l,x,y)]){goal[id(l,x,y)]=1;goals++;gx0=min(gx0,double(x));gx1=max(gx1,double(x));gy0=min(gy0,double(y));gy1=max(gy1,double(y));}}
      continue;}
    if(k!="line"){                                              // an area: its inside row by row, then a band along each edge
      int nv=v.size()/2; auto mark=[&](int x,int y,double d){int i=y*NX+x;
        if(k=="dear"||soft>0)return; if(d<a-1e-6)for(int l=0;l<L;l++)if(m>>l&1)no[size_t(l)*NX*NY+i]=1; if(d<b-1e-6)novia[i]=1;};
      double lo=1e9,hi=-1e9; for(int i=0;i<nv;i++){lo=min(lo,v[2*i+1]);hi=max(hi,v[2*i+1]);}
      vector<vector<double>> row(NY); 
      for(int i=0,j=nv-1;i<nv;j=i++){double xi=v[2*i],yi=v[2*i+1],xj=v[2*j],yj=v[2*j+1]; if(yi==yj)continue; double p=min(yi,yj),q=max(yi,yj);
        for(int y=max(0.,floor((p-Y0)/G)-1);y<=min(NY-1.,ceil((q-Y0)/G)+1);y++){double py=Y0+y*G; if((yi>py)!=(yj>py))row[y].push_back((xj-xi)*(py-yi)/(yj-yi)+xi);}}
      for(int y=0;y<NY;y++){auto&r=row[y]; sort(r.begin(),r.end()); for(size_t i=0;i+1<r.size();i+=2)for(int x=max(0.,floor((r[i]-X0)/G)+1);x<=min(NX-1.,ceil((r[i+1]-X0)/G)-1);x++){
        if(k=="dear"||soft>0){for(int l=0;l<L;l++)if(m>>l&1)dear[id(l,x,y)]+=soft;} else mark(x,y,0);}}
      if(k!="dear"&&!(soft>0)&&max(a,b)>0){double R=max(a,b); for(int i=0,j=nv-1;i<nv;j=i++){double xi=v[2*i],yi=v[2*i+1],xj=v[2*j],yj=v[2*j+1];
        for(int y=max(0.,ceil((min(yi,yj)-R-Y0)/G));y<=min(NY-1.,floor((max(yi,yj)+R-Y0)/G));y++)for(int x=max(0.,ceil((min(xi,xj)-R-X0)/G));x<=min(NX-1.,floor((max(xi,xj)+R-X0)/G));x++)mark(x,y,seg(X0+x*G,Y0+y*G,xi,yi,xj,yj));}}
      continue;}
    double x0=1e9,x1=-1e9,y0=1e9,y1=-1e9,R=max(a,b); for(size_t i=0;i+1<v.size();i+=2){x0=min(x0,v[i]);x1=max(x1,v[i]);y0=min(y0,v[i+1]);y1=max(y1,v[i+1]);}
    int ya=max(0.,ceil((y0-R-Y0)/G)),yb=min(NY-1.,floor((y1+R-Y0)/G)),xa=max(0.,ceil((x0-R-X0)/G)),xb=min(NX-1.,floor((x1+R-X0)/G));
    for(int y=ya;y<=yb;y++)for(int x=xa;x<=xb;x++){
      double px=X0+x*G,py=Y0+y*G,d=k=="line"?seg(px,py,v[0],v[1],v[2],v[3]):poly(px,py,v);
      if(k=="dear"){if(d<=0)for(int l=0;l<L;l++)if(m>>l&1)dear[id(l,x,y)]+=soft; continue;}
      if(soft>0){if(d<a-1e-6)for(int l=0;l<L;l++)if(m>>l&1)dear[id(l,x,y)]+=soft; if(d<b-1e-6)dv[y*NX+x]+=soft; continue;}
      if(d<a-1e-6)for(int l=0;l<L;l++)if(m>>l&1)no[id(l,x,y)]=1;
      if(d<b-1e-6)novia[y*NX+x]=1;}
  }
  if(from.empty()||(!goals&&!plane)){puts("none empty");return 1;}
  if(!plane){                                                  // both sides flooded in step: a side that is boxed in ends the search at once
    vector<char> who(C,0); vector<int> q[2]; size_t at[2]={0,0}; bool met=false;
    for(int f:from)if(!no[f]&&!who[f]){who[f]=1;q[0].push_back(f);if(goal[f])met=true;}
    for(size_t i=0;i<C;i++)if(goal[i]&&!no[i]&&!who[i]){who[i]=2;q[1].push_back(i);}
    while(!met){for(int w=0;w<2&&!met;w++){ if(at[w]>=q[w].size()){printf("none %s closed in after %zu cells\n",w?"goal":"start",q[w].size());return 1;}
      for(int r=0;r<64&&at[w]<q[w].size()&&!met;r++){int c=q[w][at[w]++],l=c/(NX*NY),y=c/NX%NY,x=c%NX;
        auto go=[&](int n){if(no[n])return; if(!who[n]){who[n]=w+1;q[w].push_back(n);}else if(who[n]!=w+1)met=true;};
        if(x)go(c-1); if(x<NX-1)go(c+1); if(y)go(c-NX); if(y<NY-1)go(c+NX);
        if(!novia[y*NX+x])for(int m=0;m<L;m++)if(m!=l)go(id(m,x,y));}}}
  }
  double lmin=*min_element(lc.begin(),lc.end());
  auto h=[&](int s){if(plane)return 0.f; int c=s/8%(NX*NY),x=c%NX,y=c/NX; double dx=max({gx0-x,x-gx1,0.}),dy=max({gy0-y,y-gy1,0.}); return float(1.3*lmin*G*(max(dx,dy)+.4142*min(dx,dy)));};
  // one state a cell with the direction it was entered in (turns of 90 degrees at most): eight states a cell took a minute on long nets
  vector<float> best(C,1e9f); vector<int> back(C,-1); vector<signed char> dir(C,-1); vector<char> done(C,0);
  typedef pair<float,int> P; priority_queue<P,vector<P>,greater<P>> Q; int free0=0;
  auto hc=[&](int c){return h(c*8);};
  for(int f:from){if(no[f])continue; free0++; best[f]=0;Q.push({hc(f),f});}
  if(!free0){puts("none start");return 1;}
  static const int DX[]={1,1,0,-1,-1,-1,0,1},DY[]={0,1,1,1,0,-1,-1,-1}; int end=-1; long seen=0;
  while(!Q.empty()){
    auto [f,c]=Q.top();Q.pop(); if(done[c])continue; done[c]=1; seen++;
    if(plane==2){end=c;break;} if(goal[c]){end=c;break;}
    int l=c/(NX*NY),y=c/NX%NY,x=c%NX,d=dir[c];
    if(plane&&!novia[y*NX+x]){end=c;break;}
    for(int e=0;e<8;e++){int t=d<0?0:min((e-d)&7,(d-e)&7); if(t>2)continue; int nx=x+DX[e],ny=y+DY[e]; if(nx<0||ny<0||nx>=NX||ny>=NY)continue;
      int n=id(l,nx,ny); if(no[n]||done[n])continue; float g=best[c]+G*(e&1?1.41421f:1.f)*(lc[l]+dear[n])+bend*t;
      if(g<best[n]-1e-5){best[n]=g;back[n]=c;dir[n]=e;Q.push({g+hc(n),n});}}
    if(!novia[y*NX+x])for(int m=0;m<L;m++)if(m!=l){int n=id(m,x,y); if(no[n]||done[n])continue; float g=best[c]+viacost+.4f*dv[y*NX+x]; if(g<best[n]-1e-5){best[n]=g;back[n]=c;dir[n]=-1;Q.push({g+hc(n),n});}}
  }
  if(end<0){printf("none %ld %d\n",seen,free0);return 1;}
  vector<int> p; for(int c=end;c>=0;c=back[c])p.push_back(c); reverse(p.begin(),p.end());
  printf("cost %.3f\n",best[end]);
  for(int c:p){printf("%d %.4f %.4f\n",c/(NX*NY),X0+G*(c%NX),Y0+G*(c/NX%NY));}
}

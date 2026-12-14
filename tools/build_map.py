"""Builds the Manhattan map data embedded in index.html (the `const MANHATTAN=...;` line).

Setup, run once from the repo root:
  git clone --depth 1 https://github.com/rudazhang/osm-data tools/osm-data
  curl -L -o tools/manhattan_hoods.geojson https://raw.githubusercontent.com/codeforamerica/click_that_hood/master/public/data/manhattan.geojson

Run:
  python3 tools/build_map.py index.html          # writes tools/manhattan_data.js
  python3 tools/build_map.py index.html --inject # also replaces the MANHATTAN line inside index.html

What it does:
  1. Reads OpenStreetMap drivable streets for Manhattan (Battery to ~116th St), with names and one-way tags.
  2. Builds a directed street graph and precomputes a real driving route from every listing's
     lat/lng in index.html to the fixed drop-off (W 26th St between 6th and 7th Avenues).
  3. Simplifies and delta-encodes the street lines, makes rotated street-name label anchors,
     and simplifies the Code for America neighborhood polygons.
Re-run it whenever a listing's coordinates change, or new listings get a route-less straight line.
"""
import xml.etree.ElementTree as ET, json, math, re, heapq, collections, sys, os
HERE=os.path.dirname(os.path.abspath(__file__))
HTML=sys.argv[1] if len(sys.argv)>1 else 'index.html'
OSM=os.path.join(HERE,'osm-data/osrm/ExtendedCoreManhattan_ways.osm')
r=ET.parse(OSM).getroot()
N={n.get('id'):(float(n.get('lat')),float(n.get('lon'))) for n in r.iter('node')}
CLS={'trunk':0,'trunk_link':0,'primary':0,'primary_link':0,'secondary':1,'secondary_link':1,'tertiary':1,'residential':2,'unclassified':2}
ways=[]
for w in r.iter('way'):
    t={x.get('k'):x.get('v') for x in w.iter('tag')}
    if t.get('highway') not in CLS: continue
    nd=[x.get('ref') for x in w.iter('nd') if x.get('ref') in N]
    if len(nd)>=2: ways.append((CLS[t['highway']],t.get('name',''),nd,t.get('oneway','no')))
def hav(a,b):
    la1,lo1,la2,lo2=map(math.radians,(a[0],a[1],b[0],b[1]))
    return 6371000*2*math.asin(math.sqrt(math.sin((la2-la1)/2)**2+math.cos(la1)*math.cos(la2)*math.sin((lo2-lo1)/2)**2))
# directed street graph (one-way rules respected)
G=collections.defaultdict(list)
for c,name,nd,ow in ways:
    for a,b in zip(nd,nd[1:]):
        d=hav(N[a],N[b])
        if ow in ('yes','true','1'): G[a].append((b,d))
        elif ow=='-1': G[b].append((a,d))
        else: G[a].append((b,d)); G[b].append((a,d))
gnodes=list(G.keys()|{v for l in G.values() for v,_ in l})
def nearest(p,among=None):
    return min(among or gnodes,key=lambda n:(N[n][0]-p[0])**2+((N[n][1]-p[1])*0.76)**2)
def dijkstra(s,t):
    dist={s:0};prev={};h=[(0,s)]
    while h:
        d,u=heapq.heappop(h)
        if u==t: break
        if d>dist[u]: continue
        for v,w in G[u]:
            nd_=d+w
            if nd_<dist.get(v,1e18): dist[v]=nd_;prev[v]=u;heapq.heappush(h,(nd_,v))
    if t not in dist: return None
    path=[t]
    while path[-1]!=s: path.append(prev[path[-1]])
    return path[::-1],dist[t]
# drop-off: West 26th Street between 6th and 7th Avenues
w26=[n for c,name,nd,ow in ways if name=='West 26th Street' for n in nd]
drop_node=min(w26,key=lambda n:abs(N[n][1]-(-73.9919)))
DROP=N[drop_node]
html=open(HTML,encoding='utf-8').read()
pts=set((float(a),float(b)) for a,b in re.findall(r'lat:(40\.\d+),lng:(-73\.\d+)',html))
routes={}
for p in sorted(pts):
    s=nearest(p);res=dijkstra(s,drop_node)
    if not res: print('no route',p);continue
    path,dist=res
    coords=[list(p)]+[[round(N[n][0],5),round(N[n][1],5)] for n in path]
    routes[f'{p[0]},{p[1]}']=coords
    print(p,'->',len(path),'nodes',round(dist),'m')
# simplify and delta-encode streets
def rdp(pts,eps):
    if len(pts)<3: return pts
    a,b=pts[0],pts[-1];dmax,idx=0,0
    for i in range(1,len(pts)-1):
        p=pts[i];dx,dy=b[0]-a[0],b[1]-a[1]
        num=abs(dy*(p[0]-a[0])-dx*(p[1]-a[1]));den=math.hypot(dx,dy) or 1e-12
        d=num/den
        if d>dmax:dmax,idx=d,i
    if dmax>eps: return rdp(pts[:idx+1],eps)[:-1]+rdp(pts[idx:],eps)
    return [a,b]
names=sorted({w[1] for w in ways});NI={n:i for i,n in enumerate(names)}
enc=[]
for c,name,nd,ow in ways:
    pts=rdp([N[n] for n in nd],0.00001)
    q=[(round(la*1e5),round(lo*1e5)) for la,lo in pts]
    row=[c,NI[name],q[0][0],q[0][1]]
    for (a,b),(c2,d2) in zip(q,q[1:]): row+=[c2-a,d2-b]
    enc.append(row)
# label anchors along named streets (angle in Mercator screen space, kept upright)
def merc(p): return (math.radians(p[1]),-math.log(math.tan(math.pi/4+math.radians(p[0])/2)))
def short(n):
    for a,b in [('West ','W '),('East ','E '),('Street','St'),('Avenue','Ave'),('Boulevard','Blvd'),('Place','Pl'),('Drive','Dr'),('South','S')]: n=n.replace(a,b)
    return n
labels=[]
byname=collections.defaultdict(list)
for c,name,nd,ow in ways:
    if name: byname[(name,c)].append(nd)
for (name,c),lst in byname.items():
    spacing={0:650,1:650,2:400}[c]
    acc=spacing*0.5
    for nd in lst:
        for a,b in zip(nd,nd[1:]):
            d=hav(N[a],N[b]);acc+=d
            if acc>=spacing and d>60:
                acc=0;mid=((N[a][0]+N[b][0])/2,(N[a][1]+N[b][1])/2)
                (x1,y1),(x2,y2)=merc(N[a]),merc(N[b])
                ang=math.degrees(math.atan2(y2-y1,x2-x1))
                if ang>90: ang-=180
                if ang<-90: ang+=180
                labels.append([round(mid[0],5),round(mid[1],5),round(ang),short(name),c])
# neighborhoods
hoods=json.load(open(os.path.join(HERE,'manhattan_hoods.geojson')))
H=[]
for f in hoods['features']:
    g=f['geometry'];polys=g['coordinates'] if g['type']=='MultiPolygon' else [g['coordinates']]
    rings=[]
    for poly in polys:
        for ring in poly:
            pts=rdp([(y,x) for x,y in ring],0.00004)
            if len(pts)<4: pts=[(y,x) for x,y in ring]
            if len(pts)>=3: rings.append([[round(a,5),round(b,5)] for a,b in pts])
    # label point: centroid of the largest ring
    if not rings: continue
    big=max(rings,key=len);la=sum(p[0] for p in big)/len(big);lo=sum(p[1] for p in big)/len(big)
    H.append({'n':f['properties']['name'],'r':rings,'l':[round(la,5),round(lo,5)]})
data={'names':names,'ways':enc,'labels':labels,'hoods':H,'routes':routes,'drop':[round(DROP[0],5),round(DROP[1],5)]}
s='const MANHATTAN='+json.dumps(data,separators=(',',':'))+';'
open(os.path.join(HERE,'manhattan_data.js'),'w').write(s)
if '--inject' in sys.argv:
    page=open(HTML,encoding='utf-8').read();a=page.index('const MANHATTAN=');b=page.index('};',a)+2
    open(HTML,'w',encoding='utf-8').write(page[:a]+s+page[b:]);print('injected into',HTML)
print('ways',len(enc),'labels',len(labels),'by class',collections.Counter(l[4] for l in labels),'hoods',len(H),'size KB',len(s)//1024)

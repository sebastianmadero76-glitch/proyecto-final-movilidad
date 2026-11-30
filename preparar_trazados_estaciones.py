"""Tramos de referencia sobre cartografía oficial, nunca rutas observadas GPS.
Requiere networkx, shapely y pyproj. Entradas de Atlas SGIRPC y pares EOD2017.
"""
from pathlib import Path
import gzip,json,math,re,unicodedata,hashlib,heapq,itertools,argparse
from collections import defaultdict,Counter
from datetime import datetime,timezone
import networkx as nx
from shapely.geometry import Point,LineString,MultiLineString,shape
from shapely.ops import transform,substring
from pyproj import Transformer
ROOT=Path(__file__).resolve().parent
BASE='https://serviciosatlas.sgirpc.cdmx.gob.mx/arcgis/rest/services/AtlasCapasPublicas/Movilidad_Integrada_CDMX/MapServer'
FWD=Transformer.from_crs(4326,32614,always_xy=True).transform
BACK=Transformer.from_crs(32614,4326,always_xy=True).transform

def norm(x):return re.sub('[^a-z0-9]','',unicodedata.normalize('NFKD',str(x)).encode('ascii','ignore').decode().lower())
def lid(x):return str(x).lstrip('0') or '0'
def parts(f):
 g=f['geometry'];coords=g['coordinates']
 if g['type']=='LineString':coords=[coords]
 for c in coords:
  if len(c)>1:yield transform(FWD,LineString([p[:2] for p in c]))
def ll(p):
 x,y=BACK(*p);return [round(y,7),round(x,7)]
def coords(line):return [ll(p) for p in line.simplify(3,preserve_topology=False).coords]

class Network:
 def __init__(self,mode,station_fc,line_fc):
  self.mode=mode;self.G=nx.Graph();self.stations={};self.codes=defaultdict(list);self.audit=Counter()
  self.partlist=[]
  for f in line_fc['features']:
   line=f['properties']['linea']
   for l in parts(f):
    for name in str(line).split(' y '):self.partlist.append((lid(name),l))
  # Keep station-level EOD2017 crosswalk only; newer stations have no EOD17 key.
  for i,f in enumerate(station_fc['features']):
   p=f['properties'];code=str(p.get('cve_eod17','')).strip()
   if not re.fullmatch(mode+r'\d{3}',code):continue
   key='s'+str(i);point=transform(FWD,Point(f['geometry']['coordinates'][:2]))
   station={'code':code,'name':p['nombre'],'line':lid(p['linea']),'pt':point,'lat':f['geometry']['coordinates'][1],'lon':f['geometry']['coordinates'][0]}
   self.stations[key]=station;self.codes[code].append(key);self.G.add_node(key)
  self.grid=defaultdict(list);self.node_counter=0
  if mode=='05':self.build_metro()
  else:self.build_brt()
  # Interchange edges are topology only. Never draw made-up station corridors.
  skeys=list(self.stations)
  for i,a in enumerate(skeys):
   pa=self.stations[a]
   for b in skeys[i+1:]:
    pb=self.stations[b]
    if pa['line']==pb['line']:continue
    if norm(pa['name'])==norm(pb['name']) and pa['pt'].distance(pb['pt'])<600:
     self.G.add_edge(a,b,weight=1800,geom=None,line=None,kind='transfer')
  self.audit['stations']=len(self.stations);self.audit['codes']=len(self.codes)
  self.audit['nodes']=len(self.G);self.audit['edges']=self.G.number_of_edges()
  self.audit['components']=nx.number_connected_components(self.G)
 def build_metro(self):
  for line,l in self.partlist:
   stops=[]
   for k,s in self.stations.items():
    if s['line']!=line:continue
    if s['pt'].distance(l)>700:raise RuntimeError('Metro station off line '+s['name'])
    stops.append((l.project(s['pt']),k))
   stops.sort()
   for (a,ka),(b,kb) in zip(stops,stops[1:]):
    geom=substring(l,a,b)
    if geom.geom_type=='LineString' and geom.length>0:self.G.add_edge(ka,kb,weight=geom.length,geom=geom,line=line,from_key=ka,kind='rail')
 def node(self,line,point):
  x,y=point;gx,gy=int(x//4),int(y//4)
  for dx in (-1,0,1):
   for dy in (-1,0,1):
    for key,px,py in self.grid[(line,gx+dx,gy+dy)]:
     if math.hypot(x-px,y-py)<4:return key
  key='v'+str(self.node_counter);self.node_counter+=1;self.grid[(line,gx,gy)].append((key,x,y));self.G.add_node(key);return key
 def build_brt(self):
  # Split official pieces at known stops. Nearby opposite-direction variants
  # may share a station node; this is a reference network, not scheduled service.
  for line,l in self.partlist:
   stops=[]
   for k,s in self.stations.items():
    if s['line']==line and s['pt'].distance(l)<=180:
     stops.append((l.project(s['pt']),k))
   marks=[(0,None),(l.length,None)]+stops
   marks.sort(key=lambda x:x[0]);nodes=[]
   for pos,station in marks:
    p=l.interpolate(pos);key=self.node(line,(p.x,p.y));nodes.append((pos,key))
    if station:self.G.add_edge(key,station,weight=max(1,p.distance(self.stations[station]['pt'])),geom=None,line=None,kind='access')
   for (a,ka),(b,kb) in zip(nodes,nodes[1:]):
    if ka==kb or b-a<.01:continue
    geom=substring(l,a,b)
    if geom.geom_type=='LineString':
     prev=self.G.get_edge_data(ka,kb)
     if not prev or prev['weight']>geom.length:self.G.add_edge(ka,kb,weight=geom.length,geom=geom,line=line,from_key=ka,kind='brt')
 def route(self,from_code,to_code):
  if from_code==to_code:return None
  if from_code not in self.codes or to_code not in self.codes:return None
  best=None
  for a,b in itertools.product(self.codes[from_code],self.codes[to_code]):
   try:
    length,path=nx.single_source_dijkstra(self.G,a,b,weight='weight')
   except nx.NetworkXNoPath:continue
   if best is None or length<best[0]:best=(length,path)
  if best is None:return None
  path=best[1];segments=[];lines=[];names=[];km=0;transfers=0
  for k in path:
   if k in self.stations:
    n=self.stations[k]['name']
    if not names or names[-1]!=n:names.append(n)
  for ka,kb in zip(path,path[1:]):
   e=self.G[ka][kb];geom=e['geom']
   if e['kind']=='transfer':transfers+=1
   if geom is None:continue
   if ka!=e['from_key']:geom=LineString(list(geom.coords)[::-1])
   km+=geom.length/1000;c=coords(geom);line=('Metro L' if self.mode=='05' else 'Metrobús L')+e['line']
   if len(c)<2:continue
   if segments and segments[-1]['line']==line and segments[-1]['coords'][-1]==c[0]:segments[-1]['coords'].extend(c[1:])
   else:segments.append({'coords':c,'line':line})
   if not lines or lines[-1]!=line:lines.append(line)
  if not segments:return None
  return {'mode':self.mode,'from':from_code[2:],'to':to_code[2:],'from_name':self.stations[self.codes[from_code][0]]['name'],'to_name':self.stations[self.codes[to_code][0]]['name'],'segments':segments,'lines':lines,'stations':names,'km':round(km,3),'transfers_reference':transfers,'method':'red_publicada_entre_estaciones_reportadas','source':BASE+('/1' if self.mode=='05' else '/3'),'confidence':'estaciones reportadas; itinerario de referencia','note':'Extremos reportados en la encuesta. Camino de referencia calculado sobre trazas publicadas, sin horarios ni cierres. No identifica el itinerario exacto de la persona ni certifica la red operativa de 2017. No se dibujan accesos ni pasillos de transbordo.'}

def main():
 p=argparse.ArgumentParser();p.add_argument('--sources',type=Path,default=ROOT/'fuente/trazados');p.add_argument('--pairs',type=Path);p.add_argument('--zip',type=Path,default=ROOT/'fuente/eod_2017_csv.zip');p.add_argument('--output',type=Path,default=ROOT/'data/rutas_estaciones.json');a=p.parse_args()
 networks={}
 for mode,name in [('05','metro'),('11','metrobus')]:
  networks[mode]=Network(mode,json.loads((a.sources/(name+'_estaciones.geojson')).read_text()),json.loads((a.sources/(name+'_lineas.geojson')).read_text()))
  print(mode,networks[mode].audit,flush=True)
 stations={}
 for net in networks.values():
  for code,keys in net.codes.items():
   ss=[net.stations[k] for k in keys];s=ss[0];stations[code]={'name':s['name'],'lat':s['lat'],'lon':s['lon'],'line':s['line'],'lines':sorted(set(x['line'] for x in ss))}
 pairs=[]
 if a.pairs:
  data=json.loads(a.pairs.read_text());pairs=data if isinstance(data,list) else data.get('pairs',[])
 else:
  import csv,io,zipfile
  z=zipfile.ZipFile(a.zip)
  rr=csv.DictReader(io.TextIOWrapper(z.open('ttransporte_eod2017/conjunto_de_datos/ttransporte.csv'),encoding='utf-8-sig'))
  pairs=sorted({(r['p5_14'],r['p5_17_1c'],r['p5_17_2c']) for r in rr if r['p5_14'] in networks and r['p5_17_1c']!=r['p5_17_2c'] and r['p5_17_1c'] not in ('','999') and r['p5_17_2c'] not in ('','999')})
 routes={};missing=Counter()
 for i,pair in enumerate(pairs):
  if isinstance(pair,dict):mode,fc,tc=pair['mode'],pair['from'],pair['to']
  else:mode,fc,tc=pair
  if mode not in networks:continue
  fc=str(fc)[-3:];tc=str(tc)[-3:]
  route=networks[mode].route(mode+fc,mode+tc)
  if route:routes[mode+'|'+fc+'|'+tc]=route
  else:missing[mode]+=1
  if (i+1)%1000==0:print(i+1,len(routes),dict(missing),flush=True)
 meta={'title':'Trazados de referencia entre estaciones reportadas','generated_utc':datetime.now(timezone.utc).isoformat(),'survey_year':2017,'network_date':'Cartografía pública consultada en noviembre de 2026; vigencia histórica no certificada','source':BASE,'graphs':{k:dict(v.audit) for k,v in networks.items()},'pairs_input':len(pairs),'routes':len(routes),'missing':dict(missing),'algorithm':'Camino de menor longitud sobre trazados oficiales, penalización de 1800 m por intercambio homónimo a menos de 600 m. BRT: piezas oficiales unidas por extremos a menos de 4 m y estaciones a menos de 180 m. Geometría simplificada 3 m. Sin horarios, tráfico ni GPS.','coordinates':'lat,lon','files_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in a.sources.glob('*.geojson')}}
 a.output.write_text(json.dumps({'meta':meta,'stations':stations,'routes':routes},ensure_ascii=False,separators=(',',':')))
 a.output.with_suffix('.json.gz').write_bytes(gzip.compress(a.output.read_bytes(),mtime=0))
 print('DONE',a.output,a.output.stat().st_size,meta,flush=True)
if __name__=='__main__':main()

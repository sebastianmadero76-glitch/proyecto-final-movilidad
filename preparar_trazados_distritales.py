"""Sólo alternativas estimadas por red Metro entre estaciones cercanas a referencias distritales."""
from pathlib import Path
import json,copy,gzip,argparse
from shapely.geometry import Point
from shapely.ops import transform
from preparar_trazados_estaciones import Network,FWD,BASE
ROOT=Path(__file__).resolve().parent
parser=argparse.ArgumentParser();parser.add_argument('--sources',type=Path,default=ROOT/'fuente/trazados');parser.add_argument('--data',type=Path,default=ROOT/'data/agregados_inegi.json');parser.add_argument('--output',type=Path,default=ROOT/'data/trazados_estimados.json');args=parser.parse_args()
S=args.sources
p=json.loads(args.data.read_text())
net=Network('05',json.loads((S/'metro_estaciones.geojson').read_text()),json.loads((S/'metro_lineas.geojson').read_text()))
zones={z['id']:z for z in p['zones']};nearest={}
for code,z in zones.items():
 point=transform(FWD,Point(z['lon'],z['lat']));key=min(net.stations,key=lambda k:net.stations[k]['pt'].distance(point));station=net.stations[key]
 nearest[code]=(station,station['pt'].distance(point))
candidates=set()
for day in ('1','2'):
 for f in p['queries'][day]['05']['flows']:
  if f['n']>=5 and f['o']!=f['d']:candidates.add((f['o'],f['d']))
 for f in p['queries'][day]['todos']['flows']:
  counts=f.get('modes_counts',{})
  if f['n']>=5 and f['o']!=f['d'] and counts.get('05',0)>max(counts.get('02',0),counts.get('11',0)):candidates.add((f['o'],f['d']))
routes=[];not_near=0;same_station=0
for o,d in sorted(candidates):
 a,da=nearest[o];b,db=nearest[d]
 if max(da,db)>3000:not_near+=1;continue
 if a['code']==b['code']:same_station+=1;continue
 route=net.route(a['code'],b['code'])
 if not route:continue
 route.update({'o':o,'d':d,'mode':'05','method':'red_publicada_estaciones_cercanas_a_distritos','evidence':'district_nearest_stations','confidence':'alternativa estimada; estaciones no reportadas','access_m':[round(da),round(db)],'from_name':a['name'],'to_name':b['name'],'note':'Alternativa ESTIMADA: se eligieron las estaciones de Metro más cercanas a puntos de referencia dentro de los distritos (ambas a menos de 3 km). Estas estaciones no fueron necesariamente utilizadas por los encuestados. Sólo se traza el tramo sobre la red publicada; accesos y pasillos no se dibujan. No reconstruye el viaje completo ni certifica operación de 2017.'})
 if len(route['segments'])==1:route['coords']=route['segments'][0]['coords']
 routes.append(route)
meta={'title':'Alternativas estimadas a partir de referencias distritales','routes':len(routes),'candidate_district_pairs':len(candidates),'excluded_nearest_station_beyond_3km':not_near,'excluded_same_nearest_station':same_station,'source':BASE+'/1','coordinates':'lat,lon','method':'Menor longitud sobre red Metro oficial; extremos elegidos por cercanía a referencias distritales, con límite de 3 km. Los extremos no son estaciones reportadas por la persona. Los accesos no se trazan.','scope':'Sólo Metro. Consultas de la muestra con al menos cinco registros. No cambia ningún conteo ni tiempo de encuesta.'}
path=args.output;path.write_text(json.dumps({'meta':meta,'routes':routes},ensure_ascii=False,separators=(',',':')));path.with_suffix('.json.gz').write_bytes(gzip.compress(path.read_bytes(),mtime=0))
print(meta);print(path,path.stat().st_size)

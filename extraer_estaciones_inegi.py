"""Extraer estaciones declaradas en EOD2017, sin inventar direcciones ni itinerarios."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse,csv,hashlib,io,json,zipfile
SOURCE_SHA256='120a43445039f5b9bbc7ff0c7365f8549e0bc1091ef828df7555e00cc4116a3a'
SELECTED={'02','05','11'}

def main(root,output):
 root,output=Path(root),Path(output);output.mkdir(exist_ok=True,parents=True)
 source=root/'fuente/eod_2017_csv.zip'
 if hashlib.sha256(source.read_bytes()).hexdigest()!=SOURCE_SHA256:raise ValueError('ZIP distinto al verificado')
 with zipfile.ZipFile(source) as z:
  def table(path):return csv.DictReader(io.TextIOWrapper(z.open(path),encoding='utf-8-sig'))
  catalogs=[]
  for field in ['1c','2c']:
   cats={r['tras']+r['est']:r['descrip'].strip() for r in table('ttransporte_eod2017/catalogos/p5_17_'+field+'.csv')}
   catalogs.append(cats)
  if catalogs[0]!=catalogs[1]:raise ValueError('Catálogos de estaciones no coinciden')
  cats=catalogs[0]
  geo=json.loads((root/'fuente/distritos_eod2017.geojson').read_text())
  zones={str(f['properties'].get('codigo',f['properties'].get('id'))).zfill(3) for f in geo['features']}
  trips={};coverage={'elegibles_antes_excluir_intradistritales':Counter(),'intradistritales':Counter(),'viajes_con_par_estaciones_distintas':Counter(),'intradistritales_con_par_estaciones_distintas':Counter(),'etapas_por_medio':Counter(),'etapas_pares_validos_por_medio':Counter(),'etapas_pares_distintos_por_medio':Counter()}
  for r in table('tviaje_eod2017/conjunto_de_datos/tviaje.csv'):
   if not any(r['p5_14_'+c]=='1' for c in SELECTED):continue
   if r['dto_origen'] not in zones or r['dto_dest'] not in zones:continue
   hh,mm=r['p5_9_1'],r['p5_9_2']
   if not(hh.isdecimal() and mm.isdecimal() and int(hh)<24 and int(mm)<60):continue
   day=r['p5_3'];intra=r['dto_origen']==r['dto_dest']
   trips[r['id_via']]={'dia':day,'h':int(hh),'o':r['dto_origen'],'d':r['dto_dest'],'intra':intra,'seleccion':[c for c in sorted(SELECTED) if r['p5_14_'+c]=='1']}
   coverage['elegibles_antes_excluir_intradistritales'][day]+=1
   if intra:coverage['intradistritales'][day]+=1
  stages=[];seen=defaultdict(set);seen_intra=defaultdict(set);grouped=defaultdict(lambda:defaultdict(set));sample={}
  for r in table('ttransporte_eod2017/conjunto_de_datos/ttransporte.csv'):
   trip=trips.get(r['id_via'])
   if not trip:continue
   mode=r['p5_14'];coverage['etapas_por_medio'][mode]+=1
   a,b=r['p5_17_1c'],r['p5_17_2c'];fr,to=mode+a,mode+b
   if a in ('','999') or b in ('','999') or fr not in cats or to not in cats:continue
   coverage['etapas_pares_validos_por_medio'][mode]+=1
   if cats[fr]==cats[to]:continue
   coverage['etapas_pares_distintos_por_medio'][mode]+=1
   ident=r['id_via'];day=trip['dia'];seen[day].add(ident)
   if trip['intra']:seen_intra[day].add(ident)
   stage={'id_via':ident,'id_tra':r['id_tra'],'dia':day,'h':trip['h'],'o':trip['o'],'d':trip['d'],'intra':trip['intra'],'mode':mode,'from':fr,'to':to,'from_code':a,'to_code':b,'from_name':cats[fr],'to_name':cats[to],'orden':int(r['p5_16']) if r['p5_16'].isdigit() else None}
   stages.append(stage)
   for filtercode in ['todos']+trip['seleccion']:
    group=(day,trip['h'],trip['o'],trip['d'],filtercode)
    pair=(mode,a,b)
    grouped[group][pair].add(ident)
    sample.setdefault((group,pair),ident)
 for day in ('1','2'):
  coverage['viajes_con_par_estaciones_distintas'][day]=len(seen[day]);coverage['intradistritales_con_par_estaciones_distintas'][day]=len(seen_intra[day])
 refs={}
 for group,pairs in sorted(grouped.items()):
  refs['|'.join(map(str,group))]=[{'mode':pair[0],'from':pair[0]+pair[1],'to':pair[0]+pair[2],'from_name':cats[pair[0]+pair[1]],'to_name':cats[pair[0]+pair[2]],'n':len(ids),'id_via_ejemplo':sample[(group,pair)]} for pair,ids in sorted(pairs.items(),key=lambda x:(-len(x[1]),x[0]))]
 meta={'fuente':'INEGI EOD2017 TTRANSPORTE','sha256_zip':SOURCE_SHA256,'criterio':'Viajes con uno de los tres transportes elegidos, distritos mapeables y salida válida. Sólo etapas con estaciones declaradas, conocidas y distintas. Una persona puede declarar varias etapas. N por par cuenta viajes distintos. El par no identifica la dirección final ni prueba las estaciones intermedias.','clave_grupo':'dia|hora|distrito_origen|distrito_destino|filtro','clave_estacion':'tras+est: código de transporte de dos dígitos y estación de tres dígitos'}
 for name,payload in [('estaciones_por_registro.json',{'meta':meta,'stages':stages}),('pares_estaciones_por_grupo.json',{'meta':meta,'groups':refs}),('cobertura_estaciones.json',{'meta':meta,**coverage}),('catalogo_estaciones_eod2017.json',cats)]:
  (output/name).write_text(json.dumps(payload,ensure_ascii=False,separators=(',',':')))
 with (output/'estaciones_por_registro.csv').open('w',encoding='utf-8-sig',newline='') as f:
  writer=csv.DictWriter(f,fieldnames=list(stages[0]));writer.writeheader();writer.writerows(stages)
 print(json.dumps(coverage,ensure_ascii=False,indent=2));print('STAGES',len(stages),'GROUPS',len(refs))

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();main(a.root,a.output)

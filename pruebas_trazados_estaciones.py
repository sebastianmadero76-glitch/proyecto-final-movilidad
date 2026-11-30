"""Validación de integridad y geometría de rutas de referencia (sin modificar fuentes)."""
import json,math,gzip,unittest,random
from pathlib import Path
class Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  base=Path(__file__).parent;cls.path=(base/'data/rutas_estaciones.json') if (base/'data/rutas_estaciones.json').exists() else (base/'rutas_estaciones.json');cls.data=json.loads(cls.path.read_text())
 def test_compressed_equal(self):self.assertEqual(gzip.decompress(self.path.with_suffix('.json.gz').read_bytes()),self.path.read_bytes())
 def test_station_crosswalk(self):
  stations=self.data['stations']
  for code,s in stations.items():
   self.assertEqual(len(code),5);self.assertIn(code[:2],('05','11'))
   self.assertTrue(18<s['lat']<21 and -101<s['lon']<-97)
  self.assertEqual(sum(k.startswith('05') for k in stations),195)
  self.assertEqual(stations['05014']['name'],'Pantitlán')
 def test_all_routes_structure(self):
  for key,r in self.data['routes'].items():
   self.assertEqual(key,r['mode']+'|'+r['from']+'|'+r['to'])
   self.assertNotEqual(r['from'],r['to']);self.assertTrue(r['segments']);self.assertGreater(r['km'],0)
   for seg in r['segments']:
    self.assertGreaterEqual(len(seg['coords']),2)
    for lat,lon in seg['coords']:self.assertTrue(18<lat<21 and -101<lon<-97)
 def test_metro_reverse_consistency(self):
  routes=self.data['routes'];pairs=sorted(k for k in routes if k.startswith('05|'))
  for k in random.Random(26).sample(pairs,min(300,len(pairs))):
   m,a,b=k.split('|');reverse=routes.get(m+'|'+b+'|'+a)
   if reverse:self.assertAlmostEqual(routes[k]['km'],reverse['km'],places=3)
 def test_pino_zocalo_uses_line_2(self):
  r=self.data['routes']['05|015|064'];self.assertEqual(r['lines'],['Metro L2']);self.assertLess(r['km'],1.5)
 def test_reported_station_endpoints_near_trace(self):
  def distance(a,b):
   lat=(a[0]+b[0])/2*math.pi/180
   return math.hypot((a[0]-b[0])*111320,(a[1]-b[1])*111320*math.cos(lat))
  for r in self.data['routes'].values():
   a=self.data['stations'][r['mode']+r['from']];b=self.data['stations'][r['mode']+r['to']]
   # Same BRT EOD17 code can have variants on opposite sides of a road.
   tolerance=750 if r['mode']=='05' else 450
   self.assertLess(distance(r['segments'][0]['coords'][0],[a['lat'],a['lon']]),tolerance)
   self.assertLess(distance(r['segments'][-1]['coords'][-1],[b['lat'],b['lon']]),tolerance)
if __name__=='__main__':unittest.main(verbosity=2)

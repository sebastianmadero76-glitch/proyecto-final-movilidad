"""Pruebas de la muestra sin expansión y conciliación con sus registros originales."""
from collections import Counter
from pathlib import Path
from statistics import median
import csv,json,gzip,unittest
import preparar_inegi as p
ROOT=Path(__file__).resolve().parent

class ReglasTests(unittest.TestCase):
    def test_mediana_ordinaria_par_e_impar(self):
        self.assertEqual(p.sample_median({10:1,100:1}),55)
        self.assertEqual(p.sample_median({10:2,100:1}),10)
        self.assertEqual(p.sample_median({10:1,20:1,30:1,40:1}),25)
        self.assertIsNone(p.sample_median({}))

    def test_factor_no_cambia_ningun_indicador(self):
        a,b=p.Bucket(),p.Bucket()
        for i in range(20):
            minutes=10 if i<10 else 100
            a.add({'factor':1,'minutos':minutes,'seleccion':['02','05']})
            b.add({'factor':1921 if i<10 else 5,'minutos':minutes,'seleccion':['02','05']})
        self.assertEqual(a.summary(),b.summary())
        self.assertEqual(a.summary()['mediana'],55)
        self.assertEqual(a.summary()['viajes'],20)
        self.assertEqual(a.summary()['horas'],round(1100/60,4))
        self.assertEqual(a.summary()['largos_pct'],50)
        self.assertEqual(a.summary()['modes_counts'],{'02':20,'05':20,'11':0})

    def test_cero_horas_es_valido_y_99_no(self):
        self.assertEqual(p.clock_minutes('00','00'),0)
        self.assertEqual(p.clock_minutes('23','59'),1439)
        for h,m in [('99','00'),('00','99'),('','00')]:self.assertIsNone(p.clock_minutes(h,m))

    def test_medianoche_y_extremos(self):
        self.assertEqual(p.duration_from_clocks(1430,20),(30,'medianoche_asumida'))
        self.assertEqual(p.duration_from_clocks(0,480),(480,'valida'))
        self.assertEqual(p.duration_from_clocks(0,481),(None,'duracion_fuera_1_480'))
        self.assertEqual(p.duration_from_clocks(10,10),(None,'duracion_fuera_1_480'))
        self.assertEqual(p.duration_from_clocks(10,None),(None,'horario_no_especificado'))

    def test_umbral_usa_duraciones_validas(self):
        b=p.Bucket()
        for _ in range(19):b.add({'factor':2,'minutos':100})
        b.add({'factor':500,'minutos':None})
        self.assertEqual(b.summary()['viajes'],20)
        self.assertEqual(b.summary()['viajes_duracion'],19)
        self.assertIsNone(b.summary()['mediana'])
        b.add({'factor':2,'minutos':100})
        self.assertEqual(b.summary()['mediana'],100)
        self.assertEqual(b.summary()['largos_pct'],100)

    def test_union_multimodal_no_duplica_id(self):
        rows={'1':{'id':'1','dia':'1','o':'001','d':'002','salida':420,'minutos':50,'factor':120,'seleccion':['02','05']}}
        result=p.build_queries(rows)
        for code in ['todos','02','05']:
            self.assertEqual(result['1'][code]['total']['n'],1)
            self.assertEqual(result['1'][code]['total']['viajes'],1)
        self.assertEqual(result['2']['todos']['total']['n'],0)
        self.assertEqual(len(result['2']['todos']['hours']),24)

    def test_par_estaciones_cuenta_viajes_no_repeticion_etapas(self):
        b=p.Bucket()
        b.add({'minutos':50,'seleccion':['05'],'station_pairs':[('05','014','020'),('05','014','020')]})
        b.add({'minutos':60,'seleccion':['05'],'station_pairs':[('05','014','020')]})
        self.assertEqual(b.summary()['station_pairs'],[{'mode':'05','from':'014','to':'020','n':2}])

@unittest.skipUnless((ROOT/'data/agregados_inegi.json').exists(),'Genera primero los datos reales.')
class DatosRealesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads((ROOT/'data/agregados_inegi.json').read_text())
        cls.audit=json.loads((ROOT/'data/auditoria_inegi.json').read_text())

    def test_fuente_y_exclusiones_verificadas(self):
        self.assertEqual(self.audit['filas_tviaje'],531594)
        self.assertEqual(self.audit['filas_ttransporte'],890748)
        self.assertEqual(self.audit['conteos_fuente_por_dia'],{'1':329580,'2':202014})
        self.assertEqual(self.audit['elegibles_antes_excluir_intradistritales_por_dia'],{'1':114763,'2':66035})
        self.assertEqual(self.audit['elegibles_por_dia'],{'1':99096,'2':57368})
        self.assertEqual(self.data['meta']['n'],156464)
        self.assertEqual(self.data['meta']['distritos'],194)
        self.assertEqual(self.audit['sha256_zip'],p.SOURCE_SHA256)
        self.assertEqual(self.data['meta']['metodo_conteo'],'muestra_sin_expandir')

    def test_conciliacion_csv_y_oraculo_mediana_simple(self):
        days=Counter();ids=set();minutes=[];n=0;mode_counts=Counter()
        with (ROOT/'data/viajes_inegi.csv').open(encoding='utf-8-sig',newline='') as f:
            for row in csv.DictReader(f):
                self.assertNotIn(row['id_via'],ids);ids.add(row['id_via'])
                self.assertNotEqual(row['origen'],row['destino'])
                self.assertGreater(int(row['factor']),0) # se conserva original, no se usa
                days[row['dia']]+=1
                if row['dia']=='1' and row['incluye_05']=='1' and int(row['salida'])//60==7:
                    n+=1
                    for code in p.SELECTED:
                        if row['incluye_'+code]=='1':mode_counts[code]+=1
                    if row['minutos']:minutes.append(int(row['minutos']))
        for day in ['1','2']:
            total=self.data['queries'][day]['todos']['total']
            self.assertEqual(total['n'],days[day]);self.assertEqual(total['viajes'],days[day])
        actual=self.data['queries']['1']['05']['hours'][7]
        self.assertEqual((actual['n'],actual['viajes'],actual['duracion_n'],actual['viajes_duracion']),(n,n,len(minutes),len(minutes)))
        self.assertEqual(actual['mediana'],median(minutes))
        self.assertAlmostEqual(actual['horas'],sum(minutes)/60,places=3)
        self.assertAlmostEqual(actual['largos_pct'],sum(m>=90 for m in minutes)/len(minutes)*100,places=3)
        self.assertEqual(actual['modes_counts'],{c:mode_counts[c] for c in p.SELECTED})

    def test_agregados_concilian_sin_expansion_ni_intra(self):
        p.validate_queries(self.data['queries'],self.audit)

    def test_copia_comprimida_identica(self):
        self.assertEqual(gzip.decompress((ROOT/'data/agregados_inegi.json.gz').read_bytes()),(ROOT/'data/agregados_inegi.json').read_bytes())

    def test_pares_reportados_concilian_etapas_fuente(self):
        # Todos los pares publicados por OD/hora proceden de estaciones declaradas.
        # El extractor independiente conserva incluso intradistritales que este sitio excluye.
        from zipfile import ZipFile
        import io
        source_ids={}
        with (ROOT/'data/viajes_inegi.csv').open(encoding='utf-8-sig',newline='') as f:
            for row in csv.DictReader(f):source_ids[row['id_via']]=(row['dia'],int(row['salida'])//60,row['origen'],row['destino'],[c for c in p.SELECTED if row['incluye_'+c]=='1'])
        counts=Counter();seen=set()
        with ZipFile(ROOT/'fuente/eod_2017_csv.zip') as z:
            labels={(r['tras'],r['est']):r['descrip'].strip() for r in csv.DictReader(io.TextIOWrapper(z.open('ttransporte_eod2017/catalogos/p5_17_1c.csv'),encoding='utf-8-sig'))}
            for row in csv.DictReader(io.TextIOWrapper(z.open('ttransporte_eod2017/conjunto_de_datos/ttransporte.csv'),encoding='utf-8-sig')):
                trip=source_ids.get(row['id_via'])
                if not trip:continue
                mode,fr,to=row['p5_14'],row['p5_17_1c'],row['p5_17_2c']
                if mode not in ('05','11') or fr in ('','999') or to in ('','999') or (mode,fr) not in labels or (mode,to) not in labels or labels[(mode,fr)]==labels[(mode,to)]:continue
                unique=(row['id_via'],mode,fr,to)
                if unique in seen:continue
                seen.add(unique);day,h,o,d,filters=trip
                for code in ['todos']+filters:counts[(day,code,h,o,d,mode,fr,to)]+=1
        for day in ['1','2']:
            for code in ['todos']+list(p.SELECTED):
                for flow in self.data['queries'][day][code]['flows']:
                    for pair in flow['station_pairs']:
                        self.assertEqual(pair['n'],counts[(day,code,flow['h'],flow['o'],flow['d'],pair['mode'],pair['from'],pair['to'])])

if __name__=='__main__':unittest.main(verbosity=2)

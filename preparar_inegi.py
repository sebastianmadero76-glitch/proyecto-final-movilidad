"""Prueba1: preparar observaciones reales de la EOD 2017, sin simular viajes.

Entrada: fuente/eod_2017_csv.zip y fuente/distritos_eod2017.geojson.
Salida: agregados de la muestra sin ponderar, CSV derivado y auditoría.
Se excluyen conexiones dentro del mismo distrito porque no se publica su dirección fina.
Cada ejecución conserva el ZIP original y valida los resultados antes de publicar.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
import argparse
import csv
import hashlib
import gzip
import io
import json
import math
import os
import shutil
import tempfile
import zipfile

SOURCE_URL = 'https://www.inegi.org.mx/contenidos/programas/eod/2017/datosabiertos/eod_2017_csv.zip'
SOURCE_SHA256 = '120a43445039f5b9bbc7ff0c7365f8549e0bc1091ef828df7555e00cc4116a3a'
SOURCE_TRIPS = 531594
SOURCE_STAGES = 890748
MIN_DURATION_N = 20
MIN_MAP_N = 5
MAX_DURATION = 480
LONG_MINUTES = 90
SELECTED = ('02', '05', '11')
FILTERS = [
    {'id': 'todos', 'nombre': 'Los tres transportes', 'color': '#6550a0'},
    {'id': '02', 'nombre': 'Colectivo / Micro', 'color': '#087f68'},
    {'id': '05', 'nombre': 'Metro', 'color': '#4168dc'},
    {'id': '11', 'nombre': 'Metrobús / Mexibús', 'color': '#be5d30'},
]
DAYS = [{'id': '1', 'nombre': 'Entre semana'}, {'id': '2', 'nombre': 'Sábado'}]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def integer(value):
    text = str(value).strip()
    return int(text) if text.isdecimal() else None


def clock_minutes(hour, minute):
    h, m = integer(hour), integer(minute)
    return h * 60 + m if h is not None and m is not None and 0 <= h < 24 and 0 <= m < 60 else None


def duration_from_clocks(start, end):
    if start is None or end is None:
        return None, 'horario_no_especificado'
    duration = (end - start) % 1440
    if not 0 < duration <= MAX_DURATION:
        return None, 'duracion_fuera_1_480'
    return duration, 'medianoche_asumida' if end < start else 'valida'


def sample_median(histogram):
    """Mediana ordinaria de registros: media de los dos centrales si n es par."""
    total = sum(histogram.values())
    if not histogram or total <= 0:
        return None
    lower, upper = (total - 1) // 2, total // 2
    cumulative, low = 0, None
    for value, count in sorted(histogram.items()):
        previous = cumulative
        cumulative += count
        if low is None and previous <= lower < cumulative:
            low = value
        if previous <= upper < cumulative:
            return (low + value) / 2
    raise ValueError('Histograma de duración inválido.')


@dataclass
class Bucket:
    n: int = 0
    viajes: int = 0
    duracion_n: int = 0
    viajes_duracion: int = 0
    total_minutes: int = 0
    long_n: int = 0
    histogram: Counter = field(default_factory=Counter)
    modes_counts: Counter = field(default_factory=Counter)
    station_pairs: Counter = field(default_factory=Counter)
    rows: list | None = None

    def add(self, row):
        self.n += 1
        # El factor original se conserva en CSV, pero no interviene en estas métricas.
        self.viajes += 1
        self.modes_counts.update(set(row.get('seleccion', [])))
        self.station_pairs.update(set(row.get('station_pairs', [])))
        if row['minutos'] is not None:
            duration = row['minutos']
            self.duracion_n += 1
            self.viajes_duracion += 1
            self.total_minutes += duration
            self.long_n += 1 if duration >= LONG_MINUTES else 0
            self.histogram[duration] += 1
            if self.rows is not None:
                self.rows.append(row)

    def summary(self):
        enough = self.duracion_n >= MIN_DURATION_N
        return {
            'n': self.n,
            'viajes': self.viajes,
            'duracion_n': self.duracion_n,
            'viajes_duracion': self.viajes_duracion,
            'mediana': sample_median(self.histogram) if enough else None,
            'horas': round(self.total_minutes / 60, 4),
            'largos_pct': round(self.long_n / self.viajes_duracion * 100, 4) if enough else None,
            'modes_counts': {code: self.modes_counts[code] for code in SELECTED},
            'station_pairs': [{'mode': pair[0], 'from': pair[1], 'to': pair[2], 'n': count} for pair, count in sorted(self.station_pairs.items(), key=lambda item: (-item[1], item[0]))[:3]],
        }


def table(archive, name):
    return csv.DictReader(io.TextIOWrapper(archive.open(name), encoding='utf-8-sig', newline=''))


def catalog(archive, name):
    raw = archive.read(name)
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = raw.decode('cp1252')
    rows = list(csv.DictReader(io.StringIO(text)))
    output = {}
    for row in rows:
        code, label = row['cve'].strip(), row['descrip'].strip()
        require(code not in output or output[code] == label, 'Etiqueta geográfica contradictoria: ' + code)
        output[code] = label
    return output


def load_geography(path, district_names):
    raw = path.read_bytes()
    geo = json.loads(raw)
    require(geo.get('type') == 'FeatureCollection', 'Geografía no es FeatureCollection.')
    zones = []
    ids = set()
    for feature in geo['features']:
        prop = feature['properties']
        code = str(prop.get('codigo', prop.get('id', ''))).zfill(3)
        require(code in district_names and code not in ('888', '999') and code not in ids, 'Código de distrito geográfico desconocido o repetido: ' + code)
        require(feature['geometry']['type'] in ('Polygon', 'MultiPolygon'), 'Distrito sin polígono.')
        lon, lat = prop.get('lon'), prop.get('lat')
        require(type(lon) in (int, float) and type(lat) in (int, float) and math.isfinite(lon) and math.isfinite(lat) and -101 < lon < -97 and 18 < lat < 22, 'Falta punto interior válido del distrito ' + code)
        ids.add(code)
        prop['id'] = code
        prop['nombre'] = district_names[code]
        zones.append({'id': code, 'nombre': district_names[code], 'lat': lat, 'lon': lon})
    expected = set(district_names) - {'888', '999'}
    require(ids == expected, 'La cartografía y el catálogo no coinciden: faltan ' + str(sorted(expected - ids)) + '; sobran ' + str(sorted(ids - expected)))
    return geo, sorted(zones, key=lambda z: z['id']), digest(raw)


def load_records(root):
    source = root / 'fuente/eod_2017_csv.zip'
    raw_hash = digest(source.read_bytes())
    require(raw_hash == SOURCE_SHA256, 'El ZIP no coincide con la descarga original verificada de INEGI.')
    audit = {
        'fuente_url': SOURCE_URL, 'sha256_zip': raw_hash,
        'filas_tviaje': 0, 'filas_ttransporte': 0,
        'conteos_fuente_por_dia': Counter(), 'viajes_expandidos_fuente_por_dia': Counter(),
        'seleccion_tres_por_dia': Counter(), 'elegibles_por_dia': Counter(),
        'elegibles_antes_excluir_intradistritales_por_dia': Counter(),
        'exclusiones_por_dia': {day['id']: Counter() for day in DAYS},
        'calidad_duracion_por_dia': {day['id']: Counter() for day in DAYS},
        'marginales_transportes_fuente': {day['id']: Counter() for day in DAYS},
    }
    records = {}
    all_trip_ids = set()
    with zipfile.ZipFile(source) as archive:
        names = catalog(archive, 'tviaje_eod2017/catalogos/dto_origen.csv')
        names_dest = catalog(archive, 'tviaje_eod2017/catalogos/dto_dest.csv')
        require(names == names_dest, 'Los catálogos de origen y destino difieren.')
        geography, zones, geo_hash = load_geography(root / 'fuente/distritos_eod2017.geojson', names)
        valid_zones = {z['id'] for z in zones}
        mode_names = catalog(archive, 'ttransporte_eod2017/catalogos/p5_14.csv')
        purposes = catalog(archive, 'tviaje_eod2017/catalogos/p5_13.csv')
        station_catalog = {(r['tras'], r['est']): r['descrip'].strip() for r in table(archive, 'ttransporte_eod2017/catalogos/p5_17_1c.csv')}
        station_dest_catalog = {(r['tras'], r['est']): r['descrip'].strip() for r in table(archive, 'ttransporte_eod2017/catalogos/p5_17_2c.csv')}
        require(station_catalog == station_dest_catalog, 'Los catálogos de estaciones difieren.')
        audit['etapas_con_par_estaciones_distintas_por_medio'] = Counter()
        for row in table(archive, 'tviaje_eod2017/conjunto_de_datos/tviaje.csv'):
            audit['filas_tviaje'] += 1
            ident, day = row['id_via'], row['p5_3']
            require(ident not in all_trip_ids, 'Viaje duplicado: ' + ident)
            all_trip_ids.add(ident)
            weight = integer(row['factor'])
            require(day in ('1', '2') and weight is not None and weight > 0, 'Día o factor inválido en ' + ident)
            audit['conteos_fuente_por_dia'][day] += 1
            audit['viajes_expandidos_fuente_por_dia'][day] += weight
            selected = [code for code in SELECTED if row['p5_14_' + code] == '1']
            for code in selected:
                audit['marginales_transportes_fuente'][day][code] += 1
            if not selected:
                continue
            audit['seleccion_tres_por_dia'][day] += 1
            origin, destination = row['dto_origen'], row['dto_dest']
            if origin not in valid_zones or destination not in valid_zones:
                audit['exclusiones_por_dia'][day]['origen_o_destino_no_mapeable'] += 1
                continue
            start = clock_minutes(row['p5_9_1'], row['p5_9_2'])
            if start is None:
                audit['exclusiones_por_dia'][day]['salida_no_especificada'] += 1
                continue
            audit['elegibles_antes_excluir_intradistritales_por_dia'][day] += 1
            if origin == destination:
                audit['exclusiones_por_dia'][day]['mismo_distrito_sin_direccion_fina'] += 1
                continue
            end = clock_minutes(row['p5_10_1'], row['p5_10_2'])
            duration, quality = duration_from_clocks(start, end)
            audit['calidad_duracion_por_dia'][day][quality] += 1
            age = integer(row['edad'])
            records[ident] = {
                'id': ident, 'dia': day, 'o': origin, 'd': destination,
                'salida': start, 'minutos': duration, 'factor': weight,
                'seleccion': selected,
                'medios_codigos': [code for code in mode_names if row['p5_14_' + code] == '1'],
                'motivo': purposes.get(row['p5_13'], 'No especificado'),
                'edad': age if age is not None and 6 <= age <= 97 else None,
                'sexo': {'1': 'Hombre', '2': 'Mujer'}.get(row['sexo'], 'No especificado'),
                'calidad_duracion': quality,
                'etapas_fuente': [], 'station_pairs': set(), 'estaciones': [],
            }
            audit['elegibles_por_dia'][day] += 1
        require(audit['filas_tviaje'] == SOURCE_TRIPS, 'Cantidad de viajes fuente inesperada.')
        stage_ids = set()
        for row in table(archive, 'ttransporte_eod2017/conjunto_de_datos/ttransporte.csv'):
            audit['filas_ttransporte'] += 1
            require(row['id_tra'] not in stage_ids, 'Registro de transporte duplicado.')
            stage_ids.add(row['id_tra'])
            require(row['id_via'] in all_trip_ids, 'Registro de transporte sin viaje.')
            record = records.get(row['id_via'])
            if record is not None:
                require(row['p5_3'] == record['dia'] and integer(row['factor']) == record['factor'], 'Etapa y viaje tienen día/factor distintos.')
                order = integer(row['p5_16']) or 99
                record['etapas_fuente'].append((order, integer(row['id_tra']) or 0, row['p5_14']))
                mode, fr, to = row['p5_14'], row['p5_17_1c'], row['p5_17_2c']
                if mode in ('05', '11') and fr not in ('', '999') and to not in ('', '999') and (mode, fr) in station_catalog and (mode, to) in station_catalog and station_catalog[(mode, fr)] != station_catalog[(mode, to)]:
                    record['station_pairs'].add((mode, fr, to))
                    record['estaciones'].append({'mode': mode, 'from': fr, 'to': to, 'from_name': station_catalog[(mode, fr)], 'to_name': station_catalog[(mode, to)], 'orden': order})
                    audit['etapas_con_par_estaciones_distintas_por_medio'][mode] += 1
        require(audit['filas_ttransporte'] == SOURCE_STAGES, 'Cantidad de registros de transporte inesperada.')
    mismatch = 0
    for record in records.values():
        sequence = [part[2] for part in sorted(record.pop('etapas_fuente'))]
        record['etapas'] = len(sequence)
        record['estaciones'].sort(key=lambda stage: stage['orden'])
        record['medios'] = [mode_names.get(code, code) for code in sequence]
        record['edad_etiqueta'] = ('97 años o más' if record['edad'] == 97 else str(record['edad']) + ' años') if record['edad'] is not None else 'No especificada'
        record['medios_coherentes'] = set(sequence) == set(record['medios_codigos'])
        if not record['medios_coherentes']:
            mismatch += 1
    audit['viajes_con_discrepancia_medios_vs_etapas'] = mismatch
    audit['sha256_geografia'] = geo_hash
    return records, geography, zones, audit


def example(row):
    return {key: row[key] for key in ('id', 'salida', 'minutos', 'medios', 'motivo', 'edad', 'edad_etiqueta', 'sexo', 'etapas', 'estaciones')}


def build_queries(records):
    buckets = {}
    for day in ('1', '2'):
        for code in ('todos',) + SELECTED:
            buckets[(day, code)] = {'total': Bucket(), 'hours': [Bucket() for _ in range(24)], 'flows': {}, 'routeTotals': {}}
    for record in records.values():
        day, hour, route = record['dia'], record['salida'] // 60, record['o'] + '|' + record['d']
        for code in ['todos'] + record['seleccion']:
            query = buckets[(day, code)]
            query['total'].add(record)
            query['hours'][hour].add(record)
            flow = (hour, record['o'], record['d'])
            if flow not in query['flows']:
                query['flows'][flow] = Bucket(rows=[])
            query['flows'][flow].add(record)
            if route not in query['routeTotals']:
                query['routeTotals'][route] = Bucket()
            query['routeTotals'][route].add(record)
    result = {day: {} for day in ('1', '2')}
    for (day, code), query in buckets.items():
        flows = []
        for (hour, origin, destination), bucket in sorted(query['flows'].items()):
            summary = bucket.summary()
            flow = {'o': origin, 'd': destination, 'h': hour, **summary}
            if summary['mediana'] is not None:
                examples = sorted((row for row in bucket.rows if row.get('medios_coherentes', True)), key=lambda row: (abs(row['minutos'] - summary['mediana']), int(row['id'])))[:3]
                flow['ejemplos'] = [example(row) for row in examples]
            flows.append(flow)
        routes = {route: {'o': route.split('|')[0], 'd': route.split('|')[1], **bucket.summary()} for route, bucket in sorted(query['routeTotals'].items())}
        result[day][code] = {'total': query['total'].summary(), 'hours': [{'h': h, **bucket.summary()} for h, bucket in enumerate(query['hours'])], 'flows': flows, 'routeTotals': routes}
    return result


def validate_queries(queries, audit):
    for day in ('1', '2'):
        union = queries[day]['todos']
        require(union['total']['n'] == audit['elegibles_por_dia'][day], 'Total de selección incompatible con auditoría.')
        prior = audit['elegibles_antes_excluir_intradistritales_por_dia'][day]
        intra = audit['exclusiones_por_dia'][day]['mismo_distrito_sin_direccion_fina']
        require(prior == intra + union['total']['n'], 'Las exclusiones intradistritales no concilian.')
        for code in ('todos',) + SELECTED:
            query = queries[day][code]
            summaries = [query['total'], *query['hours'], *query['flows'], *query['routeTotals'].values()]
            for summary in summaries:
                require(summary['viajes'] == summary['n'] and summary['viajes_duracion'] == summary['duracion_n'], 'La muestra no admite expansión de conteos.')
                require(set(summary['modes_counts']) == set(SELECTED), 'Conteos por medio incompletos.')
                require(all(type(value) is int and 0 <= value <= summary['n'] for value in summary['modes_counts'].values()), 'Conteos de transporte inválidos.')
                require(len(summary['station_pairs']) <= 3 and all(0 < pair['n'] <= summary['n'] and pair['mode'] in ('05', '11') and pair['from'] != pair['to'] for pair in summary['station_pairs']), 'Pares de estaciones inválidos.')
                if code != 'todos':
                    require(summary['modes_counts'][code] == summary['n'], 'El medio filtrado no coincide con su muestra.')
            require(len(query['hours']) == 24, 'Faltan horas.')
            for field in ('n', 'viajes', 'duracion_n', 'viajes_duracion'):
                require(sum(h[field] for h in query['hours']) == query['total'][field], 'Horas no concilian: ' + field)
                require(sum(f[field] for f in query['flows']) == query['total'][field], 'Conexiones no concilian: ' + field)
                require(sum(r[field] for r in query['routeTotals'].values()) == query['total'][field], 'Totales OD no concilian: ' + field)
            seen = set()
            for flow in query['flows']:
                key = (flow['h'], flow['o'], flow['d'])
                require(key not in seen, 'Conexión repetida.')
                require(flow['o'] != flow['d'], 'No se permiten conexiones intradistritales sin detalle.')
                require(flow['viajes'] == flow['n'] and flow['viajes_duracion'] == flow['duracion_n'], 'Conteos expandidos no permitidos.')
                require(all(0 <= value <= flow['n'] for value in flow['modes_counts'].values()), 'Conteos de transporte inválidos.')
                seen.add(key)
                require(0 <= flow['duracion_n'] <= flow['n'] and 0 <= flow['viajes_duracion'] <= flow['viajes'], 'Cobertura de duración inválida.')
                require((flow['mediana'] is None) == (flow['duracion_n'] < MIN_DURATION_N), 'Umbral de muestra incoherente.')
                if flow['mediana'] is not None:
                    require(0 < flow['mediana'] <= MAX_DURATION and 0 <= flow['largos_pct'] <= 100, 'Duración o porcentaje inválido.')
                    require(len(flow['ejemplos']) <= 3 and all(e['minutos'] is not None for e in flow['ejemplos']), 'Ejemplos inválidos.')
        require(union['total']['n'] <= sum(queries[day][c]['total']['n'] for c in SELECTED), 'La unión duplica o pierde registros.')


def write_outputs(root, payload, geography, audit, records):
    destination = root / 'data'
    destination.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.inegi-', dir=root) as temp:
        stage = Path(temp)
        raw_payload = compact(payload).encode('utf-8')
        (stage / 'agregados_inegi.json').write_bytes(raw_payload)
        (stage / 'agregados_inegi.json.gz').write_bytes(gzip.compress(raw_payload, compresslevel=7, mtime=0))
        (stage / 'distritos.geojson').write_text(compact(geography), encoding='utf-8')
        (stage / 'auditoria_inegi.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
        sources = {'datos': {'institucion': 'INEGI', 'titulo': 'Encuesta Origen Destino en Hogares de la Zona Metropolitana del Valle de México 2017', 'programa': 'https://www.inegi.org.mx/programas/eod/2017/default.html', 'descarga': SOURCE_URL, 'sha256_zip': SOURCE_SHA256, 'archivos': ['tviaje_eod2017/conjunto_de_datos/tviaje.csv', 'ttransporte_eod2017/conjunto_de_datos/ttransporte.csv']}, 'geografia': {'institucion': 'Instituto de Ingeniería, UNAM', 'archivo_local': 'fuente/distritos_eod2017.geojson', 'sha256': audit['sha256_geografia'], 'procedencia': geography.get('metadata', geography.get('meta', {}))}, 'nota': 'Los registros provienen de la encuesta de 2017. No son una simulación ni seguimiento de personas en tiempo real. La cartografía de fondo puede ser actual.'}
        (stage / 'fuentes_inegi.json').write_text(json.dumps(sources, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
        fields = ['id_via', 'dia', 'origen', 'destino', 'salida', 'minutos', 'factor', 'incluye_02', 'incluye_05', 'incluye_11', 'etapas', 'edad', 'sexo', 'motivo', 'calidad_duracion']
        with (stage / 'viajes_inegi.csv').open('w', newline='', encoding='utf-8-sig') as file:
            writer = csv.DictWriter(file, fieldnames=fields)
            writer.writeheader()
            for r in sorted(records.values(), key=lambda r: int(r['id'])):
                writer.writerow({'id_via': r['id'], 'dia': r['dia'], 'origen': r['o'], 'destino': r['d'], 'salida': r['salida'], 'minutos': r['minutos'], 'factor': r['factor'], 'incluye_02': int('02' in r['seleccion']), 'incluye_05': int('05' in r['seleccion']), 'incluye_11': int('11' in r['seleccion']), 'etapas': r['etapas'], 'edad': r['edad'], 'sexo': r['sexo'], 'motivo': r['motivo'], 'calidad_duracion': r['calidad_duracion']})
        manifest = {path.name: digest(path.read_bytes()) for path in sorted(stage.iterdir())}
        (stage / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
        backup = None
        if any((destination / name).exists() for name in manifest):
            backup = root / ('respaldo_datos_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
            backup.mkdir()
            for path in stage.iterdir():
                old = destination / path.name
                if old.exists():
                    shutil.copy2(old, backup / old.name)
        changed = []
        try:
            for path in sorted(stage.iterdir()):
                os.replace(path, destination / path.name)
                changed.append(path.name)
        except BaseException:
            for name in changed:
                if backup is not None and (backup / name).exists():
                    shutil.copy2(backup / name, destination / name)
                else:
                    (destination / name).unlink(missing_ok=True)
            raise


def prepare(root):
    root = Path(root)
    records, geography, zones, audit = load_records(root)
    queries = build_queries(records)
    validate_queries(queries, audit)
    timestamp = datetime.now(timezone.utc).isoformat()
    audit['generado_utc'] = timestamp
    audit['politica'] = {
        'muestra_minima_mapa': MIN_MAP_N, 'muestra_minima_duracion': MIN_DURATION_N,
        'duracion_maxima_min': MAX_DURATION, 'viaje_largo_desde_min': LONG_MINUTES,
        'duracion': 'Diferencia entre llegada y salida; si llegada es anterior se asume cruce de medianoche. Duraciones fuera de 1–480 min no entran en los indicadores de tiempo, pero conservan sus conteos cuando origen, destino y salida son válidos.',
        'mediana_muestra': 'Mediana ordinaria de las duraciones válidas, sin factores de expansión. Si hay un número par de observaciones se promedian los dos valores centrales.',
        'conteos': 'Conteos de viajes encuestados sin expansión poblacional: cada ID_VIA se cuenta una vez en todos. Los filtros de medio se solapan y no deben sumarse. El campo factor se conserva únicamente para trazabilidad.',
        'alcance_muestra': 'Las frecuencias describen la muestra analizada. No representan afluencia, ocupación, pasajeros ni flujos poblacionales.',
        'station_pairs': 'Hasta tres pares de estaciones declarados con mayor número de viajes distintos por grupo. N cuenta ID_VIA únicos; un viaje puede contener varios pares, por lo que no se suman. Cada par sólo describe esa etapa y no la ruta completa de todos los viajes del grupo.',
        'geografia': 'Origen y destino distritales; puntos interiores de polígonos como referencias. Se excluyen los viajes con el mismo distrito de origen y destino porque TVIAJE no publica dirección ni coordenadas intradistritales. Los nombres de estaciones en TTRANSPORTE permiten investigar tramos específicos por separado; no reconstruyen la dirección final. Las conexiones dibujadas no son trayectorias GPS.',
        'horas': 'Suma de minutos reportados/60 de los registros con duración válida; sin factor de expansión. No equivale a tiempo perdido ni recuperable.',
        'etapas': 'Número de registros asociados en TTRANSPORTE, incluyendo caminar; no equivale al número de transbordos de línea.',
        'gasto': 'No integrado en la primera versión; requiere validar cobertura, unidades y códigos de no respuesta por etapa.',
    }
    payload = {
        'meta': {'titulo': 'A dónde vamos · EOD 2017', 'fuente': 'INEGI EOD 2017', 'anio': 2017, 'generado_utc': timestamp,
                 'sha256_fuente': SOURCE_SHA256, 'fuente_url': SOURCE_URL, 'filas_fuente': SOURCE_TRIPS,
                 'filas_transporte': SOURCE_STAGES, 'n': len(records), 'distritos': len(zones),
                 'min_map_n': MIN_MAP_N, 'min_duration_n': MIN_DURATION_N, 'long_minutes': LONG_MINUTES,
                 'max_duration_minutes': MAX_DURATION, 'metodo_conteo': 'muestra_sin_expandir', 'metodo_mediana': 'mediana_ordinaria', 'excluye_intradistritales': True, 'notas': audit['politica'],
                 'calidad': {'fuente_por_dia': audit['conteos_fuente_por_dia'], 'seleccion_tres_por_dia': audit['seleccion_tres_por_dia'],
                             'elegibles_por_dia': audit['elegibles_por_dia'], 'elegibles_antes_excluir_intradistritales_por_dia': audit['elegibles_antes_excluir_intradistritales_por_dia'], 'exclusiones_por_dia': audit['exclusiones_por_dia'],
                             'duracion_por_dia': audit['calidad_duracion_por_dia']}},
        'zones': zones, 'filters': FILTERS, 'days': DAYS, 'queries': queries,
    }
    write_outputs(root, payload, geography, audit, records)
    return {'viajes_fuente': SOURCE_TRIPS, 'registros_transporte': SOURCE_STAGES, 'viajes_seleccionados_validos': len(records), 'distritos': len(zones), 'entre_semana': queries['1']['todos']['total'], 'sabado': queries['2']['todos']['total']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    print(json.dumps(prepare(args.root), ensure_ascii=False, indent=2, allow_nan=False), flush=True)


if __name__ == '__main__':
    main()

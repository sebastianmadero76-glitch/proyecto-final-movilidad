"""Deriva cartografía web de los distritos oficiales EOD 2017 de GIITRAL-UNAM.

Usa GeoPandas/Shapely. No altera el ZIP original ni los microdatos.
"""
from pathlib import Path
import argparse, csv, hashlib, io, json, tempfile, zipfile
import geopandas as gpd
from shapely.geometry import mapping, shape, Point

SOURCE = 'http://giitral.iingen.unam.mx/Estudios/assets/img/mapas/hogares/DistritosEODHogaresZMVM2017.zip'
SOURCE_SHA = '5028a33af85f0d4aa21497e83c69aa84a0ff16ddd8d35f6a9e633f497787364c'

def require(condition, message):
    if not condition:
        raise ValueError(message)

def round_coords(value):
    if isinstance(value, (tuple, list)):
        return [round_coords(v) for v in value]
    return round(value, 7)

def derive(source_zip, inegi_zip):
    source_zip = Path(source_zip)
    require(hashlib.sha256(source_zip.read_bytes()).hexdigest() == SOURCE_SHA,
            'El ZIP geográfico no coincide con la fuente verificada.')
    with tempfile.TemporaryDirectory() as td:
        with zipfile.ZipFile(source_zip) as archive:
            require(archive.testzip() is None, 'Error CRC del ZIP geográfico.')
            for name in archive.namelist():
                require(Path(name).name == name, 'Ruta inesperada en el ZIP geográfico.')
            archive.extractall(td)
        g = gpd.read_file(Path(td) / 'DistritosEODHogaresZMVM2017.shp', encoding='utf-8')
    g = g.sort_values('Distrito').reset_index(drop=True)
    require(g.crs.to_epsg() == 32614, 'CRS original inesperado.')
    require(len(g) == 194 and g.Distrito.nunique() == 194 and g.is_valid.all(),
            'La fuente debe contener 194 distritos únicos con geometría válida.')
    with zipfile.ZipFile(inegi_zip) as archive:
        raw = archive.read('tviaje_eod2017/catalogos/dto_origen.csv').decode('utf-8-sig')
    codes = {r['cve'] for r in csv.DictReader(io.StringIO(raw))} - {'888', '999'}
    require(codes == set(g.Distrito), 'Los códigos geográficos no coinciden con INEGI.')
    points = gpd.GeoSeries(g.geometry.representative_point(), crs=g.crs).to_crs(4326)
    areas = g.geometry.area / 1e6
    simplified = gpd.GeoSeries(g.geometry.simplify(20, preserve_topology=True), crs=g.crs).to_crs(4326)
    features = []
    for index, row in g.iterrows():
        geom = mapping(simplified.iloc[index])
        geom['coordinates'] = round_coords(geom['coordinates'])
        properties = {'codigo': row.Distrito, 'nombre': row.Descripcio.strip(),
                      'lon': round(points.iloc[index].x, 7),
                      'lat': round(points.iloc[index].y, 7),
                      'area_km2': round(areas.iloc[index], 3)}
        final = shape(geom)
        require(final.is_valid and Point(properties['lon'], properties['lat']).within(final),
                'Geometría o punto interior inválido: ' + row.Distrito)
        features.append({'type': 'Feature', 'id': row.Distrito,
                         'properties': properties, 'geometry': geom})
    metadata = {
        'fuente': 'GIITRAL, Instituto de Ingeniería, UNAM',
        'pagina': 'http://giitral.iingen.unam.mx/Estudios/EOD-Hogares-01.html#distritos',
        'url_original': SOURCE, 'sha256_original': SOURCE_SHA,
        'crs_original': 'EPSG:32614', 'crs_salida': 'EPSG:4326',
        'simplificacion_metros': 20,
        'metodo_punto': 'Punto interior calculado con representative_point sobre el polígono original; no sitio de entrevista ni coordenada personal.',
        'distritos': 194,
        'coincidencia_catalogo_inegi': '194 de 194 códigos geográficos válidos; se excluyen 888 y 999 del mapa.',
        'bounds': [round(v, 7) for v in simplified.total_bounds],
        'licencia': 'No se observó una licencia específica en la página. Conservar atribución a GIITRAL-IINGEN-UNAM y revisar condiciones antes de publicación externa.'
    }
    return {'type': 'FeatureCollection', 'metadata': metadata, 'features': features}

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--zip-geografico', required=True)
    parser.add_argument('--zip-inegi', required=True)
    parser.add_argument('--salida', required=True)
    args = parser.parse_args()
    payload = derive(args.zip_geografico, args.zip_inegi)
    destination = Path(args.salida)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(payload, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print('Cartografía válida:', len(payload['features']), 'distritos.', destination)

"""Construye docs/ para GitHub Pages sin publicar respaldos ni archivos privados.

Uso: python3 publicar_github.py
     python3 publicar_github.py --verificar
     python3 publicar_github.py --restaurar-datos
El servidor local usa los archivos originales; docs/ es una copia estática.
"""
from __future__ import annotations
import argparse
import csv
import gzip
import hashlib
from html.parser import HTMLParser
import json
import math
from pathlib import Path
import re
import shutil
import tempfile
import time
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent
MARKER = '.generado_por_publicar_github'
JSONS = ('agregados_inegi', 'rutas_estaciones', 'trazados_estimados')
STATIC = ('index.html', 'app.js', 'estilos.css', 'estilos_inegi.css')
DATA = ('distritos.geojson', 'auditoria_inegi.json', 'fuentes_inegi.json')
INEGI_ZIP = 'https://www.inegi.org.mx/contenidos/programas/eod/2017/datosabiertos/eod_2017_csv.zip'


def digest(content):
    return hashlib.sha256(content).hexdigest()


def read_json(path):
    path = Path(path)
    if path.exists():
        return json.loads(path.read_text(encoding='utf-8'))
    return json.loads(gzip.decompress(path.with_suffix(path.suffix + '.gz').read_bytes()))


def valid_coords(coords):
    return isinstance(coords, list) and len(coords) >= 2 and all(
        isinstance(point, list) and len(point) == 2
        and all(isinstance(v, (int, float)) and math.isfinite(v) for v in point)
        and 17.5 <= point[0] <= 21.5 and -101.5 <= point[1] <= -97
        for point in coords)


def static_routes():
    bundle = read_json(ROOT / 'data/trazados_estimados.json')
    routes = bundle.get('routes')
    if not isinstance(routes, list):
        raise ValueError('Catálogo de trazados inválido')
    seen = {(str(r['o']), str(r['d']), str(r['mode'])) for r in routes}
    cache_path = ROOT / 'data/cache_rutas_viales.json'
    cache = json.loads(cache_path.read_text(encoding='utf-8')) if cache_path.exists() else {}
    added = 0
    for key, route in sorted(cache.items()):
        if not isinstance(route, dict) or not valid_coords(route.get('coords')):
            raise ValueError('Caché vial inválida: ' + key)
        if key != str(route.get('o')) + '|' + str(route.get('d')) or route.get('o') == route.get('d'):
            raise ValueError('Clave vial incoherente: ' + key)
        # Ambos medios usan una alternativa por calles; esto no los identifica
        # como itinerarios comerciales ni como recorridos observados.
        for mode in ('02', '11'):
            identity = (str(route['o']), str(route['d']), mode)
            if identity not in seen:
                routes.append({**route, 'mode': mode, 'cached': True})
                seen.add(identity)
                added += 1
    bundle['publication'] = {'road_alternatives_included': added,
                             'note': 'Alternativas viales calculadas, no trayectorias observadas.'}
    return json.dumps(bundle, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def static_html():
    html = (ROOT / 'index.html').read_text(encoding='utf-8')
    html, count = re.subn(r'<html\b[^>]*>', '<html lang="es" data-routing="browser">', html, count=1)
    if count != 1:
        raise ValueError('Falta la etiqueta html')
    if 'src="vendor/fflate.min.js"' not in html:
        html = html.replace('<script src="app.js"', '<script src="vendor/fflate.min.js" defer></script><script src="app.js"', 1)
    html = html.replace('href="fuente/eod_2017_csv.zip" download', 'href="' + INEGI_ZIP + '" target="_blank" rel="noreferrer"')
    for name in ('rutas_estaciones', 'trazados_estimados'):
        html = html.replace('href="data/' + name + '.json"', 'href="data/' + name + '.json.gz"')
    html = html.replace('href="data/viajes_inegi.csv"', 'href="data/viajes_inegi.csv.gz"')
    html = html.replace('Descargar viajes derivados para análisis (CSV)', 'Descargar viajes derivados para análisis (CSV comprimido · .gz)')
    html = html.replace('href="data/viajes_inegi.csv"', 'href="data/viajes_inegi.csv.gz"').replace('Descargar viajes derivados para análisis (CSV)', 'Descargar viajes derivados para análisis (CSV comprimido)')
    return html


class References(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        for attr in ('src', 'href'):
            if attr in attrs:
                self.refs.append(attrs[attr])


def verify(folder):
    folder = Path(folder)
    if not (folder / MARKER).is_file():
        raise ValueError('No es una carpeta generada por este script')
    manifest = json.loads((folder / 'publicacion.json').read_text(encoding='utf-8'))
    for name, expected in manifest['sha256'].items():
        if digest((folder / name).read_bytes()) != expected:
            raise ValueError('Archivo cambiado desde la compilación: ' + name)
    parser = References()
    html = (folder / 'index.html').read_text(encoding='utf-8')
    parser.feed(html)
    for ref in parser.refs:
        parts = urlsplit(ref)
        if parts.scheme or parts.netloc or not parts.path:
            continue
        if parts.path.startswith('/') or '..' in Path(unquote(parts.path)).parts:
            raise ValueError('Referencia incompatible con subcarpetas: ' + ref)
        if not (folder / unquote(parts.path)).is_file():
            raise ValueError('Recurso inexistente: ' + ref)
    if 'data-routing="browser"' not in html or 'vendor/fflate.min.js' not in html:
        raise ValueError('Falta configuración estática')
    for name in JSONS:
        json.loads(gzip.decompress((folder / 'data' / (name + '.json.gz')).read_bytes()))
    data = json.loads(gzip.decompress((folder / 'data/agregados_inegi.json.gz').read_bytes()))
    counts = [data['queries'][day]['todos']['total']['n'] for day in ('1', '2')]
    if counts != [99096, 57368]:
        raise ValueError('Cambió inesperadamente el universo de viajes: ' + str(counts))
    with gzip.open(folder / 'data/viajes_inegi.csv.gz', 'rt', encoding='utf-8-sig', newline='') as stream:
        reader = csv.reader(stream)
        if not next(reader, None) or sum(1 for _ in reader) != sum(counts):
            raise ValueError('El CSV comprimido no contiene los 156,464 viajes previstos')
    prohibited = [p for p in folder.rglob('*') if p.is_file() and (
        p.stat().st_size >= 25 * 1024 * 1024 or p.suffix == '.zip' or p.name.startswith('.env'))]
    if prohibited:
        raise ValueError('Archivos no previstos en publicación: ' + str(prohibited))
    print(json.dumps({'verified': True, 'files': len(manifest['sha256']),
                      'sample_records': sum(counts), 'bytes': manifest['bytes']}, ensure_ascii=False))


def build():
    destination = ROOT / 'docs'
    if destination.exists() and not (destination / MARKER).is_file():
        raise SystemExit('docs/ ya existe y no fue generada por este script. Se conserva sin cambios.')
    staging = Path(tempfile.mkdtemp(prefix='.publicacion-', dir=ROOT))
    backup = None
    try:
        (staging / 'data').mkdir()
        for name in STATIC:
            shutil.copy2(ROOT / name, staging / name)
        (staging / 'index.html').write_text(static_html(), encoding='utf-8')
        shutil.copytree(ROOT / 'vendor', staging / 'vendor')
        for required in ('fflate.min.js', 'FFLATE-LICENSE.txt'):
            if not (staging / 'vendor' / required).is_file():
                raise ValueError('Falta vendor/' + required)
        for name in DATA:
            shutil.copy2(ROOT / 'data' / name, staging / 'data' / name)
        csv_path = ROOT / 'data/viajes_inegi.csv'
        csv_bytes = csv_path.read_bytes() if csv_path.exists() else gzip.decompress(csv_path.with_suffix('.csv.gz').read_bytes())
        (staging / 'data/viajes_inegi.csv.gz').write_bytes(gzip.compress(csv_bytes, compresslevel=9, mtime=0))
        (staging / 'data/viajes_inegi.csv.gz').write_bytes(gzip.compress((ROOT / 'data/viajes_inegi.csv').read_bytes(), compresslevel=9, mtime=0))
        for name in JSONS:
            raw = static_routes() if name == 'trazados_estimados' else gzip.decompress((ROOT / 'data' / (name + '.json.gz')).read_bytes())
            (staging / 'data' / (name + '.json.gz')).write_bytes(gzip.compress(raw, compresslevel=9, mtime=0))
        if (ROOT / 'ATRIBUCIONES.md').is_file():
            shutil.copy2(ROOT / 'ATRIBUCIONES.md', staging / 'ATRIBUCIONES.md')
        (staging / '.nojekyll').touch()
        (staging / MARKER).write_text('Generado por publicar_github.py. No editar a mano.\n', encoding='utf-8')
        files = {p.relative_to(staging).as_posix(): digest(p.read_bytes()) for p in sorted(staging.rglob('*')) if p.is_file()}
        info = {'generator': 'publicar_github.py', 'records': 156464,
                'counts': {'weekday': 99096, 'saturday': 57368},
                'sha256': files,
                'bytes': sum(p.stat().st_size for p in staging.rglob('*') if p.is_file())}
        (staging / 'publicacion.json').write_text(json.dumps(info, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        verify(staging)
        if destination.exists():
            backup = ROOT / ('respaldo_docs_' + time.strftime('%Y%m%d_%H%M%S'))
            if backup.exists():
                raise ValueError('Ya existe el respaldo de esta compilación; espera un segundo y repite.')
            destination.rename(backup)
        try:
            staging.rename(destination)
        except BaseException:
            if backup:
                backup.rename(destination)
            raise
        print('Publicación estática preparada en docs/. Los originales se conservan.')
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def restore():
    """Recupera sólo archivos ausentes al clonar el repositorio; nunca sobrescribe."""
    source, destination = ROOT / 'docs/data', ROOT / 'data'
    destination.mkdir(exist_ok=True)
    for path in source.iterdir():
        target = destination / path.name
        if not target.exists():
            shutil.copy2(path, target)
        if path.name.endswith(('.json.gz', '.csv.gz')):
            plain = destination / path.name[:-3]
            if not plain.exists():
                plain.write_bytes(gzip.decompress(path.read_bytes()))
    print('Datos locales recuperados; los archivos existentes no se modificaron.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument('--verificar', action='store_true')
    choice.add_argument('--restaurar-datos', action='store_true')
    args = parser.parse_args()
    if args.verificar:
        verify(ROOT / 'docs')
    elif args.restaurar_datos:
        restore()
    else:
        build()

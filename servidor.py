"""Prueba1: servidor local y caché de alternativas viales entre distritos.

No geocodifica personas. OSRM recibe únicamente puntos públicos de referencia
de los distritos. Su perfil automóvil no identifica rutas de transporte público.
"""
from __future__ import annotations
import argparse
import json
import math
import os
from pathlib import Path
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
CACHE_PATH = ROOT / 'data/cache_rutas_viales.json'
OSRM = 'https://router.project-osrm.org/route/v1/driving/'
cache_lock = threading.Lock()
network_lock = threading.Lock()
last_request = 0.0


def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


def validate_coordinates(coords):
    return isinstance(coords, list) and len(coords) >= 2 and all(
        isinstance(point, list) and len(point) == 2
        and all(isinstance(x, (int, float)) and math.isfinite(x) for x in point)
        and 17.5 <= point[0] <= 21.5 and -101.5 <= point[1] <= -97.0
        for point in coords)


def road_route(origin, destination, mode, zones, cache):
    """Obtiene una alternativa por calles; no le atribuye la ruta a la encuesta."""
    if mode not in ('02', '11') or origin == destination or origin not in zones or destination not in zones:
        raise ValueError('Sólo se estiman alternativas viales de autobús o Colectivo/Micro entre distritos distintos.')
    key = origin + '|' + destination
    with cache_lock:
        saved = cache.get(key)
    if saved and validate_coordinates(saved.get('coords')):
        return {**saved, 'mode': mode, 'cached': True}
    # Serializar y espaciar peticiones evita una ráfaga al cargar el mapa.
    with network_lock:
        with cache_lock:
            saved = cache.get(key)
        if saved and validate_coordinates(saved.get('coords')):
            return {**saved, 'mode': mode, 'cached': True}
        global last_request
        time.sleep(max(0.0, 1.05 - (time.monotonic() - last_request)))
        a, b = zones[origin], zones[destination]
        locations = f"{a['lon']:.6f},{a['lat']:.6f};{b['lon']:.6f},{b['lat']:.6f}"
        url = OSRM + locations + '?overview=full&geometries=geojson&steps=false&alternatives=false'
        try:
            request = Request(url, headers={'User-Agent': 'Prueba1-EOD2017-academic-local/1.0'})
            with urlopen(request, timeout=18) as response:
                payload = json.load(response)
        finally:
            last_request = time.monotonic()
        if payload.get('code') != 'Ok' or not payload.get('routes'):
            raise RuntimeError('El servicio no encontró una alternativa por calles.')
        candidate = payload['routes'][0]
        coords = [[round(lat, 6), round(lon, 6)] for lon, lat in candidate['geometry']['coordinates']]
        if not validate_coordinates(coords):
            raise RuntimeError('El servicio devolvió una geometría inválida o fuera del área de estudio.')
        waypoints = payload.get('waypoints', [])
        snap_distances = [round(float(w.get('distance', 0)), 1) for w in waypoints]
        if any(distance > 3000 for distance in snap_distances):
            raise RuntimeError('La red vial quedó demasiado lejos del punto distrital; no se dibuja una ruta.')
        route = {'o': origin, 'd': destination, 'mode': mode, 'coords': coords,
                 'method': 'Alternativa vial calculada con OSRM',
                 'source': 'https://project-osrm.org/', 'confidence': 'estimada',
                 'evidence': 'district_points', 'distance_m': round(candidate['distance']),
                 'snap_distances_m': snap_distances,
                 'note': 'Recorrido posible por calles entre puntos representativos de los distritos. '
                         'Perfil automóvil sobre OpenStreetMap: no confirma la ruta de una combi '
                         'o un autobús, sus paradas, carriles reservados ni el itinerario de las personas encuestadas. '
                         'El tiempo mostrado procede de la encuesta, no del enrutador.',
                 'generated_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
        with cache_lock:
            cache[key] = route
            CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
            tmp = CACHE_PATH.with_suffix('.json.tmp')
            tmp.write_text(json.dumps(cache, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
            os.replace(tmp, CACHE_PATH)
        return {**route, 'cached': False}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def json_reply(self, payload, status=200):
        data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parts = urlsplit(self.path)
        if parts.path != '/api/ruta':
            return super().do_GET()
        params = parse_qs(parts.query)
        if any(len(params.get(field, [])) != 1 for field in ('o', 'd', 'mode')):
            return self.json_reply({'route': None, 'error': 'Faltan parámetros o están duplicados.'}, 400)
        try:
            route = road_route(params['o'][0], params['d'][0], params['mode'][0], self.server.zones, self.server.route_cache)
        except ValueError as error:
            return self.json_reply({'route': None, 'error': str(error)}, 400)
        except Exception:
            return self.json_reply({'route': None, 'error': 'No se pudo obtener un trazado vial. Se conservan los datos de la encuesta y los puntos de referencia.'})
        return self.json_reply({'route': route})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8791)
    args = parser.parse_args()
    data = read_json(ROOT / 'data/agregados_inegi.json', {})
    zones = {str(z['id']): z for z in data.get('zones', [])}
    if len(zones) != 194:
        raise SystemExit('Primero ejecuta python3 preparar_inegi.py; faltan los 194 distritos.')
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    server.daemon_threads = True
    server.zones = zones
    server.route_cache = read_json(CACHE_PATH, {})
    print(f'Prueba1: http://127.0.0.1:{args.port}/ · rutas viales con caché local', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()

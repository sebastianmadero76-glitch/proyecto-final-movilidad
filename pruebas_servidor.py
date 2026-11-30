"""Regresiones del enrutamiento: caché, límites y errores sin rutas falsas."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import servidor


class RoutingTests(unittest.TestCase):
    zones = {'001': {'lat': 19.4334, 'lon': -99.1375},
             '002': {'lat': 19.4010, 'lon': -99.1644}}

    def test_invalid_input_never_calls_service(self):
        with patch.object(servidor, 'urlopen') as request:
            for o, d, mode in [('001', '001', '02'), ('../x', '002', '02'), ('001', '002', '05')]:
                with self.assertRaises(ValueError):
                    servidor.road_route(o, d, mode, self.zones, {})
            request.assert_not_called()

    def test_cache_reused_across_road_modes_without_new_request(self):
        payload = {'code': 'Ok', 'routes': [{'distance': 1000,
                   'geometry': {'coordinates': [[-99.1375, 19.4334], [-99.14, 19.42], [-99.1644, 19.401]]}}],
                   'waypoints': [{'distance': 2}, {'distance': 4}]}
        cache = {}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'routes.json'
            with patch.object(servidor, 'CACHE_PATH', path), patch.object(servidor.time, 'sleep'), \
                 patch.object(servidor, 'urlopen', return_value=io.BytesIO(json.dumps(payload).encode())) as request:
                first = servidor.road_route('001', '002', '02', self.zones, cache)
                second = servidor.road_route('001', '002', '11', self.zones, cache)
            self.assertEqual(request.call_count, 1)
            self.assertFalse(first['cached'])
            self.assertTrue(second['cached'])
            self.assertEqual(second['mode'], '11')
            self.assertEqual(first['coords'][0], [19.4334, -99.1375])
            self.assertEqual(json.loads(path.read_text())['001|002']['coords'], first['coords'])

    def test_two_point_osrm_linestring_is_valid_and_cached(self):
        payload = {'code': 'Ok', 'routes': [{'distance': 1000,
                   'geometry': {'type': 'LineString', 'coordinates':
                                [[-99.1375, 19.4334], [-99.1644, 19.401]]}}],
                   'waypoints': [{'distance': 0}, {'distance': 0}]}
        cache = {}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'routes.json'
            with patch.object(servidor, 'CACHE_PATH', path), patch.object(servidor.time, 'sleep'), \
                 patch.object(servidor, 'urlopen', return_value=io.BytesIO(json.dumps(payload).encode())) as request:
                first = servidor.road_route('001', '002', '02', self.zones, cache)
                second = servidor.road_route('001', '002', '11', self.zones, cache)
            self.assertEqual(first['coords'], [[19.4334, -99.1375], [19.401, -99.1644]])
            self.assertFalse(first['cached'])
            self.assertTrue(second['cached'])
            self.assertEqual(second['mode'], '11')
            self.assertEqual(request.call_count, 1)
            self.assertEqual(json.loads(path.read_text())['001|002']['coords'], first['coords'])

    def test_no_route_never_creates_a_fake_line(self):
        with patch.object(servidor.time, 'sleep'), \
             patch.object(servidor, 'urlopen', return_value=io.BytesIO(b'{"code":"NoRoute","routes":[]}')):
            cache = {}
            with self.assertRaises(RuntimeError):
                servidor.road_route('001', '002', '02', self.zones, cache)
            self.assertEqual(cache, {})

    def test_geometry_rejects_missing_nonfinite_and_outside_area(self):
        for coords in [None, [], [[19, -99]], [[19, -99], [float('nan'), -99], [19.1, -99]],
                       [[0, 0], [1, 1], [2, 2]]]:
            self.assertFalse(servidor.validate_coordinates(coords))
        self.assertTrue(servidor.validate_coordinates([[19, -99], [19.1, -99], [19.2, -99.1]]))


if __name__ == '__main__':
    unittest.main(verbosity=2)

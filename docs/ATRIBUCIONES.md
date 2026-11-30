# Fuentes, bibliotecas y condiciones de uso

## Datos

**INEGI.** Encuesta Origen Destino en Hogares de la Zona Metropolitana del Valle de México 2017. Fuente: sitio del INEGI en Internet, [www.inegi.org.mx](https://www.inegi.org.mx/programas/eod/2017/default.html). Los agregados y CSV son transformaciones de los microdatos públicos; se conservan su procedencia, reglas de selección y huellas en `docs/data/auditoria_inegi.json` y `docs/data/fuentes_inegi.json`. Uso sujeto a los [Términos de Libre Uso de la Información del INEGI](https://www.inegi.org.mx/contenidos/inegi/doc/terminos_info.pdf). No se atribuyen estas transformaciones al INEGI ni se implica su aprobación.

**GIITRAL, Instituto de Ingeniería, UNAM.** Distritos del Estudio Origen-Destino de la ZMVM 2017. [Página de origen y recomendaciones](http://giitral.iingen.unam.mx/Estudios/EOD-Hogares-01.html). Los polígonos se transformaron a WGS84 y simplificaron; los puntos son referencias interiores, no sitios de entrevistas. No se observó una licencia específica en la página consultada; esta atribución no concede derechos adicionales sobre la cartografía de la UNAM.

**SGIRPC, Atlas de Riesgos CDMX.** [Movilidad Integrada CDMX](https://serviciosatlas.sgirpc.cdmx.gob.mx/arcgis/rest/services/AtlasCapasPublicas/Movilidad_Integrada_CDMX/MapServer). Las líneas y estaciones sirven para calcular trazados de referencia, no para certificar rutas individuales ni operación histórica. Se conserva la procedencia en los catálogos generados. No se concede una licencia distinta de las condiciones de su fuente.

**OpenStreetMap y OSRM.** Las alternativas por calles se calculan sobre datos de [OpenStreetMap](https://www.openstreetmap.org/copyright), disponibles bajo ODbL, mediante [OSRM](https://project-osrm.org/). Las geometrías no confirman rutas de transporte público. El servicio público de demostración puede estar temporalmente indisponible. Únicamente se envían coordenadas de referencia de distritos, sin identificadores individuales.

## Cartografía de fondo

OpenFreeMap, OpenMapTiles y OpenStreetMap, con sus atribuciones enlazadas en el mapa. Las vistas de Esri conservan los créditos de sus proveedores. Los mapas de fondo se solicitan a sus servidores; no se redistribuyen teselas ni imágenes dentro de este repositorio.

## Bibliotecas locales

- **Leaflet 1.9.4:** BSD 2-Clause; texto en `vendor/Leaflet-LICENSE.txt`.
- **MapLibre GL JS 5.6.1:** BSD 3-Clause; [licencia original](https://github.com/maplibre/maplibre-gl-js/blob/v5.6.1/LICENSE.txt). Se conserva su encabezado y la licencia incluida en `vendor/`.
- **Adaptador MapLibre GL / Leaflet:** [maplibre-gl-leaflet](https://github.com/maplibre/maplibre-gl-leaflet), conservar su licencia original incluida en `vendor/`.
- **fflate 0.8.2:** MIT, copyright Arjun Barrett; texto en `vendor/FFLATE-LICENSE.txt`. Distribución UMD obtenida del registro oficial npm.

Los derechos y licencias de los recursos de terceros permanecen con sus titulares. No se aplica una licencia general al conjunto que sustituya las condiciones de esas fuentes.

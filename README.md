# A dónde vamos · Valle de México

**[Abrir el mapa interactivo](https://sebastianmadero76-glitch.github.io/proyecto-final-movilidad/)** · [Ver el código](https://github.com/sebastianmadero76-glitch/proyecto-final-movilidad)

Mapa interactivo y narrativa de datos sobre los viajes declarados en la **Encuesta Origen Destino en Hogares de la ZMVM 2017 (INEGI)**.

La pregunta central es: **¿a qué hora duran más los viajes y cómo cambia lo observado entre conexiones y transportes?** El sitio permite elegir tipo de día, hora de salida, medio de transporte y origen-destino; compara las conexiones con más registros y las de mayor duración típica.

## Alcance

- **156,464 viajes de la muestra:** 99,096 entre semana y 57,368 de sábado. Los dos tipos de día se muestran por separado.
- Incluye viajes con Colectivo/Micro, Metro o Metrobús/Mexibús. Cada viaje se cuenta una vez en la selección conjunta; los medios individuales se solapan y no se suman.
- No aplica factores de expansión. Las cifras no representan la afluencia total, ocupación de vehículos ni personas únicas.
- Se excluyen los viajes dentro del mismo distrito: el dato disponible no permite localizar sus extremos internos.
- Duración típica = mediana de los tiempos individuales válidos, con al menos 20 observaciones. Los tiempos acumulados no equivalen a tiempo perdido o recuperable.

## Abrir el sitio

La versión para GitHub Pages está en **`docs/`**. Se puede abrir en un servidor estático sin instalar paquetes:

```sh
python3 -m http.server 8792 --bind 127.0.0.1
```

Visita `http://127.0.0.1:8792/docs/`. Se necesita internet para la cartografía y para calcular alternativas viales que no estén incluidas. No abras `index.html` mediante `file://`: los navegadores bloquean la carga local de datos.

La carpeta `docs/` incluye datos comprimidos y una copia de las bibliotecas necesarias. Usa descompresión nativa cuando está disponible y fflate como respaldo. Los enlaces y recursos son relativos para funcionar también bajo el nombre de un repositorio de GitHub Pages. La descarga de los 156,464 viajes derivados se ofrece como **CSV comprimido (`.csv.gz`)**; descomprímelo antes de abrirlo en una hoja de cálculo. La descarga de las conexiones de la selección sigue generando un CSV normal desde la página.

## Qué significan las rutas

Los puntos representan distritos de la encuesta, no domicilios ni coordenadas de personas. Los pares de estaciones declarados se enlazan con cartografía pública de transporte para calcular caminos de referencia. Esa red fue consultada en 2026 y puede diferir de la que operaba en 2017.

Cuando no existe un trazado ferroviario apropiado, algunas conexiones usan alternativas entre estaciones próximas. Para Colectivo/Micro y BRT sin trazado de estaciones, OSRM calcula una alternativa por calles con **perfil automóvil**. No confirma rutas comerciales, paradas, carriles reservados ni el itinerario seguido por la persona encuestada. Si el cálculo falla, se conservan los puntos de origen y destino sin inventar una línea recta. Los tiempos siempre proceden de la encuesta.

El color distingue transportes y la intensidad representa registros por conexión y medio. No representa pasajeros sobre cada calle.

## Trabajar en VS Code

Para recuperar los JSON grandes que se omiten del historial de Git:

```sh
python3 publicar_github.py --restaurar-datos
python3 servidor.py --port 8791
```

Abre `http://127.0.0.1:8791/`. El servidor se limita a esta computadora y guarda alternativas OSRM en una caché local. La recuperación no sobrescribe datos existentes.

Para reconstruir la copia estática después de modificar el código:

```sh
python3 publicar_github.py
python3 publicar_github.py --verificar
```

El constructor copia sólo los recursos públicos previstos, incorpora alternativas viales de la caché y verifica los enlaces locales, archivos comprimidos, las 156,464 filas del CSV y huellas SHA-256. Si `docs/` ya existe y fue generada por el script, la conserva como respaldo antes de reemplazarla. No publica respaldos ni archivos personales. La recuperación local descomprime tanto los JSON como el CSV y conserva los archivos que ya existan.

## Verificación

Revisión del 30 de noviembre de 2026: 23 pruebas de Python y 20 comprobaciones de publicación aprobadas, además de regresiones de rutas, 192 combinaciones de día/hora/transporte y pruebas de foco y actualización asíncrona. Los conteos se conciliaron con los datos derivados; no se aplican factores de expansión.

```sh
python3 -m unittest -v pruebas_inegi pruebas_trazados_estaciones pruebas_servidor
node verificar_rutas_frontend.js
node verificar_vista_conjunta.js
node verificar_interacciones.cjs
node pruebas_publicacion.cjs
python3 publicar_github.py --verificar
```

Algunas pruebas de reproducción requieren descargar el ZIP original a `fuente/eod_2017_csv.zip`. Su enlace y huella están en la auditoría y en las fuentes. Los scripts `preparar_inegi.py`, `preparar_geografia_eod2017.py`, `extraer_estaciones_inegi.py` y `preparar_trazados_*.py` documentan la preparación; reconstruir la red requiere `networkx`, `shapely` y `pyproj` además de las capas de origen indicadas en `FUENTES_TRAZADOS_PRUEBA1.txt`.

## GitHub Pages

El flujo de `.github/workflows/pages.yml` publica únicamente `docs/` al hacer push a `main` o al ejecutarlo manualmente. En **Settings → Pages → Build and deployment**, el origen debe ser **GitHub Actions**. El repositorio contiene código; el enlace de Pages abre la experiencia interactiva.

## Fuentes y atribución

- [INEGI EOD 2017](https://www.inegi.org.mx/programas/eod/2017/default.html), microdatos públicos originales.
- [GIITRAL, Instituto de Ingeniería, UNAM](http://giitral.iingen.unam.mx/Estudios/EOD-Hogares-01.html), distritos geográficos.
- [Atlas de Riesgos CDMX / SGIRPC](https://serviciosatlas.sgirpc.cdmx.gob.mx/arcgis/rest/services/AtlasCapasPublicas/Movilidad_Integrada_CDMX/MapServer), estaciones y líneas de referencia.
- OpenStreetMap / OSRM, OpenFreeMap y Esri, según las atribuciones visibles en el mapa.

Consulta [ATRIBUCIONES.md](ATRIBUCIONES.md). Este proyecto académico es una elaboración derivada; no es un producto oficial ni cuenta con respaldo institucional de las fuentes.

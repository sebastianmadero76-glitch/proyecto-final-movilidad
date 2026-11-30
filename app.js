/* A dónde vamos · Prueba1. Observaciones reales de INEGI EOD 2017. */
'use strict';
(async () => {
  const $=id=>document.getElementById(id);
  const fail=error=>{const message='No se pudo cargar la entrega: '+(error?.message||String(error));for(const id of ['health','mapStatus','chartCaption'])if($(id))$(id).textContent=message;console.error(error);};
  window.addEventListener('error',event=>fail(event.error||event.message));
  window.addEventListener('unhandledrejection',event=>fail(event.reason));
  try {
    if(!window.L)throw Error('Falta Leaflet. Comprueba la carpeta vendor.');
    const fetchJSON=async path=>{
      const compressed=['agregados_inegi.json','rutas_estaciones.json','trazados_estimados.json'].some(name=>path.endsWith(name));
      if(compressed && ('DecompressionStream' in window || window.fflate?.gunzipSync)){
        try{
          const packed=await fetch(path+'.gz',{cache:'no-store'});
          if(packed.ok){
            if('DecompressionStream' in window)return await new Response(packed.body.pipeThrough(new DecompressionStream('gzip'))).json();
            const bytes=window.fflate.gunzipSync(new Uint8Array(await packed.arrayBuffer()));
            return JSON.parse(window.fflate.strFromU8(bytes));
          }
        }catch(error){console.info('Se intentará la copia JSON sin comprimir.');}
      }
      const response=await fetch(path,{cache:'no-store'});if(!response.ok)throw Error(path+' respondió '+response.status);return response.json();
    };
    const [data,geography,routeBundle,stationBundle]=await Promise.all([fetchJSON('data/agregados_inegi.json'),fetchJSON('data/distritos.geojson'),fetchJSON('data/trazados_estimados.json'),fetchJSON('data/rutas_estaciones.json')]);
    const esc=value=>String(value??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
    const format=new Intl.NumberFormat('es-MX',{maximumFractionDigits:0});
    const decimal=new Intl.NumberFormat('es-MX',{maximumFractionDigits:1});
    const fmt=value=>format.format(value);
    const dec=value=>decimal.format(value);
    const pad=value=>String(value).padStart(2,'0');
    const band=hour=>pad(hour)+'–'+pad(hour+1)+' h';
    const clock=minute=>pad(Math.floor(minute/60)%24)+':'+pad(minute%60)+(minute>=1440?' (+1 día)':'');
    const smallFlow=5,smallDuration=20;
    const empty=()=>({n:0,viajes:0,duracion_n:0,viajes_duracion:0,mediana:null,horas:0,largos_pct:null});
    const median=stat=>stat&&stat.duracion_n>=smallDuration&&Number.isFinite(stat.mediana)?stat.mediana:null;
    const key=flow=>flow.o+'|'+flow.d;
    const zones=new Map((data.zones||[]).map(zone=>[String(zone.id),zone]));
    const filters=new Map((data.filters||[]).map(filter=>[String(filter.id),filter]));
    const days=new Map((data.days||[]).map(day=>[String(day.id),day]));
    if(zones.size!==(data.zones||[]).length||!zones.size||!data.queries||!geography.features)throw Error('El conjunto de datos tiene una estructura inválida.');
    for(const zone of zones.values())if(!Number.isFinite(zone.lat)||!Number.isFinite(zone.lon)||Math.abs(zone.lat)>90||Math.abs(zone.lon)>180)throw Error('Hay coordenadas inválidas de distrito.');
    for(const id of ['todos','02','05','11'])if(!filters.has(id))throw Error('Falta un filtro de transporte: '+id);
    const indices=new Map();let flowMax=1;let durationMax=1;let checkedFlows=0;
    const checkStat=stat=>{if(!stat||stat.viajes!==stat.n||stat.viajes_duracion!==stat.duracion_n||!Number.isInteger(stat.n)||stat.n<0||!Number.isInteger(stat.duracion_n)||stat.duracion_n<0||stat.duracion_n>stat.n||![stat.viajes,stat.viajes_duracion,stat.horas].every(value=>Number.isFinite(value)&&value>=0)||stat.viajes_duracion>stat.viajes)throw Error('Una estadística de INEGI es incompatible.');if(stat.mediana!==null&&(!Number.isFinite(stat.mediana)||stat.mediana<=0||stat.duracion_n<smallDuration))throw Error('Mediana publicada con muestra insuficiente.');};
    for(const day of ['1','2'])for(const filter of filters.keys()){
      const query=data.queries[day]?.[filter];if(!query||query.hours?.length!==24||!Array.isArray(query.flows)||!query.routeTotals)throw Error('Falta un día, horario o transporte.');
      checkStat(query.total);const hours=Array.from({length:24},()=>[]),routes=new Map();
      query.hours.forEach((stat,hour)=>{checkStat(stat);if(stat.h!==hour)throw Error('Horas desordenadas.');});
      const seen=new Set();for(const flow of query.flows){checkStat(flow);if(!Number.isInteger(flow.h)||flow.h<0||flow.h>23||flow.o===flow.d||!zones.has(String(flow.o))||!zones.has(String(flow.d)))throw Error('Conexión con referencias inválidas.');const id=flow.h+'|'+key(flow);if(seen.has(id))throw Error('Conexión duplicada.');seen.add(id);hours[flow.h].push(flow);if(!routes.has(key(flow)))routes.set(key(flow),Array(24).fill(null));routes.get(key(flow))[flow.h]=flow;flowMax=Math.max(flowMax,flow.viajes);if(median(flow)!==null)durationMax=Math.max(durationMax,flow.mediana);checkedFlows++;}
      if(query.hours.reduce((sum,stat)=>sum+stat.n,0)!==query.total.n||query.flows.reduce((sum,stat)=>sum+stat.n,0)!==query.total.n)throw Error('Los grupos no suman el total de observaciones.');
      indices.set(day+'|'+filter,{hours,routes});
    }
    const routeIndex=new Map(),routeRequests=new Map(),routeFailures=new Map();
    const routeLines=route=>Array.isArray(route?.segments)?route.segments.map(segment=>segment.coords):[route?.coords];
    const routePoints=route=>routeLines(route).flat();
    function validRoute(route){const lines=routeLines(route);return lines.length>0&&lines.every(line=>Array.isArray(line)&&line.length>=2&&line.every(point=>Array.isArray(point)&&point.length===2&&point.every(Number.isFinite)&&Math.abs(point[0])<=90&&Math.abs(point[1])<=180));}
    if(!routeBundle||!Array.isArray(routeBundle.routes)||!stationBundle||!stationBundle.routes||typeof stationBundle.routes!=='object')throw Error('Falta el catálogo de trazados de referencia.');
    for(const route of routeBundle.routes){
      route.o=String(route.o).padStart(3,'0');route.d=String(route.d).padStart(3,'0');route.mode=String(route.mode).padStart(2,'0');
      if(route.o===route.d||!zones.has(route.o)||!zones.has(route.d)||!['02','05','11'].includes(route.mode)||!validRoute(route))throw Error('Hay un trazado de referencia inválido.');
      const routeKey=route.o+'|'+route.d+'|'+route.mode;if(routeIndex.has(routeKey))throw Error('Hay trazados duplicados para una conexión y transporte.');routeIndex.set(routeKey,route);
    }
    for(const route of Object.values(stationBundle.routes))if(!validRoute(route))throw Error('Hay un trayecto entre estaciones inválido.');
    function flowModes(flow){if(flow?._mode)return[flow._mode];if(state.filter!=='todos')return[state.filter];const counts=flow.modes_counts||flow.mode_counts||{};return ['02','05','11'].filter(mode=>Number(counts[mode])>0).sort((a,b)=>counts[b]-counts[a]||a.localeCompare(b));}
    function routeFor(flow){
      if(!flow||!flow.o||!flow.d)return null;
      const pairs=Array.isArray(flow.station_pairs)?flow.station_pairs:[];
      const mode=flowModes(flow)[0];if(!mode)return null;
      const candidates=pairs.filter(pair=>String(pair.mode).padStart(2,'0')===mode).sort((a,b)=>b.n-a.n||String(a.from).localeCompare(String(b.from))||String(a.to).localeCompare(String(b.to)));
      for(const pair of candidates){const route=stationBundle.routes[mode+'|'+String(pair.from).slice(-3).padStart(3,'0')+'|'+String(pair.to).slice(-3).padStart(3,'0')];if(route)return {...route,o:flow.o,d:flow.d,mode,reported_n:pair.n,evidence:'reported_stations'};}
      const districtRoute=routeIndex.get(key(flow)+'|'+mode);if(districtRoute)return districtRoute;
      return null;
    }
    let refreshScheduled=false;const refreshedRoutes=new Set();
    function routeFocus(){
      const active=document.activeElement;
      if(active?.matches('.flow-od-path'))return {area:'map',route:active.dataset.route,mode:active.dataset.mode};
      if(!$('detail').contains(active))return null;
      const mode=active.closest('.transport-route-detail')?.dataset.mode;
      const group=active.closest('.journey-example')?'journey':mode?'transport':'detail';
      const kind=active.matches('[data-example]')?'example':active.matches('summary')?'summary':active.matches('a[href]')?'link':active.matches('h3')?'heading':null;
      return kind?{area:'detail',group,mode,kind,href:active.getAttribute('href')}:null;
    }
    function restoreRouteFocus(focus){
      if(!focus)return;
      let target;
      if(focus.area==='map')target=[...$('map').querySelectorAll('.flow-od-path')].find(element=>element.dataset.route===focus.route&&element.dataset.mode===focus.mode);
      else{
        const scope=focus.group==='transport'?[...$('detail').querySelectorAll('.transport-route-detail')].find(element=>element.dataset.mode===focus.mode):focus.group==='journey'?$('detail').querySelector('.journey-example'):$('detail');
        if(!scope)return;
        target=focus.kind==='link'?[...scope.querySelectorAll('a[href]')].find(element=>element.getAttribute('href')===focus.href):scope.querySelector(focus.kind==='example'?'[data-example]':focus.kind==='heading'?'h3':'summary');
      }
      if(target){if(focus.kind==='heading')target.tabIndex=-1;target.focus({preventScroll:true});}
    }
    function refreshRouteView(id){
      refreshedRoutes.add(id);if(refreshScheduled)return;refreshScheduled=true;
      requestAnimationFrame(()=>{
        refreshScheduled=false;const relevant=mapFlows().some(flow=>refreshedRoutes.has(key(flow)+'|'+flow._mode));refreshedRoutes.clear();
        if(!relevant)return;
        const focus=routeFocus();renderMap();detail();restoreRouteFocus(focus);
      });
    }
    // GitHub Pages no ejecuta Python. La publicación incluye trazados ya calculados;
    // las alternativas faltantes consultan OSRM con puntos públicos de los distritos.
    // Las peticiones se serializan y comparten por OD; nunca se envían microdatos.
    let roadQueue=Promise.resolve(),roadLastRequest=0;
    const browserRoadRequests=new Map();
    function browserRoadRoute(flow,mode){
      const id=key(flow);let task=browserRoadRequests.get(id);
      if(!task){
        task=roadQueue.catch(()=>{}).then(async()=>{
          await new Promise(resolve=>setTimeout(resolve,Math.max(0,1050-(Date.now()-roadLastRequest))));
          const a=zones.get(String(flow.o)),b=zones.get(String(flow.d));
          if(!a||!b)throw Error('Referencias distritales no disponibles.');
          const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),18000);
          try{
            const positions=[a,b].map(zone=>zone.lon.toFixed(6)+','+zone.lat.toFixed(6)).join(';');
            const response=await fetch('https://router.project-osrm.org/route/v1/driving/'+positions+'?overview=full&geometries=geojson&steps=false&alternatives=false',{signal:controller.signal,credentials:'omit',referrerPolicy:'no-referrer'});
            if(!response.ok)throw Error('Servicio vial no disponible.');
            const payload=await response.json(),candidate=payload.routes?.[0];
            if(payload.code!=='Ok'||candidate?.geometry?.type!=='LineString'||!Array.isArray(candidate.geometry.coordinates)||!Number.isFinite(candidate.distance)||candidate.distance<0)throw Error('Respuesta vial inválida.');
            const coords=candidate.geometry.coordinates.map(point=>Array.isArray(point)&&point.length===2?[point[1],point[0]]:[]);
            const snap=Array.isArray(payload.waypoints)?payload.waypoints.map(point=>point.distance):[];
            if(snap.length!==2||snap.some(distance=>!Number.isFinite(distance)||distance<0||distance>3000)||coords.length<2||coords.some(point=>point.length!==2||!point.every(Number.isFinite)||point[0]<17.5||point[0]>21.5||point[1]<-101.5||point[1]>-97))throw Error('La ruta no cumple los límites del área de estudio.');
            return {o:String(flow.o),d:String(flow.d),coords,method:'Alternativa vial calculada con OSRM',source:'https://project-osrm.org/',confidence:'estimada',evidence:'district_points',distance_m:Math.round(candidate.distance),snap_distances_m:snap,note:'Recorrido posible por calles entre puntos representativos de los distritos. Perfil automóvil sobre OpenStreetMap: no confirma la ruta de una combi o un autobús, sus paradas, carriles reservados ni el itinerario de las personas encuestadas. El tiempo mostrado procede de la encuesta, no del enrutador.',generated_utc:new Date().toISOString()};
          }finally{clearTimeout(timer);roadLastRequest=Date.now();}
        });
        roadQueue=task;browserRoadRequests.set(id,task);
        task.catch(()=>{browserRoadRequests.delete(id);});
      }
      return task.then(route=>({...route,mode}));
    }
    function requestRoute(flow){
      const mode=flowModes(flow)[0];if(routeFor(flow)||!['02','11'].includes(mode))return;
      const id=key(flow)+'|'+mode;if(routeRequests.has(id)||(routeFailures.get(id)||0)>Date.now()||routeIndex.has(id))return;
      const task=(async()=>{try{let route;if(document.documentElement?.dataset?.routing==='browser'){route=await browserRoadRoute(flow,mode);}else{const parameters=new URLSearchParams({o:String(flow.o),d:String(flow.d),mode});const response=await fetch('api/ruta?'+parameters,{cache:'no-store'});if(!response.ok)throw Error('Servicio de rutas no disponible');route=(await response.json()).route;}if(!route||String(route.o)!==String(flow.o)||String(route.d)!==String(flow.d)||String(route.mode)!==mode||!validRoute(route))throw Error('Respuesta de trazado inválida');routeIndex.set(id,route);}catch(error){routeFailures.set(id,Date.now()+60000);console.info('No se obtuvo una ruta estimada para '+id+'. Se conservan únicamente sus zonas.');}finally{routeRequests.delete(id);refreshRouteView(id);}})();
      routeRequests.set(id,task);
    }
    function routeColor(flow){const route=routeFor(flow);return filters.get(flow?._mode||route?.mode||state.filter)?.color||color();}
    function sourceDescription(route){const source=route?.source;if(typeof source==='string')return source.includes('serviciosatlas.sgirpc.cdmx.gob.mx')?'Atlas de Riesgos CDMX · red de transporte':source.includes('project-osrm.org')?'OSRM · OpenStreetMap':source;return source?.name||source?.title||source?.institucion||'Consulta la procedencia del trazado';}
    function routeDescription(route){return route?(route.note||'Alternativa calculada entre referencias de los distritos; no confirma las calles utilizadas por cada persona.'):'Sin trazado disponible. Se muestran únicamente los distritos de origen y destino.';}
    function routeMeta(flow){
      const route=routeFor(flow);if(!route)return '<div class="route-evidence"><strong>'+(routeRequests.has(key(flow)+'|'+flowModes(flow)[0])?'Calculando una alternativa vial…':'Sin trazado disponible')+'</strong><p>Se muestran sólo los puntos de referencia de las zonas. No se inventa un recorrido.</p></div>';
      const source=route.source;const url=typeof source==='object'?source?.url:(/^https?:\/\//.test(source||'')?source:null);const sourceLabel=sourceDescription(route);
      const evidence=route.evidence==='reported_stations'?'Estaciones reportadas en '+fmt(route.reported_n)+' '+(route.reported_n===1?'registro de esta conexión':'registros de esta conexión')+'. Camino calculado sobre una red publicada; no confirma el itinerario de todos los viajes.':'Alternativa estimada entre referencias de las zonas; no confirma el itinerario de las personas encuestadas.';
      return '<div class="route-evidence"><strong>Ruta ilustrativa · '+esc(filters.get(route.mode)?.nombre||route.mode)+'</strong>'+(route.from_name&&route.to_name?'<p><b>'+esc(route.from_name)+' → '+esc(route.to_name)+'</b>'+(Array.isArray(route.lines)?'<br>'+esc(route.lines.join(' · ')):'')+'</p>':'')+'<p>'+esc(evidence)+'</p><p>'+esc(routeDescription(route))+'</p><p class="small muted">'+esc(route.evidence==='reported_stations'?'Camino calculado sobre una red publicada':route.evidence==='district_nearest_stations'?'Alternativa sobre la red de Metro':'Alternativa vial calculada')+(route.example_id?' · registro de referencia '+esc(route.example_id):'')+'</p><p class="small">Fuente: '+(url&&/^https?:\/\//.test(url)?'<a href="'+esc(url)+'" target="_blank" rel="noreferrer">'+esc(sourceLabel)+'</a>':esc(sourceLabel))+'</p><p class="small muted">Los viajes contados corresponden a la conexión entre zonas; no son un conteo sobre cada calle de este trazado.</p></div>';
    }
    // El mapa compara medios; los indicadores siguen usando la unión sin duplicar viajes.
    function mapFlows(){
      const modes=state.filter==='todos'?['02','05','11']:[state.filter];
      return modes.flatMap(mode=>{
        const rows=indices.get(state.day+'|'+mode).hours[state.hour];
        const selected=state.selection?rows.filter(flow=>key(flow)===state.selection):rows.filter(flow=>flow.n>=smallFlow).sort((a,b)=>b.n-a.n||key(a).localeCompare(key(b))).slice(0,state.filter==='todos'?3:10);
        return selected.map(flow=>({...flow,_mode:mode}));
      });
    }
    function selectedRouteMeta(){
      const rows=mapFlows();
      if(!rows.length)return '<p class="small muted">No hay registros de esta conexión en la hora elegida.</p>';
      if(state.filter!=='todos')return routeMeta(rows[0]);
      return '<p class="small muted">Transportes de esta conexión. Un mismo viaje puede aparecer en varios medios; el total superior lo cuenta una sola vez.</p>'+rows.map(flow=>'<details class="transport-route-detail" data-mode="'+esc(flow._mode)+'"><summary style="--transport-color:'+esc(filters.get(flow._mode).color)+'">'+esc(filters.get(flow._mode).nombre)+' · '+fmt(flow.n)+' viajes</summary>'+routeMeta(flow)+'</details>').join('');
    }
    const state={day:'1',filter:'todos',hour:7,metric:'count',selection:null,base:'topo',expandFlow:false,expandDuration:false,example:0,guided:false,scene:-1};
    const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
    const query=()=>data.queries[state.day][state.filter];
    const index=()=>indices.get(state.day+'|'+state.filter);
    const name=id=>zones.get(String(id))?.nombre||String(id);
    const pair=id=>{const [o,d]=id.split('|');return name(o)+' → '+name(d);};
    const currentFlows=()=>index().hours[state.hour];
    const chosen=()=>state.selection?(index().routes.get(state.selection)?.[state.hour]||empty()):query().hours[state.hour];
    const filterName=()=>filters.get(state.filter).nombre;
    const dayName=()=>days.get(state.day)?.nombre||(state.day==='1'?'Entre semana':'Sábado');
    const color=()=>filters.get(state.filter).color||'#6550a0';
    $('modes').innerHTML=[...filters.values()].map(filter=>'<button data-filter="'+esc(filter.id)+'" aria-pressed="'+(filter.id==='todos')+'"><span class="dot" style="--color:'+esc(filter.color)+'"></span>'+esc(filter.nombre)+'</button>').join('');
    $('hourPicker').innerHTML=Array.from({length:24},(_,hour)=>'<option value="'+hour+'">'+band(hour)+'</option>').join('');
    const homeBounds=L.latLngBounds([...zones.values()].map(zone=>[zone.lat,zone.lon])).pad(.08);
    const map=L.map('map',{zoomControl:false,scrollWheelZoom:true,wheelPxPerZoomLevel:100,minZoom:7,maxZoom:17});map.fitBounds(homeBounds,{animate:false});
    const baseUrl='https://services.arcgisonline.com/ArcGIS/rest/services/';
    const instruction='Rueda: zoom · Arrastra: mover el mapa';
    let activeBase=null,vectorLayer=null,vectorReady=false,vectorFailed=false,baseAttempt=0,baseTimer=null;
    function tiles(service,attribution,nativeZoom){const layer=L.tileLayer(baseUrl+service+'/MapServer/tile/{z}/{y}/{x}',{attribution,maxNativeZoom:nativeZoom,maxZoom:17});let failures=0,loaded=0;layer.on('loading',()=>{failures=0;loaded=0;});layer.on('tileload',()=>loaded++);layer.on('tileerror',()=>{failures++;if(activeBase===layer)$('mapStatus').textContent='Algunas imágenes no están disponibles. Prueba otra vista.';});layer.on('load',()=>{if(activeBase===layer)$('mapStatus').textContent=failures?(loaded?'Mapa parcial: algunas imágenes no están disponibles.':'No se pudieron cargar las imágenes. Comprueba internet o cambia de vista.'):instruction;});return layer;}
    const raster=tiles('World_Topo_Map','Esri | HERE, Garmin, USGS, © OpenStreetMap',19);
    const bases={topo:raster,relieve:tiles('World_Shaded_Relief','Esri | USGS SRTM, GTOPO30, NED',13),satelite:tiles('World_Imagery','Esri | Vantor, Earthstar Geographics, GIS User Community',19)};
    map.createPane('placeLabels');map.getPane('placeLabels').style.zIndex=350;map.getPane('placeLabels').style.pointerEvents='none';
    const placeLabels=L.tileLayer(baseUrl+'Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}',{pane:'placeLabels',attribution:'Esri, HERE, Garmin, © OpenStreetMap contributors',maxNativeZoom:19,maxZoom:17});
    function removeBase(layer){if(layer&&map.hasLayer(layer))map.removeLayer(layer);}
    function baseNote(){$('baseNote').textContent=state.base==='topo'?(vectorFailed?'Mapa de respaldo en imágenes; el vectorial no está disponible.':vectorReady?'Calles y nombres vectoriales, con definición al acercarte.':'Cargando calles y nombres…'):state.base==='satelite'?'Satélite con nombres de lugares. Los trazados son alternativas de referencia.':'Relieve como contexto del territorio.';$('map').dataset.baseReady=state.base==='topo'&&!vectorFailed?(vectorReady?'vector':'loading'):'raster';}
    function fallback(attempt){if(attempt!==baseAttempt||state.base!=='topo'||vectorFailed)return;clearTimeout(baseTimer);vectorFailed=true;vectorReady=false;removeBase(vectorLayer);activeBase=raster;activeBase.addTo(map);baseNote();}
    function setBase(kind){if(!bases[kind])return;const attempt=++baseAttempt;clearTimeout(baseTimer);removeBase(activeBase);removeBase(placeLabels);state.base=kind;activeBase=null;vectorReady=false;vectorFailed=false;$('mapStatus').textContent='Cargando mapa…';if(kind==='topo'){try{if(!window.maplibregl||!L.maplibreGL)throw Error('WebGL no disponible');const layer=L.maplibreGL({style:'https://tiles.openfreemap.org/styles/positron',interactive:false,attribution:'<a href="https://openfreemap.org/" target="_blank" rel="noreferrer">OpenFreeMap</a> · <a href="https://openmaptiles.org/" target="_blank" rel="noreferrer">© OpenMapTiles</a> · <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">© OpenStreetMap</a>'});vectorLayer=layer;const originalRemove=layer.onRemove;layer.onRemove=function(leafletMap){if(this.getMaplibreMap())originalRemove.call(this,leafletMap);else this.getContainer()?.remove();};layer.on('add',()=>{const gl=layer.getMaplibreMap();gl.once('load',()=>{if(attempt!==baseAttempt||vectorFailed)return;clearTimeout(baseTimer);vectorReady=true;baseNote();$('mapStatus').textContent=instruction;});gl.on('error',()=>{if(attempt!==baseAttempt)return;if(!vectorReady)fallback(attempt);else $('mapStatus').textContent='Parte del mapa vectorial no está disponible; puedes cambiar de vista.';});});activeBase=layer;layer.addTo(map);baseTimer=setTimeout(()=>{if(!vectorReady)fallback(attempt);},18000);}catch(error){fallback(attempt);}}else{activeBase=bases[kind];activeBase.addTo(map);}if(kind==='satelite')placeLabels.addTo(map);$('basemap').querySelectorAll('button').forEach(button=>button.setAttribute('aria-pressed',button.dataset.base===kind));baseNote();renderNodes();}
    const districtLayer=L.geoJSON(geography,{style:{color:'#6c7590',weight:1,opacity:.35,fillOpacity:.02},interactive:false});
    const selectedDistricts=L.layerGroup().addTo(map),flowsLayer=L.layerGroup().addTo(map),nodesLayer=L.layerGroup().addTo(map);
    L.control.scale({imperial:false,position:'bottomleft'}).addTo(map);
    new ResizeObserver(()=>map.invalidateSize({pan:false})).observe($('map'));
    function hideHover(){$('routeHover').hidden=true;}
    function flowLabel(flow){return (filters.get(flow._mode)?.nombre||filterName())+'; '+pair(key(flow))+'; '+fmt(flow.n)+' viajes encuestados';}
    function showHover(flow){const route=routeFor(flow);$('routeHover').innerHTML='<div class="hover-service" style="color:'+esc(routeColor(flow))+'">'+esc(filters.get(flow._mode||route?.mode)?.nombre||filterName())+' · '+band(state.hour)+'</div><div class="hover-route">'+esc(pair(key(flow)))+'</div><div class="hover-stats"><span><strong>'+fmt(flow.n)+'</strong><small>Viajes encuestados</small></span><span><strong>'+(median(flow)===null?'—':dec(flow.mediana)+' min')+'</strong><small>'+(median(flow)===null?'Muestra pequeña':'Duración típica')+'</small></span></div><p class="small muted" style="margin:8px 0 0">'+(route?'Ruta ilustrativa · toca para ver la fuente':'Sólo referencias de las zonas')+'</p>';$('routeHover').hidden=false;}
    function featureId(feature){const p=feature.properties||{};return String(p.id??p.codigo??p.cve??p.DTO??p.DISTRITO??'').padStart(3,'0');}
    function setFlows(visible){$('showFlows').checked=visible;for(const layer of [flowsLayer,nodesLayer,selectedDistricts])if(visible){if(!map.hasLayer(layer))layer.addTo(map);}else map.removeLayer(layer);hideHover();}
    function clearSelection(){const restore=document.activeElement===$('clearRoute');state.selection=null;state.example=0;hideHover();render();fitOverview();if(restore)$('modes').querySelector('[aria-pressed=true]')?.focus({preventScroll:true});}
    function fitOverview(){
      const points=mapFlows().flatMap(flow=>{const a=zones.get(flow.o),b=zones.get(flow.d),route=routeFor(flow);return [[a.lat,a.lon],[b.lat,b.lon],...(route?routePoints(route):[])];});
      map.fitBounds(points.length?L.latLngBounds(points):homeBounds,{padding:[28,28],maxZoom:12,animate:!reduced});
    }
    function fitSelection(){
      if(!state.selection)return;
      const [o,d]=state.selection.split('|'),a=zones.get(o),b=zones.get(d);
      const points=mapFlows().flatMap(flow=>{const route=routeFor(flow);return route?routePoints(route):[];});
      const bounds=L.latLngBounds([[a.lat,a.lon],[b.lat,b.lon]]);
      for(const point of points)bounds.extend(point);
      map.fitBounds(bounds,{padding:[40,40],maxZoom:14,animate:!reduced});
    }
    function select(flow){const fromOptions=['moreOptions','flowRanking','durationRanking'].some(id=>$(id).contains(document.activeElement));manual();state.selection=key(flow);state.example=0;setFlows(true);render();fitSelection();const heading=$('detail').querySelector('h3');heading.tabIndex=-1;heading.focus({preventScroll:true});if(fromOptions)document.querySelector('.workspace').scrollIntoView({behavior:reduced?'auto':'smooth',block:'start'});}
    function bind(layer,flow){layer.on('mouseover',()=>showHover(flow)).on('mouseout',hideHover).on('click',()=>select(flow));layer.on('add',()=>{const element=layer.getElement?.();if(!element)return;element.dataset.route=key(flow);element.dataset.mode=flow._mode; element.dataset.flow=String(flow.n);element.setAttribute('role','button');element.setAttribute('tabindex','0');element.setAttribute('aria-label',flowLabel(flow)+'. Seleccionar conexión');element.setAttribute('aria-describedby','routeHover');element.onfocus=()=>showHover(flow);element.onblur=hideHover;element.onkeydown=event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();select(flow);}if(event.key==='Escape')hideHover();};});}
    let shownFlows=[];
    function renderMap(){
      flowsLayer.clearLayers();selectedDistricts.clearLayers();
      const all=currentFlows(),eligible=all.filter(flow=>flow.n>=smallFlow).sort((a,b)=>b.n-a.n||key(a).localeCompare(key(b)));
      const selectedFlow=state.selection?all.find(flow=>key(flow)===state.selection):null;
      shownFlows=mapFlows();
      if(state.selection){const ids=new Set(state.selection.split('|'));for(const feature of geography.features)if(ids.has(featureId(feature)))L.geoJSON(feature,{style:{color:color(),weight:1.5,opacity:.8,fillOpacity:.09},interactive:false}).addTo(selectedDistricts);}
      let drawn=0;
      for(const flow of shownFlows){
        const route=routeFor(flow);if(!route){requestRoute(flow);continue;}drawn++;
        const opacity=state.selection?.95:(.13+.79*Math.pow(Math.min(flow.n/flowMax,1),.55)),coordinates=routeLines(route);
        L.polyline(coordinates,{color:'#fff',weight:5,opacity:opacity*.65,interactive:false}).addTo(flowsLayer);
        const layer=L.polyline(coordinates,{color:routeColor(flow),weight:2.5,opacity,lineCap:'round',className:'geo-route flow-od-path'});
        const hit=L.polyline(coordinates,{color:'#000',weight:14,opacity:0,className:'flow-hit'});
        hit.on('mouseover',()=>showHover(flow)).on('mouseout',hideHover).on('click',()=>select(flow));hit.addTo(flowsLayer);bind(layer,flow);layer.addTo(flowsLayer);
      }
      renderNodes();
      $('mapSelection').textContent=dayName()+' · '+band(state.hour)+(state.selection?' · conexión seleccionada':'');
      $('clearRoute').hidden=!state.selection;$('focusRoute').disabled=!state.selection;
      let summary;
      if(state.selection)summary=selectedFlow?('Sólo esta conexión: '+shownFlows.length+' transportes con registros; '+drawn+' con trazado. El total cuenta cada viaje una sola vez.'):'Sin registros de esta conexión en la hora elegida; sólo se conservan sus zonas de referencia.';
      else if(state.filter==='todos'){
        const counts=['02','05','11'].map(mode=>{const rows=shownFlows.filter(flow=>flow._mode===mode),ready=rows.filter(flow=>routeFor(flow)).length;return filters.get(mode).nombre+': '+(rows.length?ready+'/'+rows.length+' trazados':'sin conexiones con 5 o más registros');});
        summary='Hasta tres conexiones por transporte, no un ranking global. '+counts.join(' · ')+'.';
      }else summary=shownFlows.length+' conexiones con al menos '+smallFlow+' viajes encuestados; '+drawn+' con trazado de referencia.';
      summary+=' Intensidad: registros por transporte y conexión, no ocupación de vehículos.';
      const pending=shownFlows.filter(flow=>routeRequests.has(key(flow)+'|'+flow._mode)).length;
      if(pending)summary+=' Calculando '+pending+' alternativas viales…';
      $('routeSummary').textContent=$('showFlows').checked?summary:'Las conexiones están ocultas; actívalas en Mapa y opciones.';
      $('routePicker').innerHTML='<option value="">Conexiones de la selección</option>'+eligible.map(flow=>'<option value="'+esc(key(flow))+'">'+esc(pair(key(flow)))+' · '+fmt(flow.n)+' viajes encuestados</option>').join('');
      if(state.selection&&!eligible.some(flow=>key(flow)===state.selection))$('routePicker').insertAdjacentHTML('beforeend','<option value="'+esc(state.selection)+'">'+esc(pair(state.selection))+' · pocos registros en esta hora</option>');
      $('routePicker').value=state.selection||'';
    }
    function renderNodes(){
      nodesLayer.clearLayers();const ids=new Set(shownFlows.flatMap(flow=>[String(flow.o),String(flow.d)]));
      if(state.selection)for(const id of state.selection.split('|'))ids.add(id);
      for(const id of ids){const zone=zones.get(id),permanent=state.base==='satelite'||Boolean(state.selection);
        const marker=L.circleMarker([zone.lat,zone.lon],{radius:state.selection?4:3,color:'#304353',weight:1.5,fillColor:'#fff',fillOpacity:1,interactive:true}).addTo(nodesLayer);
        marker.bindTooltip(esc(zone.nombre),{permanent,direction:'auto',className:'district-label'});
        marker.bindPopup('<b>'+esc(zone.nombre)+'</b><p>Distrito '+esc(id)+' de la EOD 2017. Punto representativo, no domicilio ni extremo exacto del viaje.</p>');
      }
      if(state.selection){const marked=new Set();for(const flow of shownFlows){const route=routeFor(flow);if(route?.evidence!=='reported_stations')continue;
        for(const code of [route.from,route.to]){const id=route.mode+String(code).slice(-3).padStart(3,'0');if(marked.has(id))continue;marked.add(id);
          const station=stationBundle.stations?.[id];if(!station||!Number.isFinite(station.lat)||!Number.isFinite(station.lon))continue;
          const marker=L.circleMarker([station.lat,station.lon],{radius:4,color:filters.get(route.mode)?.color||color(),weight:2,fillColor:'#fff',fillOpacity:1}).addTo(nodesLayer);
          marker.bindTooltip(esc(station.name||station.nombre||id),{permanent:true,direction:'auto',className:'district-label'});
          marker.bindPopup('<b>'+esc(station.name||station.nombre||id)+'</b><p>Estación asociada al par reportado por '+fmt(route.reported_n)+' registros de esta conexión y transporte.</p>');
        }
      }}
    }
    function detail(){const stat=chosen();const med=median(stat);$('selectionLabel').textContent=state.selection?'ESTA CONEXIÓN Y HORA · EOD 2017':'ESTA HORA · EOD 2017';$('tripCount').textContent=fmt(stat.n);$('medianTime').textContent=med===null?'—':dec(med);$('sampleNote').textContent=fmt(stat.duracion_n)+' de '+fmt(stat.n)+' registros con duración válida. Conteos sin expansión a la población.';$('totalHours').textContent=dec(stat.horas)+' h';$('hoursNote').textContent='Suma de los tiempos de '+fmt(stat.duracion_n)+' viajes encuestados con duración válida. No es una estimación poblacional ni tiempo perdido.';document.querySelector('.insights').classList.toggle('has-route',Boolean(state.selection));
      if(!state.selection){delete $('detail').dataset.route;$('detail').innerHTML='<p class="eyebrow">SIGUE UNA CONEXIÓN</p><h3>Elige una línea del mapa.</h3><p>Compara su duración y cantidad de viajes. Cada punto representa un distrito.</p>'+(med===null?'<p class="sample-warning">Menos de '+smallDuration+' duraciones válidas: no se publica mediana en esta hora.</p>':'');return;}
      const examples=stat.ejemplos||[];const example=examples.length?examples[state.example%examples.length]:null;const sameConnection=$('detail').dataset.route===state.selection;const preserveOpen=sameConnection&&Boolean($('detail').querySelector('details.journey-example')?.open);const openModes=sameConnection?[...$('detail').querySelectorAll('.transport-route-detail[open] summary')].map(el=>el.parentElement.dataset.mode):[];const restoreExampleFocus=document.activeElement?.matches('[data-example]');$('detail').dataset.route=state.selection;
      let html='<p class="eyebrow">CONEXIÓN SELECCIONADA</p><h3>'+esc(pair(state.selection))+'</h3><p class="small muted">'+esc(filterName())+' · '+dayName()+' · '+band(state.hour)+'</p><dl class="detail-metrics"><div><dt>Observaciones</dt><dd>'+fmt(stat.n)+'</dd></div><div><dt>90 min o más</dt><dd>'+(stat.largos_pct===null?'—':dec(stat.largos_pct)+'%')+'</dd></div></dl>';
      if(med===null)html+='<p class="sample-warning">'+(stat.n?'La muestra de duración es pequeña.':'No hay observaciones de esta conexión en la hora elegida.')+' La mediana y el porcentaje requieren '+smallDuration+' tiempos válidos.</p>';
      html+=selectedRouteMeta()+'<p class="small muted">Son viajes entre las mismas zonas bajo este filtro; pueden seguir itinerarios diferentes.</p>';
      if(example){const media=Array.isArray(example.medios)?example.medios.join(' · '):String(example.medios||'');html+='<details class="journey-example" '+(preserveOpen?'open':'')+'><summary>Explorar un registro de la encuesta</summary><section class="example-card"><p class="eyebrow">REGISTRO REAL · ANONIMIZADO</p><div class="example-head"><strong>'+dec(example.minutos)+' <small>min</small></strong><span class="sample-id">duración individual<br>ID '+esc(example.id)+'</span></div><dl class="journey-times"><div><dt>Salida declarada</dt><dd>'+clock(example.salida)+'</dd></div><div><dt>Llegada calculada</dt><dd>'+clock(example.salida+example.minutos)+'</dd></div></dl><p class="small">'+esc(media)+'</p><p class="small">'+esc(example.motivo||'Motivo no especificado')+(example.etapas!==null&&example.etapas!==undefined?' · '+fmt(example.etapas)+' etapas declaradas':'')+'</p>'+(example.edad_etiqueta||example.sexo?'<p class="small muted">'+esc([example.edad_etiqueta,example.sexo].filter(Boolean).join(' · '))+'</p>':'')+'<button class="map-tool" data-example="next" '+(examples.length<2?'disabled':'')+'>Ver otro registro</button><p class="small muted">Ejemplo descriptivo del grupo; no representa a todas las personas ni cambia sus indicadores. Las etapas incluyen caminar y no equivalen automáticamente a transbordos de línea.</p></section></details>';}
      $('detail').innerHTML=html;for(const item of $('detail').querySelectorAll('.transport-route-detail'))if(openModes.includes(item.dataset.mode))item.open=true;if(restoreExampleFocus)$('detail').querySelector('[data-example]')?.focus({preventScroll:true});
    }
    function centerHour(){const button=$('timeline').querySelector('[data-hour="'+state.hour+'"]');if(button){const strip=$('timeline');strip.scrollTo({left:Math.max(0,button.offsetLeft-strip.offsetLeft-strip.clientWidth/2+button.offsetWidth/2),behavior:'auto'});}}
    function timeline(){const focused=document.activeElement?.closest('#timeline button')?.dataset.hour;const selected=state.selection?index().routes.get(state.selection):null;const series=Array.from({length:24},(_,hour)=>({h:hour,...(state.selection?(selected?.[hour]||empty()):query().hours[hour])}));const value=stat=>state.metric==='count'?stat.viajes:median(stat);const max=Math.max(1,...series.map(stat=>value(stat)||0));$('chartTitle').textContent=(state.metric==='count'?'Viajes encuestados':'Duración típica')+(state.selection?' de esta conexión por hora':' por hora de salida');$('chartCaption').textContent=dayName()+' · '+filterName()+(state.selection?' · '+pair(state.selection):' · todos los distritos')+'.';$('timeline').innerHTML=series.map(stat=>{const v=value(stat);return '<button class="time-bar" data-hour="'+stat.h+'" aria-pressed="'+(stat.h===state.hour)+'" aria-label="'+band(stat.h)+': '+(v===null?'duración no publicada':(state.metric==='count'?fmt(v)+' viajes encuestados':dec(v)+' minutos de mediana'))+'; '+fmt(stat.n)+' observaciones"><span class="bar-value">'+(v===null?'—':state.metric==='count'?compactNumber(v):dec(v))+'</span><span class="bar-fill" style="--height:'+((v||0)/max*85)+'px"></span><span class="bar-label">'+pad(stat.h)+'–'+pad(stat.h+1)+'</span></button>';}).join('');$('chartMetric').querySelectorAll('button').forEach(button=>button.setAttribute('aria-pressed',button.dataset.metric===state.metric));$('hourPicker').value=String(state.hour);if(focused)$('timeline').querySelector('[data-hour="'+focused+'"]')?.focus({preventScroll:true});centerHour();}
    function compactNumber(value){return value>=1000000?dec(value/1000000)+' M':value>=100000?fmt(Math.round(value/1000))+' mil':value>=1000?dec(value/1000)+' mil':fmt(value);}
    function ranking(){const all=currentFlows();const volume=all.filter(flow=>flow.n>=smallFlow).sort((a,b)=>b.viajes-a.viajes||b.n-a.n||key(a).localeCompare(key(b)));const duration=all.filter(flow=>median(flow)!==null).sort((a,b)=>b.mediana-a.mediana||b.n-a.n||key(a).localeCompare(key(b)));const row=(flow,kind)=>'<button class="flow-row" data-route="'+esc(key(flow))+'" aria-pressed="'+(state.selection===key(flow))+'" aria-label="'+esc(pair(key(flow)))+': '+(kind==='count'?fmt(flow.viajes)+' viajes encuestados':dec(flow.mediana)+' minutos de duración típica')+'; '+fmt(flow.n)+' observaciones. Seleccionar conexión" style="--flow-color:'+esc(color())+';--volume:'+Math.min(100,(kind==='count'?flow.viajes/flowMax:flow.mediana/durationMax)*100)+'%"><span class="flow-row-top"><span>'+esc(pair(key(flow)))+'</span><strong>'+(kind==='count'?fmt(flow.viajes):dec(flow.mediana)+' <small>min</small>')+'</strong></span><span class="flow-row-meta">'+fmt(flow.n)+' observaciones · '+(kind==='count'?(median(flow)===null?'duración no publicada':dec(flow.mediana)+' min típicos'):fmt(flow.viajes)+' viajes encuestados')+'</span><span class="flow-track" aria-hidden="true"><span></span></span></button>';
      $('flowRanking').innerHTML=volume.length?(state.expandFlow?volume.slice(0,30):volume.slice(0,5)).map(flow=>row(flow,'count')).join(''):'<p class="empty-state">No hay conexiones con al menos '+smallFlow+' observaciones en esta hora.</p>';$('durationRanking').innerHTML=duration.length?(state.expandDuration?duration.slice(0,30):duration.slice(0,5)).map(flow=>row(flow,'duration')).join(''):'<p class="empty-state">No hay conexiones con '+smallDuration+' duraciones válidas en esta hora. Puedes explorar otra franja.</p>';
      $('flowRankingNote').textContent=dayName()+' · '+band(state.hour)+'. Conteos de la encuesta; mínimo '+smallFlow+' observaciones. Escala fija entre horarios.';$('durationRankingNote').textContent='Mediana de los registros · '+band(state.hour)+'. Mínimo '+smallDuration+' duraciones válidas; '+(all.length-duration.length)+' grupos no cumplen ese mínimo.';
      for(const [id,list,expanded] of [['expandRoutes',volume,state.expandFlow],['expandDurations',duration,state.expandDuration]]){$(id).hidden=list.length<=5;$(id).setAttribute('aria-expanded',String(expanded));$(id).textContent=expanded?'Mostrar cinco principales':'Ver hasta '+Math.min(list.length,30)+' conexiones';}
      if(volume[0]&&duration[0])$('routeComparison').textContent=key(volume[0])===key(duration[0])?pair(key(volume[0]))+' encabeza ambas listas en esta selección.':pair(key(volume[0]))+' tiene más viajes encuestados; '+pair(key(duration[0]))+' presenta la mayor duración típica entre las conexiones con muestra suficiente.';else $('routeComparison').textContent='Las conexiones con más viajes y las que duran más responden preguntas distintas. En esta franja puede haber muestra insuficiente para compararlas.';
    }
    function render(){hideHover();$('days').querySelectorAll('button').forEach(button=>button.setAttribute('aria-pressed',button.dataset.day===state.day));$('modes').querySelectorAll('button').forEach(button=>button.setAttribute('aria-pressed',button.dataset.filter===state.filter));timeline();renderMap();detail();ranking();}
    function setHour(hour){state.hour=Math.max(0,Math.min(23,Number(hour)));state.example=0;render();}
    function manual(){state.guided=false;state.scene=-1;$('guideStatus').textContent='Exploración libre';$('guideStart').textContent='Leer la historia';document.querySelectorAll('.story-scene').forEach(scene=>scene.classList.remove('active'));}
    function changeFilter(day,filter){manual();state.day=day;state.filter=filter;state.selection=null;state.example=0;render();fitOverview();}
    function applyScene(scene){state.guided=true;state.scene=scene;state.selection=null;state.example=0;setFlows(true);if(scene===2)state.filter='05';const hours=query().hours;const eligible=hours.filter(stat=>scene===1?median(stat)!==null:stat.n>0);const best=[...eligible].sort((a,b)=>(scene===1?b.mediana-a.mediana:b.viajes-a.viajes)||a.h-b.h)[0];if(best)state.hour=best.h;state.metric=scene===1?'duration':'count';if(scene===2){const enough=query().flows.filter(flow=>flow.duracion_n>=smallDuration);const pool=enough.length?enough:query().flows.filter(flow=>flow.n>=smallFlow);const first=[...pool].sort((a,b)=>b.viajes-a.viajes||b.n-a.n||a.h-b.h)[0];if(first){state.hour=first.h;state.selection=key(first);}}render();if(state.selection)fitSelection();$('guideStatus').textContent='Historia guiada · paso '+(scene+1)+' de 3';$('guideStart').textContent='Reiniciar historia';document.querySelectorAll('.story-scene').forEach((element,i)=>element.classList.toggle('active',i===scene));}
    $('days').addEventListener('click',event=>{const button=event.target.closest('[data-day]');if(button)changeFilter(button.dataset.day,state.filter);});
    $('modes').addEventListener('click',event=>{const button=event.target.closest('[data-filter]');if(button)changeFilter(state.day,button.dataset.filter);});
    $('timeline').addEventListener('click',event=>{const button=event.target.closest('[data-hour]');if(button){manual();setHour(button.dataset.hour);}});
    $('hourPicker').addEventListener('change',event=>{manual();setHour(event.target.value);});
    $('chartMetric').addEventListener('click',event=>{const button=event.target.closest('[data-metric]');if(button){manual();state.metric=button.dataset.metric;timeline();}});
    $('reset').addEventListener('click',()=>{manual();Object.assign(state,{day:'1',filter:'todos',hour:7,metric:'count',selection:null,expandFlow:false,expandDuration:false,example:0});setFlows(true);if(state.base!=='topo')setBase('topo');$('showDistricts').checked=false;if(map.hasLayer(districtLayer))map.removeLayer(districtLayer);render();fitOverview();centerHour();});
    $('clearRoute').addEventListener('click',()=>{manual();clearSelection();});$('focusRoute').addEventListener('click',fitSelection);
    $('routePicker').addEventListener('change',event=>{manual();if(!event.target.value){clearSelection();return;}const flow=currentFlows().find(flow=>key(flow)===event.target.value);if(flow)select(flow);});
    for(const id of ['flowRanking','durationRanking'])$(id).addEventListener('click',event=>{const button=event.target.closest('[data-route]');if(button){const flow=currentFlows().find(flow=>key(flow)===button.dataset.route);if(flow)select(flow);}});
    $('expandRoutes').addEventListener('click',()=>{state.expandFlow=!state.expandFlow;ranking();});$('expandDurations').addEventListener('click',()=>{state.expandDuration=!state.expandDuration;ranking();});
    $('detail').addEventListener('click',event=>{if(event.target.closest('[data-example]')){manual();state.example++;detail();}});
    $('basemap').addEventListener('click',event=>{const button=event.target.closest('[data-base]');if(button){manual();setBase(button.dataset.base);}});
    $('showFlows').addEventListener('change',()=>{manual();setFlows($('showFlows').checked);renderMap();});$('showDistricts').addEventListener('change',()=>{manual();if($('showDistricts').checked)districtLayer.addTo(map);else map.removeLayer(districtLayer);});
    $('territory').addEventListener('click',()=>map.fitBounds(homeBounds,{animate:!reduced}));$('zoomReset').addEventListener('click',()=>state.selection?fitSelection():fitOverview());$('zoomIn').addEventListener('click',()=>map.zoomIn());$('zoomOut').addEventListener('click',()=>map.zoomOut());
    map.on('movestart zoomstart',hideHover);map.getContainer().addEventListener('mouseleave',hideHover);map.getContainer().addEventListener('keydown',event=>{if(event.key==='Escape')hideHover();});
    $('guideStart').addEventListener('click',()=>{applyScene(0);$('historia').scrollIntoView({behavior:reduced?'auto':'smooth',block:'start'});});document.querySelectorAll('[data-scene]').forEach(button=>button.addEventListener('click',()=>applyScene(Number(button.dataset.scene))));
    if('IntersectionObserver' in window){let scheduled=false;const observer=new IntersectionObserver(()=>{if(!state.guided||scheduled)return;scheduled=true;requestAnimationFrame(()=>{scheduled=false;if(!state.guided)return;const visible=[...document.querySelectorAll('.story-scene')].map((element,i)=>({i,rect:element.getBoundingClientRect()})).filter(item=>item.rect.top<innerHeight*.7&&item.rect.bottom>innerHeight*.2).sort((a,b)=>Math.abs(a.rect.top-innerHeight*.3)-Math.abs(b.rect.top-innerHeight*.3));if(visible[0]&&visible[0].i!==state.scene)applyScene(visible[0].i);});},{threshold:[0,.25,.5,.75,1]});document.querySelectorAll('.story-scene').forEach(element=>observer.observe(element));}
    window.addEventListener('online',()=>{routeFailures.clear();for(const flow of mapFlows())refreshRouteView(key(flow)+'|'+flow._mode);});
    $('download').addEventListener('click',()=>{const quote=value=>'"'+String(value??'').replaceAll('"','""')+'"';const rows=[['fuente','tipo_dia','filtro','hora_inicio','hora_fin','distrito_origen','origen','distrito_destino','destino','observaciones','viajes_encuestados','duraciones_validas','mediana_min','horas_registradas'],...currentFlows().filter(flow=>!state.selection||key(flow)===state.selection).map(flow=>['INEGI EOD 2017',dayName(),filterName(),pad(state.hour)+':00',pad(state.hour+1)+':00',flow.o,name(flow.o),flow.d,name(flow.d),flow.n,flow.viajes,flow.duracion_n,median(flow),flow.horas])];const url=URL.createObjectURL(new Blob(['\uFEFF'+rows.map(row=>row.map(quote).join(',')).join('\n')],{type:'text/csv;charset=utf-8'}));const anchor=document.createElement('a');anchor.href=url;anchor.download='eod2017_conexiones_'+state.day+'_'+state.filter+'_'+pad(state.hour)+'.csv';anchor.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});
    const total1=data.queries['1'].todos.total,total2=data.queries['2'].todos.total;
    $('coverageNote').textContent='Selección analítica: viajes que incluyen Colectivo/Micro, Metro o Metrobús/Mexibús, con origen y destino en distritos distintos y hora de salida válida. '+fmt(total1.n)+' observaciones entre semana y '+fmt(total2.n)+' de sábado. Se excluyen los viajes dentro del mismo distrito porque el dato público no permite ubicar su recorrido interno. Los factores originales se conservan para trazabilidad, pero no se usan en estos indicadores.';
    $('qualityNote').textContent='Los códigos de tiempo no especificado no se interpretan como minutos. Se calcula llegada menos salida considerando medianoche. Duraciones no positivas o superiores a ocho horas se excluyen de los indicadores de tiempo, conservando el viaje en los conteos si cumple las reglas geográficas y horarias. Los detalles y exclusiones están en la auditoría descargable.';
    $('health').textContent='Comprobación correcta: '+fmt(zones.size)+' distritos, dos tipos de día, cuatro filtros, 24 horas y '+fmt(checkedFlows)+' grupos verificados. Conteos de encuesta sin factores de expansión; ningún viaje dentro del mismo distrito. Los trazados ilustrativos son independientes de los tiempos declarados.';
    setBase('topo');render();fitOverview();centerHour();
    console.info('EOD 2017 cargada',{distritos:zones.size,grupos:checkedFlows,entresemana:total1.n,sabado:total2.n});
  } catch(error) { fail(error); }
})();

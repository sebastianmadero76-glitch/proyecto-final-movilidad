/* Verificación de contratos de rutas con los agregados y la red reales. No modifica el proyecto. */
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const dir=__dirname;
const source=fs.readFileSync(dir+'/app.js','utf8');
const data=JSON.parse(fs.readFileSync(dir+'/data/agregados_inegi.json','utf8'));
const stationBundle=JSON.parse(fs.readFileSync(dir+'/data/rutas_estaciones.json','utf8'));
const context={stationBundle,routeBundle:{routes:[]},zones:new Map(data.zones.map(z=>[z.id,z])),state:{filter:'todos'},filters:new Map(data.filters.map(f=>[f.id,f])),key:f=>f.o+'|'+f.d,fmt:String,esc:String,color:()=> '#555',console};
vm.createContext(context);
const functions=source.slice(source.indexOf('    const routeIndex='),source.indexOf("    const state={day:'1'"));
vm.runInContext(functions,context);
let checks=0;
for(const route of Object.values(stationBundle.routes)){assert(context.validRoute(route));}
checks++;
const all=data.queries['1'].todos.flows;
const metro=all.find(f=>f.station_pairs?.some(p=>p.mode==='05'&&stationBundle.routes['05|'+p.from+'|'+p.to]));
assert(metro);context.state.filter='05';const selected=context.routeFor(metro);
assert(selected&&selected.mode==='05'&&selected.reported_n>0);assert(selected.evidence==='reported_stations');checks++;
const fiveDigit={...metro,station_pairs:metro.station_pairs.map(p=>({...p,from:p.mode+p.from,to:p.mode+p.to}))};
assert(context.routeFor(fiveDigit));checks++;
const microDominant=all.find(f=>f.modes_counts['02']>Math.max(f.modes_counts['05']||0,f.modes_counts['11']||0)&&f.station_pairs?.some(p=>p.mode==='05'&&stationBundle.routes['05|'+p.from+'|'+p.to]));
assert(microDominant);context.state.filter='todos';assert.equal(context.routeFor(microDominant),null);checks++;
context.state.filter='05';assert.equal(context.routeFor({...metro,station_pairs:[]}),null);checks++;
assert(!context.validRoute({coords:[[999,0],[0,0]]}));assert(!context.validRoute({coords:[[19,-99]]}));checks++;
const separated={segments:[{coords:[[19,-99],[19.01,-99.01]]},{coords:[[19.1,-99.1],[19.11,-99.11]]}]};
assert.equal(vm.runInContext("routeLines("+JSON.stringify(separated)+").length",context),2);assert.equal(vm.runInContext("routePoints("+JSON.stringify(separated)+").length",context),4);checks++;
console.log('OK: '+checks+' comprobaciones; '+Object.keys(stationBundle.routes).length+' trazados validados; modo dominante y segmentos separados correctos.');

/* Regresión: el mapa conjunto representa cada medio y no cambia los totales de encuesta. */
const fs=require('fs'),vm=require('vm'),assert=require('assert'),path=require('path');
const root=process.argv[2]||__dirname;
const source=fs.readFileSync(path.join(root,'app.js'),'utf8');
const data=JSON.parse(fs.readFileSync(path.join(root,'data/agregados_inegi.json'),'utf8'));
const stationBundle=JSON.parse(fs.readFileSync(path.join(root,'data/rutas_estaciones.json'),'utf8'));
const indices=new Map();
for(const day of ['1','2'])for(const mode of ['todos','02','05','11']){
 const hours=Array.from({length:24},(_,h)=>data.queries[day][mode].flows.filter(f=>f.h===h));
 indices.set(day+'|'+mode,{hours});
}
const before=JSON.stringify(data.queries);
const context={stationBundle,routeBundle:{routes:[]},zones:new Map(data.zones.map(z=>[z.id,z])),indices,smallFlow:5,
 state:{day:'1',hour:7,filter:'todos',selection:null},filters:new Map(data.filters.map(f=>[f.id,f])),key:f=>f.o+'|'+f.d,fmt:String,esc:String,color:()=> '#555',console};
vm.createContext(context);
vm.runInContext(source.slice(source.indexOf('    const routeIndex='),source.indexOf("    const state={day:'1'")),context);
const modes=rows=>['02','05','11'].map(mode=>rows.filter(f=>f._mode===mode).length);
let checks=0;
let rows=context.mapFlows();
assert.deepStrictEqual(modes(rows),[3,3,3]);
assert.strictEqual(data.queries['1'].todos.hours[7].n,10188);checks++;
for(const mode of ['05','11'])for(const flow of rows.filter(f=>f._mode===mode)){
 const route=context.routeFor(flow);assert(route);assert.strictEqual(route.mode,mode);
}checks++;
// Elegir Metro desde la vista conjunta conserva el tramo Metro de ese OD.
context.state.selection=rows.find(f=>f._mode==='05').o+'|'+rows.find(f=>f._mode==='05').d;
const selected=context.mapFlows();assert(selected.some(f=>f._mode==='05'&&context.routeFor(f)?.mode==='05'));
assert(selected.every(f=>context.key(f)===context.state.selection));checks++;
context.state.selection=null;context.state.day='2';rows=context.mapFlows();
assert.deepStrictEqual(modes(rows),[3,3,1]);assert.strictEqual(data.queries['2'].todos.hours[7].n,4226);checks++;
context.state.day='1';context.state.hour=12;
assert(!context.mapFlows().some(f=>f._mode==='11'));checks++;
context.state.hour=0;assert.strictEqual(context.mapFlows().length,0);checks++;
// Revisar que ningún horario invente un medio que no tiene muestra suficiente.
for(const day of ['1','2'])for(let h=0;h<24;h++){
 context.state.day=day;context.state.hour=h;context.state.filter='todos';
 for(const f of context.mapFlows()){
  assert(f.n>=5);const original=data.queries[day][f._mode].flows.find(x=>x.h===h&&context.key(x)===context.key(f));
  assert(original);assert.strictEqual(original.n,f.n);
 }
}checks++;
for(const mode of ['02','05','11']){
 context.state.day='1';context.state.hour=7;context.state.filter=mode;
 assert(context.mapFlows().every(f=>f._mode===mode));assert(context.mapFlows().length<=10);
}checks++;
assert.strictEqual(JSON.stringify(data.queries),before);checks++;
console.log('OK: '+checks+' regresiones; mapa conjunto 3+3+3, sábado 3+3+1, selección Metro y muestra escasa correctos; consultas y totales intactos.');

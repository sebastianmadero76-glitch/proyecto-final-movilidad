'use strict';
// Transport and gzip contracts for the static GitHub Pages version. No network.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),zlib=require('node:zlib');
const root=process.argv[2]||__dirname;
const source=fs.readFileSync(root+'/app.js','utf8');
const fflatePath=process.argv[3]||root+'/vendor/fflate.min.js';
const fflateContext={};vm.runInNewContext(fs.readFileSync(fflatePath,'utf8'),fflateContext);
let checks=0;
const sample={name:'Datos reales · México',n:156464};
const packed=zlib.gzipSync(Buffer.from(JSON.stringify(sample)));
const loader=source.slice(source.indexOf('    const fetchJSON='),source.indexOf('    const [data,geography,'))+';globalThis.load=fetchJSON;';
async function testLoader(){
  let urls=[];
  const ctx={window:{fflate:fflateContext.fflate},Uint8Array,Response,JSON,console,fetch:async url=>{urls.push(url);return new Response(packed,{status:200});}};
  vm.runInNewContext(loader,ctx);
  for(const name of ['agregados_inegi.json','rutas_estaciones.json','trazados_estimados.json'])assert.deepEqual(await ctx.load('data/'+name),sample);
  assert.ok(urls.every(url=>url.endsWith('.gz')));checks++;
  urls=[];ctx.window={DecompressionStream};ctx.DecompressionStream=DecompressionStream;
  assert.deepEqual(await ctx.load('data/agregados_inegi.json'),sample);assert.deepEqual(urls,['data/agregados_inegi.json.gz']);checks++;
  urls=[];ctx.window={};ctx.fetch=async url=>{urls.push(url);return new Response(JSON.stringify(sample));};
  assert.deepEqual(await ctx.load('data/agregados_inegi.json'),sample);assert.deepEqual(urls,['data/agregados_inegi.json']);checks++;
  urls=[];ctx.window={fflate:fflateContext.fflate};ctx.fetch=async url=>{urls.push(url);return new Response(url.endsWith('.gz')?'':JSON.stringify(sample),{status:url.endsWith('.gz')?404:200});};
  assert.deepEqual(await ctx.load('data/trazados_estimados.json'),sample);assert.deepEqual(urls,['data/trazados_estimados.json.gz','data/trazados_estimados.json']);checks++;
}
const helper=source.slice(source.indexOf('    let roadQueue='),source.indexOf('    function requestRoute(flow){'))+';globalThis.road=browserRoadRoute;';
function roadContext(payload){
  const calls=[],timers=[];let clock=2000,active=0,maxActive=0;
  const ctx={Promise,AbortController,Date:{now:()=>clock},Number,Math,Map,Error,
    key:f=>f.o+'|'+f.d,zones:new Map([['001',{lat:19.42,lon:-99.13}],['002',{lat:19.43,lon:-99.14}],['003',{lat:19.44,lon:-99.15}]]),
    setTimeout:(fn,delay)=>{const token={fn,delay};timers.push(token);if(delay!==18000){clock+=delay;queueMicrotask(fn);}return token;},clearTimeout:token=>{token.cleared=true;},
    fetch:async(url,options)=>{calls.push({url,options,clock});active++;maxActive=Math.max(maxActive,active);await Promise.resolve();active--;return{ok:true,json:async()=>typeof payload==='function'?payload(calls.length):payload};}};
  // ISO generation must remain a native Date instance while Date.now is deterministic.
  ctx.Date=class extends Date{static now(){return clock;}};
  vm.runInNewContext(helper,ctx);
  return{ctx,calls,timers,maxActive:()=>maxActive};
}
const valid={code:'Ok',routes:[{distance:1500,geometry:{type:'LineString',coordinates:[[-99.13,19.42],[-99.14,19.43]]}}],waypoints:[{distance:0},{distance:14}]};
async function testFailureRecovery(){
 let clock=1000,calls=0;
 const flow={o:'001',d:'002'},mode='02';
 const route={...flow,mode,coords:[[19,-99],[19.1,-99.1]]};
 const requests=new Map(),failures=new Map(),index=new Map();
 const context={document:{documentElement:{dataset:{routing:'browser'}}},Date:class extends Date{static now(){return clock;}},key:f=>f.o+'|'+f.d,flowModes:()=>[mode],routeFor:()=>null,routeRequests:requests,routeFailures:failures,routeIndex:index,validRoute:()=>true,refreshRouteView:()=>{},console:{info:()=>{}},browserRoadRoute:async()=>{calls++;if(calls===1)throw Error('Sin conexión');return route;}};
 const fn=source.slice(source.indexOf('    function requestRoute(flow){'),source.indexOf('    function routeColor(flow){'))+';globalThis.request=requestRoute;';
 vm.runInNewContext(fn,context);
 context.request(flow);await Promise.all([...requests.values()]);assert.equal(calls,1);assert.equal(failures.get('001|002|02'),61000);checks++;
 context.request(flow);await Promise.all([...requests.values()]);assert.equal(calls,1,'failure cooldown prevents redraw retry loop');checks++;
 clock=61000;context.request(flow);await Promise.all([...requests.values()]);assert.equal(calls,2);assert.equal(index.get('001|002|02').mode,'02');checks++;
}
async function testRoutes(){
 const {ctx,calls,timers,maxActive}=roadContext(valid);
 const [micro,brt]=await Promise.all([ctx.road({o:'001',d:'002'},'02'),ctx.road({o:'001',d:'002'},'11')]);
 assert.equal(calls.length,1);assert.equal(micro.mode,'02');assert.equal(brt.mode,'11');assert.equal(micro.coords[0][0],19.42);assert.equal(micro.coords[0][1],-99.13);checks++;
 await ctx.road({o:'001',d:'003'},'02');assert.equal(calls.length,2);assert.ok(calls[1].clock-calls[0].clock>=1050);assert.equal(maxActive(),1);checks++;
 assert.equal(calls[0].options.credentials,'omit');assert.equal(calls[0].options.referrerPolicy,'no-referrer');assert.ok(calls[0].url.startsWith('https://router.project-osrm.org/route/v1/driving/-99.130000,19.420000;-99.140000,19.430000?'));assert.ok(timers.filter(t=>t.delay===18000).every(t=>t.cleared));checks++;
 const badCases=[
  {...valid,code:'NoRoute'},
  {...valid,waypoints:[{distance:3001},{distance:0}]},
  {...valid,waypoints:[]},
  {...valid,routes:[{...valid.routes[0],geometry:{type:'LineString',coordinates:[[0,0],[1,1]]}}]},
  {...valid,routes:[{...valid.routes[0],geometry:{type:'LineString',coordinates:[[-99,19]]}}]},
  {...valid,routes:[{...valid.routes[0],geometry:{type:'Polygon',coordinates:[[-99,19],[-99.1,19.1]]}}]},
  {...valid,routes:[{...valid.routes[0],distance:-1}]}
 ];
 for(const payload of badCases){const c=roadContext(payload);await assert.rejects(c.ctx.road({o:'001',d:'002'},'02'));checks++;}
 const retried=roadContext(n=>n===1?{code:'NoRoute'}:valid);
 await assert.rejects(retried.ctx.road({o:'001',d:'002'},'02'));
 await retried.ctx.road({o:'001',d:'002'},'02');assert.equal(retried.calls.length,2);checks++;
 assert.ok(!source.includes("fetch('/api/ruta?"));assert.ok(source.includes("fetch('api/ruta?"));assert.ok(source.includes("dataset?.routing==='browser'"));checks++;
 assert.ok(source.includes('routeFailures.set(id,Date.now()+60000)'));assert.ok(source.includes("window.addEventListener('online',()=>{routeFailures.clear();"));checks++;
}
(async()=>{await testLoader();await testRoutes();await testFailureRecovery();console.log('OK: '+checks+' comprobaciones de publicación; gzip nativo/fflate, rutas compartidas/serializadas, validación y recuperación de fallos.');})().catch(error=>{console.error(error);process.exitCode=1;});

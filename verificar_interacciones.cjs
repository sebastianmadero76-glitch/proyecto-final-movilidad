'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const candidate=fs.readFileSync(__dirname+'/app.js','utf8');
const data=JSON.parse(fs.readFileSync(__dirname+'/data/agregados_inegi.json','utf8'));
const key=flow=>flow.o+'|'+flow.d;
const indices=new Map();
for(const [day,queries] of Object.entries(data.queries))for(const [mode,query] of Object.entries(queries))indices.set(day+'|'+mode,{hours:Array.from({length:24},(_,hour)=>query.flows.filter(flow=>flow.h===hour))});
const state={day:'1',hour:7,filter:'todos',selection:null};
const maps={state,indices,key,smallFlow:5};
vm.runInNewContext(candidate.slice(candidate.indexOf('    function mapFlows(){'),candidate.indexOf('    function selectedRouteMeta(){'))+';globalThis.mapFlows=mapFlows;',maps);
let mapChecks=0;
for(const day of ['1','2'])for(let hour=0;hour<24;hour++)for(const filter of ['todos','02','05','11']){
  Object.assign(state,{day,hour,filter,selection:null});
  const result=maps.mapFlows();
  for(const mode of filter==='todos'?['02','05','11']:[filter]){
    const expected=indices.get(day+'|'+mode).hours[hour].filter(flow=>flow.n>=5).sort((a,b)=>b.n-a.n||key(a).localeCompare(key(b))).slice(0,filter==='todos'?3:10).map(key);
    assert.equal(JSON.stringify(result.filter(flow=>flow._mode===mode).map(key)),JSON.stringify(expected));
  }
  assert.ok(result.every(flow=>flow.n>=5));mapChecks++;
}
Object.assign(state,{day:'1',hour:7,filter:'todos'});
const selected=indices.get('1|todos').hours[7].find(flow=>['02','05','11'].filter(mode=>indices.get('1|'+mode).hours[7].some(item=>key(item)===key(flow))).length>=2);
state.selection=key(selected);
assert.ok(maps.mapFlows().length>=2);
for(const flow of maps.mapFlows())assert.equal(key(flow),state.selection);
const individualCounts=maps.mapFlows().reduce((sum,flow)=>sum+flow.n,0);
assert.ok(selected.n<=individualCounts);
assert.equal(data.queries['1'].todos.total.n+data.queries['2'].todos.total.n,156464);

// A minimal DOM model: removing the focused node moves focus to body, as browsers do.
let document;
class Element{
  constructor(tag,classes='',dataset={},attrs={}){this.tag=tag;this.classes=new Set(classes.split(' '));this.dataset=dataset;this.attrs=attrs;this.children=[];this.parentElement=null;}
  append(...elements){for(const element of elements){element.parentElement=this;this.children.push(element);}return this;}
  contains(element){return this===element||this.children.some(child=>child.contains(element));}
  matches(selector){if(selector.startsWith('.'))return this.classes.has(selector.slice(1));if(selector==='a[href]')return this.tag==='a'&&this.attrs.href!==undefined;if(selector==='[data-example]')return this.dataset.example!==undefined;return this.tag===selector;}
  closest(selector){return this.matches(selector)?this:this.parentElement?.closest(selector)||null;}
  querySelectorAll(selector){return this.children.flatMap(child=>[...(child.matches(selector)?[child]:[]),...child.querySelectorAll(selector)]);}
  querySelector(selector){return this.querySelectorAll(selector)[0]||null;}
  getAttribute(name){return this.attrs[name]??null;}
  focus(options){assert.equal(options.preventScroll,true);document.activeElement=this;}
  replaceChildren(...children){if(this.contains(document.activeElement))document.activeElement=document.body;this.children=[];this.append(...children);}
}
const body=new Element('body'),map=new Element('div'),detail=new Element('div');body.append(map,detail);document={activeElement:body,body};
const frames=[];let renderCount=0;let visible=[{o:'001',d:'002',_mode:'02'}];
function makeMap(){map.replaceChildren(new Element('path','flow-od-path',{route:'001|002',mode:'02'}));}
function makeDetail(){detail.replaceChildren(new Element('h3'),new Element('details','transport-route-detail',{mode:'02'}).append(new Element('summary'),new Element('a','',{}, {href:'https://source.example/02'})),new Element('details','transport-route-detail',{mode:'11'}).append(new Element('summary'),new Element('a','',{}, {href:'https://source.example/11'})),new Element('details','journey-example').append(new Element('summary'),new Element('button','',{example:'next'})));}
const context={document,$:id=>id==='map'?map:detail,key,mapFlows:()=>visible,requestAnimationFrame:fn=>frames.push(fn),renderMap:()=>{renderCount++;makeMap();},detail:makeDetail};
const begin=candidate.indexOf('    let refreshScheduled=false;'),end=candidate.indexOf('    function requestRoute(flow){');
vm.runInNewContext(candidate.slice(begin,end)+';globalThis.hooks={refreshRouteView,routeFocus,restoreRouteFocus};',context);
const {refreshRouteView}=context.hooks;
function runFrames(){while(frames.length)frames.shift()();}
const cases=[
  ['map path',()=>map.querySelector('.flow-od-path'),element=>element.dataset.route==='001|002'&&element.dataset.mode==='02'],
  ['selected heading',()=>detail.querySelector('h3'),element=>element.tag==='h3'&&element.tabIndex===-1],
  ['transport summary',()=>detail.querySelectorAll('.transport-route-detail')[1].querySelector('summary'),element=>element.tag==='summary'&&element.parentElement.dataset.mode==='11'],
  ['transport source link',()=>detail.querySelectorAll('.transport-route-detail')[1].querySelector('a[href]'),element=>element.attrs.href==='https://source.example/11'],
  ['journey summary',()=>detail.querySelector('.journey-example').querySelector('summary'),element=>element.tag==='summary'&&element.parentElement.classes.has('journey-example')],
  ['next example',()=>detail.querySelector('[data-example]'),element=>element.dataset.example==='next']
];
for(const [name,find,check] of cases){makeMap();makeDetail();document.activeElement=find();const before=document.activeElement;refreshRouteView('001|002|02');runFrames();assert.notEqual(document.activeElement,before,name+' must be restored to rebuilt node');assert.ok(check(document.activeElement),name+' retained correct identity');}
const prior=renderCount;refreshRouteView('099|100|11');runFrames();assert.equal(renderCount,prior,'irrelevant response must not redraw');
refreshRouteView('001|002|02');visible=[];runFrames();assert.equal(renderCount,prior,'view changed before animation frame must not redraw');
refreshRouteView('099|100|11');visible=[{o:'001',d:'002',_mode:'02'}];refreshRouteView('001|002|02');runFrames();assert.equal(renderCount,prior+1,'coalesced relevant response must redraw once');
assert.ok(candidate.includes(".map(el=>el.parentElement.dataset.mode):[]"));assert.ok(candidate.includes('if(openModes.includes(item.dataset.mode))item.open=true'));
console.log(JSON.stringify({passed:true,hourModeCases:mapChecks,focusCases:cases.length,asyncCases:3,unionRecords:156464,selectedConnection:state.selection,selectedUnionCount:selected.n,overlappingModeCount:individualCounts}));

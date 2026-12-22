import './style.css';
import { DEFAULT, demoSimulation, factorLabel, fmt, impact, sign } from './model.js';
import type { Simulation } from './model.js';
import { asText, obj, readEventStream, validateSimulation } from './protocol.js';
import { byId, put, renderContributions, renderFan, table } from './view.js';

const BASE = (import.meta.env.VITE_API_BASE || '/api/v2').replace(/\/$/, '');
const STATIC_ONLY = import.meta.env.VITE_STATIC_DEMO === 'true';
const STORAGE = 'goldmind.local-hypothetical-editions.v2';
interface Edition { id: string; time: string; result?: Simulation }
type Mode = 'local'|'server';
let mode: Mode = 'local', simulationMode: Mode = 'local';
let scenario = structuredClone(DEFAULT);
let simulation = demoSimulation(scenario);
let visibleView = 'lab';
let editionCache: Edition[] = [];
let runAbort: AbortController | null = null, briefAbort: AbortController | null = null;
let pendingDemo: number | undefined;
let inputRevision = 0;
const controls: {label: string; min:number; max:number; step:number; unit:string;
  get:()=>number; set:(value:number)=>void}[] = [
  {label:'Horizon',min:1,max:36,step:1,unit:' mo',get:()=>scenario.horizon_months,set:v=>{scenario.horizon_months=v}},
  {label:'Baseline drift',min:-12,max:18,step:.5,unit:'%',get:()=>scenario.annual_drift_pct,set:v=>{scenario.annual_drift_pct=v}},
  {label:'Annual volatility',min:1,max:40,step:1,unit:'%',get:()=>scenario.annual_volatility_pct,set:v=>{scenario.annual_volatility_pct=v}},
  ...DEFAULT.factors.map((factor,i) => ({
    label: factorLabel(factor.name)+' shock', min:-5,max:5,step:.1,unit:'%',
    get:()=>scenario.factors[i].shock_pct, set:(v:number)=>{scenario.factors[i].shock_pct=v},
  })),
];
const input = (id: string) => byId<HTMLInputElement>(id);
const select = (id: string) => byId<HTMLSelectElement>(id);
const button = (id: string) => byId<HTMLButtonElement>(id);
const status = (message: string) => put('run-status',message);
const msg = (e: unknown) => e instanceof Error ? e.message : 'Unexpected error.';

function buildSliders() {
  for (const [i,c] of controls.entries()) {
    const holder = document.createElement('div'); holder.className='slider';
    const top = document.createElement('div'); top.className='slider-head';
    const label = document.createElement('label'); label.htmlFor='slider-'+i; label.textContent=c.label;
    const output = document.createElement('output'); output.id='output-'+i; output.htmlFor.add(label.htmlFor);
    const range = document.createElement('input'); range.type='range'; range.id=label.htmlFor;
    range.min=String(c.min); range.max=String(c.max); range.step=String(c.step);
    range.addEventListener('input', () => { c.set(Number(range.value)); updateControl(i); schedule(); });
    top.append(label,output); holder.append(top,range); byId('sliders').append(holder);
  }
}
function updateControl(i: number) {
  const c = controls[i];
  input('slider-'+i).value=String(c.get()); put('output-'+i, c.get()+c.unit);
}
function schedule() {
  inputRevision++;
  if (mode === 'server') {
    button('freeze').disabled = true;
    status('Inputs changed. Select Run scenario to compute via the API.');
    return;
  }
  if(pendingDemo!==undefined) cancelAnimationFrame(pendingDemo);
  pendingDemo=requestAnimationFrame(()=>{ pendingDemo=undefined; localRun(); });
}
function localRun() {
  if(pendingDemo!==undefined){ cancelAnimationFrame(pendingDemo); pendingDemo=undefined; }
  simulation=demoSimulation(scenario); simulationMode='local'; render();
  status('Local simulation updated · no network.');
}
function render() {
  const end=simulation.fan.at(-1)!;
  put('median',fmt.format(end.p50)); put('drift',sign(simulation.effective_annual_drift_pct,2)+'%');
  put('band',fmt.format(end.p05)+' – '+fmt.format(end.p95));
  put('chart-mode',simulationMode==='local'?'Local simulation':'API simulation');
  put('method', simulation.algorithm + (simulation.run_sha256 ? ' · SHA-256 '+simulation.run_sha256.slice(0,12)+'…' : ' · Generated on this device'));
  byId('limitations').replaceChildren(...simulation.limitations.slice(0,6).map(s => {
    const li=document.createElement('li'); li.textContent=s; return li;
  }));
  renderFan(simulation); renderContributions(simulation);
  button('freeze').disabled=simulationMode!==mode;
  button('export').disabled=simulationMode!==mode;
}
async function response(path:string, request:RequestInit={}){
  const r=await fetch(BASE+path,{...request,headers:{accept:'application/json',...request.headers},redirect:'error',
    signal:request.signal ?? AbortSignal.timeout(60_000)});
  if(!r.ok) throw Error('Research service returned HTTP '+r.status+'.');
  return r;
}
const jsonRequest=(o:unknown)=>({method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(o)});
async function processSimulation() {
  if(mode==='local'){localRun();return;}
  runAbort?.abort(); const ctrl=new AbortController(); runAbort=ctrl;
  const rev=inputRevision;
  button('run').disabled=true; button('freeze').disabled=true;
  status('Computing with the connected API…');
  try{
    const r=await response('/scenarios/simulate',{...jsonRequest(scenario),signal:AbortSignal.any([ctrl.signal,AbortSignal.timeout(60_000)])});
    const result=validateSimulation(await r.json());
    if(ctrl.signal.aborted||mode!=='server')return;
    if(rev!==inputRevision){status('Inputs changed during the run. Run again to use the new assumptions.');return;}
    simulation=result; simulationMode='server'; render(); status('API simulation ready. Not an observed market value.');
  }catch(e){if(!ctrl.signal.aborted) status(msg(e)+' No local result was substituted.');}
  finally{if(runAbort===ctrl){runAbort=null;button('run').disabled=false;}}
}
function preset(name: string) {
  scenario=structuredClone(DEFAULT);
  if(name==='easing'){scenario.factors[0].shock_pct=-2;scenario.factors[1].shock_pct=-1.4;scenario.annual_volatility_pct=18;}
  if(name==='tight'){scenario.factors[0].shock_pct=2;scenario.factors[1].shock_pct=2.2;scenario.annual_volatility_pct=22;}
  controls.forEach((_,i)=>updateControl(i)); schedule();
}
function localEditions(): Edition[] {
  try{
    const list:unknown=JSON.parse(localStorage.getItem(STORAGE)??'[]');
    return Array.isArray(list) ? list.slice(0,12).flatMap((raw:unknown)=>{
      const e=obj(raw);
      try{return asText(e.id)&&asText(e.time)?[{id:asText(e.id),time:asText(e.time),result:validateSimulation(e.result)}]:[];}catch{return [];}
    }):[];
  }catch{return [];}
}
function editionLabel(ed:Edition){
  const parsed=new Date(ed.time);
  return ed.id.slice(0,12)+' · '+(Number.isNaN(parsed.valueOf())?'time unavailable':parsed.toLocaleString());
}
async function freeze() {
  if(simulationMode!==mode)return;
  button('freeze').disabled=true;
  put('freeze-status','Freezing the active run…');
  try{
    if(mode==='local'){
      const list=localEditions();
      const now=new Date(), id='local-'+(crypto.randomUUID?.()??String(now.valueOf()));
      localStorage.setItem(STORAGE,JSON.stringify([{id,time:now.toISOString(),result:simulation},...list].slice(0,12)));
      put('freeze-status','Illustrative edition saved in this browser.');
    }else{
      const raw=obj(await (await response('/editions',jsonRequest({scenario:simulation.request}))).json());
      if(!asText(raw.edition_id))throw Error('Malformed edition receipt.');
      put('freeze-status','API edition stored: '+asText(raw.edition_id).slice(0,24)+'.');
    }
  }catch(e){put('freeze-status','Could not freeze: '+msg(e));}
  finally{button('freeze').disabled=simulationMode!==mode;}
}
async function loadEditions() {
  const requested=mode;
  try{
    let loaded:Edition[];
    if(requested==='local') loaded=localEditions();
    else{
      const raw:unknown=await (await response('/editions')).json();
      if(!Array.isArray(raw))throw Error('Malformed edition listing.');
      loaded=raw.slice(0,100).flatMap(e=>{
        const id=asText(obj(e).edition_id), time=asText(obj(e).created_at);
        return id&&time?[{id,time}]:[];
      });
    }
    if(requested!==mode)return;
    editionCache=loaded;
    put('edition-status',loaded.length ? (requested==='local'?'Browser-local illustrative editions.':'API-stored hypothetical editions.') :
      'No saved editions in this mode. Run a scenario and freeze two versions to compare.');
  }catch(e){if(requested===mode){editionCache=[];put('edition-status',msg(e));}}
  if(requested!==mode)return;
  for(const id of ['before','after']){
    const field=select(id);field.replaceChildren(...editionCache.map(ed=>new Option(editionLabel(ed),ed.id)));
    field.disabled=editionCache.length<2;
  }
  if(editionCache.length>1)select('before').selectedIndex=1;
  button('compare').disabled=editionCache.length<2; byId('compare-results').replaceChildren();put('compare-note','');
}
async function compareEditions(){
  const a=editionCache.find(e=>e.id===select('before').value), b=editionCache.find(e=>e.id===select('after').value);
  const requested=mode;
  if(!a||!b||a.id===b.id){put('compare-note','Choose two distinct editions.');return;}
  try{
    let data:string[][];
    if(requested==='local'){
      if(!a.result||!b.result)throw Error('A local edition is not available.');
      const ar=a.result,br=b.result;
      const axes:[string,number,number][]=[
        ['Horizon (months)',ar.request.horizon_months,br.request.horizon_months],
        ['Model drift (%)',ar.effective_annual_drift_pct,br.effective_annual_drift_pct],
        ['Annual volatility (%)',ar.request.annual_volatility_pct,br.request.annual_volatility_pct],
      ];
      if(ar.request.horizon_months===br.request.horizon_months)
        axes.push(['Terminal median (index points)',ar.fan.at(-1)!.p50,br.fan.at(-1)!.p50]);
      for(const f of ar.request.factors){
        const match=br.request.factors.find(q=>q.name===f.name);
        if(match)axes.push([factorLabel(f.name)+' effect (pp)',impact(f),impact(match)]);
      }
      data=axes.map(([key,x,y])=>[key,fmt.format(x),fmt.format(y),sign(y-x,2)]);
      put('compare-note',ar.request.horizon_months===br.request.horizon_months?'Illustrative model comparison only.':'Horizon changed; terminal medians are not directly comparable.');
    }else{
      const query=new URLSearchParams({a:a.id,b:b.id});
      const result=obj(await (await response('/editions/compare?'+query)).json());
      if(requested!==mode)return;
      const d=(v:unknown)=>typeof v==='number'&&Number.isFinite(v)?sign(v,2):'Not comparable';
      data=[['Model drift (pp)','—','—',d(result.drift_delta_pct)],['Terminal median','—','—',d(result.terminal_p50_delta)]];
      const changes=result.input_changes;
      if(changes&&typeof changes==='object'){
        for(const [key, change] of Object.entries(changes).slice(0,20)){
          const vals=obj(change), one=vals.old ?? vals.before ?? vals.a, two=vals.new ?? vals.after ?? vals.b;
          const text=(v:unknown)=>v===undefined?'—':JSON.stringify(v).slice(0,140);
          data.push([key,text(one),text(two),'Changed']);
        }
      }
      put('compare-note',result.same_basis===false?'Basis changed; model outputs may not be directly comparable.':'API edition comparison. Values are hypothetical.');
    }
    table(byId('compare-results'),['Metric / assumption','Before','After','Change'],data);
  }catch(e){if(requested===mode)put('compare-note',msg(e));}
}
function download(){
  if(simulationMode!==mode)return;
  const blob=new Blob([JSON.stringify(simulation,null,2)+'\n'],{type:'application/json'});
  const url=URL.createObjectURL(blob), a=document.createElement('a');
  a.href=url;a.download='goldmind-hypothetical-scenario.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),0);
}

function appendStage(text:string){
  if(!text||byId('agent-events').children.length>=20)return;
  const li=document.createElement('li'); li.textContent='› '+text.slice(0,250); byId('agent-events').append(li);
}
async function brief() {
  if(briefAbort)return;
  byId('agent-events').replaceChildren();put('agent-answer','');
  byId('brief-evidence').replaceChildren(); byId('evidence-panel').hidden=true;
  const agentMode=select('agent-mode').value;
  if(mode==='local'){
    if(agentMode==='llm'){put('agent-status','Configured model requires Connected API. Nothing was sent.');return;}
    appendStage('Read active hypothetical assumptions');
    appendStage('Summarize deterministic effects');
    const end=simulation.fan.at(-1)!;
    put('agent-status','Local deterministic brief · no model or network.');
    put('agent-answer',`At month ${end.month}, the illustrative terminal median is ${fmt.format(end.p50)}. Annual model drift is ${sign(simulation.effective_annual_drift_pct,2)}%. This result depends on the chosen input assumptions, is not a market quote, and does not predict actual trading outcomes.`);
    return;
  }
  if(simulationMode!=='server'){
    put('agent-status','Run a connected scenario first. Nothing was sent.');return;
  }
  const ctrl = new AbortController();briefAbort=ctrl;
  button('start-research').disabled=true;button('stop-research').disabled=false;
  put('agent-status',agentMode==='llm'?'Waiting for the configured service model…':'Waiting for the deterministic service…');
  try{
    const r=await response('/agent/research/stream',{
      ...jsonRequest({scenario:simulation.request,mode:agentMode,debate_rounds:1,
        ...(input('research-question').value.trim()?{question:input('research-question').value.trim()}:{}),
      }),
      headers:{'content-type':'application/json',accept:'text/event-stream'},
      signal:AbortSignal.any([ctrl.signal,AbortSignal.timeout(90_000)]),
    });
    if(!r.body||!r.headers.get('content-type')?.includes('text/event-stream'))throw Error('Service did not return an event stream.');
    let finished=false;
    await readEventStream(r.body,frame=>{
      const d=obj(frame.data);
      if(frame.event==='error')throw Error(asText(d.message).slice(0,160)||'The research service reported an error.');
      if(frame.event==='stage')appendStage(asText(d.message)||asText(d.stage)||asText(d.name)||'Research stage completed');
      if(frame.event==='result'){
        const answer=asText(d.answer);if(answer.trim().length===0)throw Error('No research brief text returned.');
        const note=asText(d.disclaimer);
        put('agent-answer',[answer,note].filter(Boolean).join('\n\n').slice(0,18_000));
        const citations=Array.isArray(d.evidence)?d.evidence.slice(0,20):[];
        if(citations.length){
          byId('brief-evidence').replaceChildren(...citations.map(item=>{
            const e=obj(item),li=document.createElement('li');
            li.textContent=[asText(e.title)||asText(e.label),asText(e.source_mode),asText(e.details)]
              .filter(Boolean).join(' · ').slice(0,1200);
            return li;
          }));
          byId('evidence-panel').hidden=false;
        }
        put('agent-status',d.mode==='llm'?'Configured model brief ready.':'Deterministic service brief ready.');finished=true;
      }
    });
    if(!finished)throw Error('Stream ended without a complete brief.');
  }catch(e){put('agent-status',ctrl.signal.aborted?'Cancelled.':msg(e));}
  finally{briefAbort=null;button('start-research').disabled=false;button('stop-research').disabled=true;}
}
for(const item of document.querySelectorAll<HTMLButtonElement>('.nav')){
  item.addEventListener('click',()=>{
    visibleView=item.dataset.view??'lab';
    document.querySelectorAll<HTMLElement>('.view').forEach(el=>{el.hidden=el.id!==visibleView});
    document.querySelectorAll('.nav').forEach(el=>{el.classList.toggle('selected',el===item);el.removeAttribute('aria-current')});
    item.setAttribute('aria-current','page'); if(visibleView==='editions')void loadEditions();
  });
}
select('mode').addEventListener('change',()=>{
  mode=select('mode').value as Mode; runAbort?.abort();briefAbort?.abort();
  if(mode==='local')localRun();
  else{button('export').disabled=true;button('freeze').disabled=true;status('Connected API selected. The chart remains the last labeled result until you run a scenario.');}
  put('freeze-status','');
  if(visibleView==='editions')void loadEditions();
});
document.querySelectorAll<HTMLButtonElement>('[data-preset]').forEach(b=>b.addEventListener('click',()=>preset(b.dataset.preset??'base')));
byId('scenario-form').addEventListener('submit',e=>{e.preventDefault();void processSimulation()});
button('reset').addEventListener('click',()=>preset('base'));
button('freeze').addEventListener('click',()=>void freeze());
button('export').addEventListener('click',download);
button('reload-editions').addEventListener('click',()=>void loadEditions());
button('compare').addEventListener('click',()=>void compareEditions());
button('start-research').addEventListener('click',()=>void brief());
button('stop-research').addEventListener('click',()=>briefAbort?.abort());
if(STATIC_ONLY){
  select('mode').querySelector('[value=server]')?.remove();
  select('agent-mode').querySelector('[value=llm]')?.remove();
  input('research-question').disabled=true;
}
buildSliders();controls.forEach((_,i)=>updateControl(i));render();

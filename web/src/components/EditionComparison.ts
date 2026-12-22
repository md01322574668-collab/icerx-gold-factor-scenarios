import * as api from '../api/client.js';
import {factorLabel,fmt,impact,sign} from '../model.js';
import {asText,obj,validateSimulation} from '../protocol.js';
import type {Edition,Store} from '../state/store.js';
import {byId,button,message,put,select,table} from '../view.js';

const STORAGE='goldmind.local-hypothetical-editions.v2';

function localEditions():Edition[]{
  try{
    const entries:unknown=JSON.parse(localStorage.getItem(STORAGE)??'[]');
    return Array.isArray(entries)?entries.slice(0,12).flatMap((raw:unknown)=>{
      const e=obj(raw),id=asText(e.id),time=asText(e.time);
      try{return id&&time?[{id,time,result:validateSimulation(e.result)}]:[]}catch{return []}
    }):[];
  }catch{return []}
}
function label(ed:Edition){
  const d=new Date(ed.time);
  return ed.id.slice(0,12)+' · '+(Number.isNaN(d.valueOf())?'time unavailable':d.toLocaleString());
}
function localComparison(a:Edition,b:Edition):{note:string;rows:string[][]}{
  if(!a.result||!b.result)throw Error('A local edition is not available.');
  const x=a.result,y=b.result;
  const same=x.request.horizon_months===y.request.horizon_months&&x.request.base_price===y.request.base_price
    &&x.request.base_mode===y.request.base_mode;
  const pairs:[string,number,number][]=[
    ['Horizon (months)',x.request.horizon_months,y.request.horizon_months],
    ['Model drift (%)',x.effective_annual_drift_pct,y.effective_annual_drift_pct],
    ['Annual volatility (%)',x.request.annual_volatility_pct,y.request.annual_volatility_pct],
  ];
  if(same)pairs.push(['Terminal median (index points)',x.fan.at(-1)!.p50,y.fan.at(-1)!.p50]);
  for(const f of x.request.factors){
    const next=y.request.factors.find(n=>n.name===f.name);
    if(next)pairs.push([factorLabel(f.name)+' effect (pp)',impact(f),impact(next)]);
  }
  return {rows:pairs.map(([key,u,v])=>[key,fmt.format(u),fmt.format(v),sign(v-u,2)]),
    note:same?'Illustrative model comparison only.':'Basis changed; terminal medians are not directly comparable.'};
}
function remoteComparison(result:Record<string,unknown>){
  const format=(v:unknown)=>typeof v==='number'&&Number.isFinite(v)?sign(v,2):'Not comparable';
  const rows=[['Model drift (pp)','—','—',format(result.drift_delta_pct)],
    ['Terminal median','—','—',format(result.terminal_p50_delta)]];
  for(const [key,change] of Object.entries(obj(result.input_changes)).slice(0,20)){
    const item=obj(change),one=item.old??item.before??item.a,two=item.new??item.after??item.b;
    const cell=(v:unknown)=>v===undefined?'—':JSON.stringify(v).slice(0,140);
    rows.push([key,cell(one),cell(two),'Changed']);
  }
  return {rows,note:result.same_basis===false?'Basis changed; model outputs may not be directly comparable.':'API edition comparison. Values are hypothetical.'};
}

export function mountEditionComparison(store:Store){
  let loadAbort:AbortController|null=null,compareAbort:AbortController|null=null;
  async function freeze(){
    if(!store.fresh||button('freeze').disabled)return;
    const {mode,result}=store.current;
    button('freeze').disabled=true;put('freeze-status','Freezing the active run…');
    try{
      if(mode==='local'){
        const now=new Date(),id='local-'+(crypto.randomUUID?.()??String(now.valueOf()));
        localStorage.setItem(STORAGE,JSON.stringify([{id,time:now.toISOString(),result},...localEditions()].slice(0,12)));
        put('freeze-status','Illustrative edition saved in this browser.');
      }else{
        const id=await api.freeze(result.request);
        if(store.current.mode===mode)put('freeze-status','API edition stored: '+id.slice(0,24)+'.');
      }
    }catch(e){if(store.current.mode===mode)put('freeze-status','Could not freeze: '+message(e))}
    finally{button('freeze').disabled=!store.fresh}
  }
  async function load(){
    loadAbort?.abort();compareAbort?.abort();
    const ctrl=new AbortController();loadAbort=ctrl;
    const {mode}=store.current;
    try{
      const loaded=mode==='local'?localEditions():await api.listEditions(ctrl.signal);
      if(ctrl.signal.aborted||mode!==store.current.mode)return;
      store.setEditions(loaded);
      put('edition-status',loaded.length?(mode==='local'?'Browser-local illustrative editions.':'API-stored hypothetical editions.'):
        'No saved editions in this mode. Run a scenario and freeze two versions to compare.');
    }catch(e){
      if(ctrl.signal.aborted||mode!==store.current.mode)return;
      store.setEditions([]);put('edition-status',message(e));
    }
    const {editions}=store.current;
    for(const id of ['before','after']){
      const field=select(id);field.replaceChildren(...editions.map(ed=>new Option(label(ed),ed.id)));
      field.disabled=editions.length<2;
    }
    if(editions.length>1)select('before').selectedIndex=1;
    button('compare').disabled=editions.length<2;byId('compare-results').replaceChildren();
    put('compare-note','');
  }
  async function compare(){
    compareAbort?.abort();
    const ctrl=new AbortController();compareAbort=ctrl;
    const {mode,editions}=store.current;
    const a=editions.find(ed=>ed.id===select('before').value),b=editions.find(ed=>ed.id===select('after').value);
    if(!a||!b||a.id===b.id){put('compare-note','Choose two distinct editions.');return}
    try{
      const report=mode==='local'?localComparison(a,b):remoteComparison(await api.compareEditions(a.id,b.id,ctrl.signal));
      if(ctrl.signal.aborted||mode!==store.current.mode)return;
      put('compare-note',report.note);
      table(byId('compare-results'),['Metric / assumption','Before','After','Change'],report.rows);
    }catch(e){if(!ctrl.signal.aborted&&mode===store.current.mode)put('compare-note',message(e))}
  }
  store.subscribe((state,previous)=>{
    if(state.mode!==previous.mode){loadAbort?.abort();compareAbort?.abort();put('freeze-status','')}
    if(state.view==='editions'&&(state.view!==previous.view||state.mode!==previous.mode))void load();
  });
  button('freeze').addEventListener('click',()=>void freeze());
  button('reload-editions').addEventListener('click',()=>void load());
  button('compare').addEventListener('click',()=>void compare());
}

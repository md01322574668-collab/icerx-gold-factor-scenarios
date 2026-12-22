import * as api from '../api/client.js';
import {fmt,sign} from '../model.js';
import {asText,obj} from '../protocol.js';
import type {StreamFrame} from '../protocol.js';
import type {Store} from '../state/store.js';
import {byId,button,input,message,put,select} from '../view.js';

const status=(s:string)=>put('agent-status',s);
function appendStage(text:string){
  if(!text||byId('agent-events').children.length>=20)return;
  const el=document.createElement('li');el.textContent='› '+text.slice(0,250);byId('agent-events').append(el);
}

export function mountResearchStream(store:Store){
  let pending:AbortController|null=null,checkpoint:{token:string;cursor:number}|null=null;
  function controls(){
    button('start-research').disabled=!!pending;button('stop-research').disabled=!pending;
    button('resume-research').hidden=!checkpoint||!!pending;
  }
  function reset(){
    byId('agent-events').replaceChildren();put('agent-answer','');
    byId('brief-evidence').replaceChildren();byId('evidence-panel').hidden=true;
  }
  function local(){
    appendStage('Read active hypothetical assumptions');appendStage('Summarize deterministic effects');
    const {result}=store.current,end=result.fan.at(-1)!;
    status('Local deterministic brief · no model or network.');
    put('agent-answer',`At month ${end.month}, the illustrative terminal median is ${fmt.format(end.p50)}. Annual model drift is ${sign(result.effective_annual_drift_pct,2)}%. This result depends on the chosen input assumptions, is not a market quote, and does not predict actual trading outcomes.`);
  }
  async function run(resume=false){
    if(pending||(resume&&!checkpoint))return;
    const agentMode=select('agent-mode').value==='llm'?'llm':'offline';
    if(!resume){checkpoint=null;controls();reset()}
    if(!store.fresh&&!resume){status('Run the current scenario first. Nothing was sent.');return}
    if(store.current.mode==='local'){
      if(agentMode==='llm'){status('Configured model requires Connected API. Nothing was sent.');return}
      local();return;
    }
    const ctrl=new AbortController();pending=ctrl;store.setResearch('running');controls();
    status(resume?'Resuming the same research stream…':
      agentMode==='llm'?'Waiting for the configured service model…':'Waiting for the deterministic service…');
    let finished=false,serverTerminated=false;
    function handle(frame:StreamFrame){
      if(ctrl.signal.aborted)return;
      if(checkpoint&&frame.id!==undefined){
        if(frame.id<=checkpoint.cursor)return;
        checkpoint.cursor=frame.id;
      }
      const d=obj(frame.data);
      if(frame.event==='error'){
        serverTerminated=true;
        throw Error(asText(d.message).slice(0,160)||'The research service reported an error.');
      }
      if(frame.event==='stage')appendStage(asText(d.message)||asText(d.stage)||asText(d.name)||'Research stage completed');
      if(frame.event!=='result')return;
      const answer=asText(d.answer);
      if(!answer.trim()){serverTerminated=true;throw Error('No research brief text returned.')}
      put('agent-answer',[answer,asText(d.disclaimer)].filter(Boolean).join('\n\n').slice(0,18_000));
      const citations=Array.isArray(d.evidence)?d.evidence.slice(0,20):[];
      if(citations.length){
        byId('brief-evidence').replaceChildren(...citations.map(raw=>{
          const e=obj(raw),li=document.createElement('li');
          li.textContent=[asText(e.title)||asText(e.label),asText(e.source_mode),asText(e.details)]
            .filter(Boolean).join(' · ').slice(0,1200);
          return li;
        }));
        byId('evidence-panel').hidden=false;
      }
      status(d.mode==='llm'?'Configured model brief ready.':'Deterministic service brief ready.');
      finished=true;
    }
    const prior=checkpoint;
    try{
      if(resume&&prior)await api.resumeBrief(prior.token,prior.cursor,ctrl.signal,handle);
      else await api.brief(store.current.result.request,agentMode,input('research-question').value,ctrl.signal,handle,
        token=>{if(!ctrl.signal.aborted)checkpoint={token,cursor:0}});
      if(!finished)throw Error('Stream ended without a complete brief.');
      checkpoint=null;
    }catch(e){
      const detail=message(e);
      if(ctrl.signal.aborted||serverTerminated||/HTTP (404|422)\./.test(detail))checkpoint=null;
      status(ctrl.signal.aborted?'Cancelled.':checkpoint?detail+' Resume the same run if still available.':detail);
    }finally{pending=null;store.setResearch('idle');controls()}
  }
  button('start-research').addEventListener('click',()=>void run());
  button('resume-research').addEventListener('click',()=>void run(true));
  button('stop-research').addEventListener('click',()=>pending?.abort());
  store.subscribe((state,previous)=>{
    if(state.mode!==previous.mode){
      checkpoint=null;pending?.abort();controls();
    }
  });
  controls();
}

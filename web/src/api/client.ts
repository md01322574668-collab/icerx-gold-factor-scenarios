import type {Scenario} from '../model.js';
import type {Edition} from '../state/store.js';
import {asText,obj,readEventStream,validateSimulation} from '../protocol.js';
import type {StreamFrame} from '../protocol.js';

const BASE=(import.meta.env.VITE_API_BASE||'/api/v2').replace(/\/$/,'');
export const STATIC_ONLY=import.meta.env.VITE_STATIC_DEMO==='true';

async function call(path:string,init:RequestInit={},timeout=60_000) {
  // Fails before making a request even if a caller is reachable in the static build.
  if(STATIC_ONLY) throw Error('This static build is local-only.');
  const headers=new Headers(init.headers);
  if(!headers.has('accept'))headers.set('accept','application/json');
  const deadline=AbortSignal.timeout(timeout);
  const signal=init.signal?AbortSignal.any([init.signal,deadline]):deadline;
  const response=await fetch(BASE+path,{...init,headers,signal,redirect:'error'});
  if(!response.ok)throw Error('Research service returned HTTP '+response.status+'.');
  return response;
}
function post(body:unknown,accept='application/json'):RequestInit{
  return {method:'POST',headers:{'content-type':'application/json',accept},body:JSON.stringify(body)};
}
export async function simulate(scenario:Scenario,signal:AbortSignal){
  const response=await call('/scenarios/simulate',{...post(scenario),signal});
  return validateSimulation(await response.json());
}
export async function freeze(scenario:Scenario){
  const receipt=obj(await (await call('/editions',post({scenario}))).json());
  const id=asText(receipt.edition_id);
  if(!id)throw Error('Malformed edition receipt.');
  return id;
}
export async function listEditions(signal:AbortSignal):Promise<Edition[]>{
  const raw:unknown=await (await call('/editions',{signal})).json();
  if(!Array.isArray(raw))throw Error('Malformed edition listing.');
  return raw.slice(0,100).flatMap(value=>{
    const item=obj(value),id=asText(item.edition_id),time=asText(item.created_at);
    return id&&time?[{id,time}]:[];
  });
}
export async function compareEditions(a:string,b:string,signal:AbortSignal){
  return obj(await (await call('/editions/compare?'+new URLSearchParams({a,b}),{signal})).json());
}
const CHECKPOINT=/^[A-Za-z0-9_-]{32}$/;
const STREAM='/agent/research/stream';
async function consume(response:Response, onFrame:(frame:StreamFrame)=>void){
  if(!response.body||!response.headers.get('content-type')?.includes('text/event-stream'))
    throw Error('Service did not return an event stream.');
  await readEventStream(response.body,onFrame);
}
export type BriefLanguage='en'|'zh';
export type BriefContext='none'|'illustrative_news'|'official_news';
export async function brief(scenario:Scenario,mode:'offline'|'llm',question:string,language:BriefLanguage,
                            context:BriefContext,signal:AbortSignal,
                            onFrame:(frame:StreamFrame)=>void,onCheckpoint:(token:string)=>void){
  const response=await call(STREAM,{
    ...post({scenario,mode,language,context,debate_rounds:1,retain_checkpoint:true,...(question.trim()?{question:question.trim()}: {})},'text/event-stream'),
    signal,
  },90_000);
  const token=response.headers.get('X-GoldMind-Checkpoint');
  if(token&&CHECKPOINT.test(token))onCheckpoint(token);
  await consume(response,onFrame);
}
export async function resumeBrief(token:string,cursor:number,signal:AbortSignal,onFrame:(frame:StreamFrame)=>void){
  if(!CHECKPOINT.test(token)||!Number.isSafeInteger(cursor)||cursor<0)throw Error('Invalid checkpoint cursor.');
  const response=await call(STREAM,{headers:{accept:'text/event-stream','X-GoldMind-Checkpoint':token,
    'Last-Event-ID':String(cursor)},signal},90_000);
  await consume(response,onFrame);
}

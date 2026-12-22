import {asText,obj} from './protocol.js';

export interface Metrics {
  sample_count:number;
  mape_pct:number|null;
  interval_coverage_pct:number|null;
  directional_accuracy_pct:number|null;
}
export interface Cohort extends Metrics {
  series_id:string;
  source:string;
  unit:string;
  currency:string;
  basis:string;
}
export interface PublicScorecard extends Metrics {
  schema_version:1;
  mode:'prospective_scenario_scorecard';
  status:'no_scored_observations'|'available';
  horizon:string;
  observation_mode:'not_configured'|'operator_supplied_unverified';
  as_of:string;
  observations_sha256:string|null;
  registered_count:number;
  pending_count:number;
  missing_count:number;
  limitations:string[];
  cohorts:Cohort[];
}
const count=(x:unknown):x is number=>typeof x==='number'&&Number.isSafeInteger(x)&&x>=0;
const metric=(x:unknown,max:number):x is number|null=>x===null||(typeof x==='number'&&Number.isFinite(x)&&x>=0&&x<=max);
const label=(x:unknown):x is string=>typeof x==='string'&&x.trim().length>0&&x.length<=500;
function metrics(v:Record<string,unknown>):Metrics {
  if(!count(v.sample_count)||!metric(v.mape_pct,Number.MAX_VALUE)||!metric(v.interval_coverage_pct,100)||
     !metric(v.directional_accuracy_pct,100))throw Error('Invalid scorecard metrics.');
  if(v.sample_count===0 && [v.mape_pct,v.interval_coverage_pct,v.directional_accuracy_pct].some(x=>x!==null))
    throw Error('Unmeasured metrics must be null.');
  return {sample_count:v.sample_count,mape_pct:v.mape_pct,interval_coverage_pct:v.interval_coverage_pct,
    directional_accuracy_pct:v.directional_accuracy_pct};
}
/** Validate the deliberately published snapshot; malformed data must never turn
 * into an apparently empty or successful performance history. */
export function validateScorecard(raw:unknown):PublicScorecard {
  const v=obj(raw);
  if(v.schema_version!==1||v.mode!=='prospective_scenario_scorecard'||
    (v.observation_mode!=='not_configured'&&v.observation_mode!=='operator_supplied_unverified')||
    typeof v.as_of!=='string'||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|\+00:00)$/.test(v.as_of)||!Number.isFinite(Date.parse(v.as_of))||
    (v.observation_mode==='not_configured'?v.observations_sha256!==null:typeof v.observations_sha256!=='string'||!/^([0-9a-f]{64})$/.test(v.observations_sha256))||
    (v.status!=='no_scored_observations'&&v.status!=='available')||!/^\d{1,4}d$/.test(asText(v.horizon))||
    Number(asText(v.horizon).slice(0,-1))<30||Number(asText(v.horizon).slice(0,-1))>1800||Number(asText(v.horizon).slice(0,-1))%30!==0||
    !count(v.registered_count)||!count(v.pending_count)||!count(v.missing_count)||
    !Array.isArray(v.limitations)||v.limitations.length>50||!v.limitations.every(label)||
    !Array.isArray(v.cohorts)||v.cohorts.length>500)throw Error('Invalid public scorecard snapshot.');
  const summary=metrics(v);
  if((v.status==='no_scored_observations')!==(summary.sample_count===0)||
    (v.observation_mode==='not_configured'&&summary.sample_count!==0)||
    summary.sample_count+v.pending_count+v.missing_count>v.registered_count)
    throw Error('Inconsistent public scorecard counts.');
  const seen=new Set<string>();
  const cohorts=v.cohorts.map((rawCohort:unknown):Cohort=>{
    const c=obj(rawCohort);
    if(!label(c.series_id)||!label(c.source)||!label(c.unit)||!label(c.currency)||!label(c.basis))
      throw Error('Invalid scorecard cohort.');
    const key=JSON.stringify([c.series_id,c.source,c.unit,c.currency,c.basis]);
    if(seen.has(key))throw Error('Duplicate scorecard cohort.');
    seen.add(key);
    return {series_id:c.series_id,source:c.source,unit:c.unit,currency:c.currency,basis:c.basis,...metrics(c)};
  });
  if(cohorts.reduce((n,c)=>n+c.sample_count,0)!==summary.sample_count)
    throw Error('Scorecard cohort counts differ from total.');
  const scored=cohorts.filter(c=>c.sample_count>0);
  for(const name of ['mape_pct','interval_coverage_pct','directional_accuracy_pct'] as const){
    if((scored.length>1&&summary[name]!==null)||(scored.length===1&&summary[name]!==scored[0][name]))
      throw Error('Scorecard aggregate metrics do not match comparable cohorts.');
  }
  return {schema_version:1,mode:v.mode,status:v.status,horizon:asText(v.horizon),
    observation_mode:v.observation_mode,as_of:v.as_of,observations_sha256:v.observations_sha256 as string|null,...summary,
    registered_count:v.registered_count,pending_count:v.pending_count,missing_count:v.missing_count,
    limitations:v.limitations,cohorts};
}
export const displayMetric=(value:number|null)=>value===null?'—':new Intl.NumberFormat('en-US',{
  minimumFractionDigits:1,maximumFractionDigits:1,
}).format(value)+'%';

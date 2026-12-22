import snapshot from '../scorecard.json';
import {displayMetric,validateScorecard} from '../scorecard.js';
import {byId,put,table} from '../view.js';

/** The public snapshot is bundled at build time. No market request or implicit
 * forecast registration is made by either browser build. */
export function mountPublicScorecard(){
  try{
    const s=validateScorecard(snapshot);
    put('scorecard-horizon',s.horizon+' target');
    put('scorecard-as-of',s.as_of.slice(0,16).replace('T',' ')+' UTC · '+(s.observation_mode==='not_configured'?'No observation source configured':'Operator-supplied observations · not independently verified'));
    put('scorecard-status',s.status==='no_scored_observations'?'No scored observations':'Scored observations available');
    put('scorecard-count',String(s.sample_count));
    put('scorecard-mape',displayMetric(s.mape_pct));
    put('scorecard-coverage',displayMetric(s.interval_coverage_pct));
    put('scorecard-direction',displayMetric(s.directional_accuracy_pct));
    put('scorecard-counts',`${s.registered_count} registered · ${s.pending_count} pending · ${s.missing_count} missing target observations`);
    byId('scorecard-limitations').replaceChildren(...s.limitations.map(text=>{
      const item=document.createElement('li');item.textContent=text;return item;
    }));
    if(s.cohorts.length){
      table(byId('scorecard-cohorts'),['Series','Source','Unit','Currency','Basis','Scored','MAPE','90% band coverage','Direction match'],
        s.cohorts.map(c=>[c.series_id,c.source,c.unit,c.currency,c.basis,String(c.sample_count),
          displayMetric(c.mape_pct),displayMetric(c.interval_coverage_pct),displayMetric(c.directional_accuracy_pct)]));
      byId('scorecard-cohorts').hidden=false;
      if(s.sample_count>0&&s.mape_pct===null)put('scorecard-status','Scored observations available · see cohort results');
    }
  }catch{
    // Keep all metrics as dashes. Invalid publication does not imply zero samples.
    put('scorecard-status','Public scorecard unavailable');
    put('scorecard-counts','The bundled snapshot did not pass validation. No performance metrics are shown.');
  }
}

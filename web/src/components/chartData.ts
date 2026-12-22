/** Shared model-to-chart projection used by both the static SVG and connected
 * ECharts renderers. Rendering choices cannot change the accessible data. */
import {factorLabel,fmt,impact,sign} from '../model.js';
import type {Simulation} from '../model.js';

export type WaterfallStep={label:string;from:number;to:number;effect:number;total:boolean};
export function waterfallRows(sim:Simulation):WaterfallStep[]{
  const initial=sim.request.annual_drift_pct;
  const rows:WaterfallStep[]=[{label:'Baseline',from:0,to:initial,effect:initial,total:true}];
  let drift=initial;
  for(const factor of sim.request.factors){
    const effect=impact(factor);
    rows.push({label:factorLabel(factor.name),from:drift,to:drift+effect,effect,total:false});
    drift+=effect;
  }
  rows.push({label:'Effective drift',from:0,to:drift,effect:drift,total:true});
  return rows;
}
export const FAN_HEADERS=['Month','P05','P25','P50','P75','P95'];
export const WATERFALL_HEADERS=['Step','From','To','Effect (pp)'];
export const fanTable=(sim:Simulation)=>sim.fan.map(p=>[String(p.month),...[p.p05,p.p25,p.p50,p.p75,p.p95].map(v=>fmt.format(v))]);
export const waterfallTable=(rows:WaterfallStep[])=>rows.map(row=>[row.label,sign(row.from,2)+'%',sign(row.to,2)+'%',sign(row.effect,2)]);

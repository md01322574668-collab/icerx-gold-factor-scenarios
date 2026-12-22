import type {CustomSeriesOption} from 'echarts/charts';
import {factorLabel,impact,sign} from '../model.js';
import type {Simulation} from '../model.js';
import {byId,table} from '../view.js';
import {font,gridColor,highlight,hoveredIndex,mount,muted} from './charts.js';

type Step={label:string;from:number;to:number;effect:number;total:boolean};
export function factorWaterfall(){
  const chart=mount(byId('contributions'));
  return (sim:Simulation)=>{
    const initial=sim.request.annual_drift_pct;
    const rows:Step[]=[{label:'Baseline',from:0,to:initial,effect:initial,total:true}];
    let drift=initial;
    for(const factor of sim.request.factors){
      const effect=impact(factor);
      rows.push({label:factorLabel(factor.name),from:drift,to:drift+effect,effect,total:false});
      drift+=effect;
    }
    rows.push({label:'Effective drift',from:0,to:drift,effect:drift,total:true});
    const renderItem:NonNullable<CustomSeriesOption["renderItem"]>=(_params,api)=>{
      const i=Number(api.value(0)),from=Number(api.value(1)),to=Number(api.value(2));
      const a=api.coord([from,i]),b=api.coord([to,i]);
      const width=Math.max(2,Math.abs(b[0]-a[0])),size=api.size?.([0,1]);
      const height=Array.isArray(size)?Math.max(6,Math.min(14,Math.abs(size[1])*.54)):11;
      return {
        type:'rect',shape:{x:Math.min(a[0],b[0]),y:a[1]-height/2,width,height,r:2},
        style:{fill:rows[i].total?'#bfdbb2':to>=from?highlight:'#f49d8c'},
      };
    };
    chart.setOption({
      animation:false,textStyle:{fontFamily:font,color:muted,fontSize:10},
      grid:{left:94,right:14,top:7,bottom:25},
      xAxis:{type:'value',axisLabel:{color:muted,formatter:(v:number)=>sign(v)+'%'},splitLine:{lineStyle:{color:gridColor,type:'dashed'}}},
      yAxis:{type:'category',inverse:true,data:rows.map(r=>r.label),
        axisLabel:{color:muted,width:81,overflow:'truncate'},axisTick:{show:false},axisLine:{show:false}},
      tooltip:{trigger:'item',triggerOn:'mousemove|click',confine:true,backgroundColor:'#20211a',
        borderColor:'#625539',textStyle:{color:'#f1ede3',fontSize:11},
        formatter:(p:unknown)=>{
          const row=rows[hoveredIndex(p)];
          // Numeric model data only in tooltip HTML; external factor labels stay DOM text.
          return row?`Effect: ${sign(row.effect,2)} pp<br>From ${sign(row.from,2)}% to ${sign(row.to,2)}%`:'';
        }},
      series:[{type:'custom',renderItem,encode:{x:[1,2],y:0},data:rows.map((r,i)=>[i,r.from,r.to])}],
    },{notMerge:true});
    table(byId('contributions-table'),['Step','From','To','Effect (pp)'],
        rows.map(row=>[row.label,sign(row.from,2)+'%',sign(row.to,2)+'%',sign(row.effect,2)]));
  };
}

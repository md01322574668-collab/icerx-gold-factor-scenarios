import type {Simulation} from '../model.js';
import {fmt} from '../model.js';
import {byId,button,table} from '../view.js';
import {font, gridColor, highlight, hoveredIndex, mount, muted} from './charts.js';

export function priceFanChart() {
  const chart=mount(byId('fan'));
  button('fan-reset').addEventListener('click',()=>chart.dispatchAction({type:'dataZoom',start:0,end:100}));
  button('fan-focus').addEventListener('click',()=>chart.dispatchAction({type:'dataZoom',
    startValue:Math.max(0,months-6),endValue:months}));
  let months=0;
  return (sim:Simulation)=>{
    months=sim.request.horizon_months;
    const stack=(name:string,values:number[],color:string)=>({
      name,type:'line',stack:'envelope',symbol:'none',data:values,
      lineStyle:{width:0},areaStyle:{color,opacity:1},silent:true,emphasis:{disabled:true},
    });
    const min=Math.max(0,Math.min(...sim.fan.map(p=>p.p05)));
    const max=Math.max(...sim.fan.map(p=>p.p95));
    const padding=Math.max(1,(max-min)*.07);
    chart.setOption({
      animation:false,textStyle:{fontFamily:font,color:muted,fontSize:11},
      grid:{left:54,right:15,top:20,bottom:35},
      xAxis:{type:'category',boundaryGap:false,data:sim.fan.map(p=>'M'+p.month),
        axisLine:{lineStyle:{color:gridColor}},axisLabel:{color:muted,hideOverlap:true}},
      yAxis:{type:'value',min:Math.max(0,min-padding),max:max+padding,
        axisLabel:{color:muted,formatter:(v:number)=>fmt.format(v)},
        splitLine:{lineStyle:{color:gridColor,type:'dashed'}}},
      dataZoom:[{type:'inside',filterMode:'none',zoomOnMouseWheel:'ctrl',moveOnMouseWheel:false,preventDefaultMouseMove:false}],
      tooltip:{trigger:'axis',triggerOn:'mousemove|click',confine:true,backgroundColor:'#20211a',borderColor:'#625539',
        textStyle:{color:'#f1ede3',fontSize:11},axisPointer:{type:'cross'},
        formatter:(p:unknown)=>{
          const row=sim.fan[hoveredIndex(p)];
          return row?`<strong>Month ${row.month}</strong><br>P05: ${fmt.format(row.p05)} · P25: ${fmt.format(row.p25)}<br>Median: ${fmt.format(row.p50)}<br>P75: ${fmt.format(row.p75)} · P95: ${fmt.format(row.p95)}`:'';
      }},
      series:[
        stack('Floor',sim.fan.map(p=>p.p05),'transparent'),
        stack('P05–P25',sim.fan.map(p=>p.p25-p.p05),'#584928'),
        stack('P25–P75',sim.fan.map(p=>p.p75-p.p25),'#8b6b31'),
        stack('P75–P95',sim.fan.map(p=>p.p95-p.p75),'#584928'),
        {name:'Median',type:'line',data:sim.fan.map(p=>p.p50),symbol:'none',z:5,lineStyle:{color:highlight,width:2.4}},
      ],
    },{notMerge:true});
    table(byId('fan-table'),['Month','P05','P25','P50','P75','P95'],
        sim.fan.map(p=>[String(p.month),...[p.p05,p.p25,p.p50,p.p75,p.p95].map(v=>fmt.format(v))]));
  };
}

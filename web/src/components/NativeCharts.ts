/** Compact, dependency-free SVG renderer for the static Pages edition.
 * The connected terminal still uses its lazily-loaded ECharts renderer.
 * Both render the same typed Simulation and expose the full underlying tables.
 */
import type {FanPoint,Simulation} from '../model.js';
import {factorLabel,fmt,impact,sign} from '../model.js';
import {byId,button,table} from '../view.js';

const NS='http://www.w3.org/2000/svg';
const colors={muted:'#bcb9ad',grid:'#3b3c33',highlight:'#f3cc77',positive:'#bfdbb2',negative:'#f49d8c'};
function svg<K extends keyof SVGElementTagNameMap>(tag:K,attrs:Record<string, string|number>={}){
  const el=document.createElementNS(NS,tag);
  for(const [k,v] of Object.entries(attrs))el.setAttribute(k,String(v));
  return el;
}
function line(parent:SVGElement,x1:number,y1:number,x2:number,y2:number,stroke=colors.grid,dash=''){
  parent.append(svg('line',{x1,y1,x2,y2,stroke,...(dash?{'stroke-dasharray':dash}:{})}));
}
function label(parent:SVGElement,x:number,y:number,value:string,anchor='middle',size=10){
  const node=svg('text',{x,y,'text-anchor':anchor,'font-size':size,
    'font-family':'SFMono-Regular, Consolas, monospace',fill:colors.muted});
  node.textContent=value;parent.append(node);
}
function stage(target:HTMLElement){
  const w=Math.max(220,target.clientWidth),h=Math.max(140,target.clientHeight);
  const plot=svg('svg',{viewBox:`0 0 ${w} ${h}`,width:w,height:h,'aria-hidden':'true'});
  const tip=document.createElement('div');tip.className='native-chart-tip';tip.hidden=true;
  target.replaceChildren(plot,tip);
  return {w,h,plot,tip};
}
function tooltip(tip:HTMLElement,target:HTMLElement,title:string,details:string[],x:number,y:number){
  const head=document.createElement('strong');head.textContent=title;
  tip.replaceChildren(head,...details.map(text=>{
    const row=document.createElement('div');row.textContent=text;return row;
  }));
  tip.hidden=false;
  tip.style.left=Math.max(2,Math.min(target.clientWidth-tip.offsetWidth-2,x+10))+'px';
  tip.style.top=Math.max(2,Math.min(target.clientHeight-tip.offsetHeight-2,y+8))+'px';
}
function resize(target:HTMLElement,draw:()=>void){
  let prevW=0,prevH=0;
  const observer=new ResizeObserver(()=>{
    const w=target.clientWidth,h=target.clientHeight;
    if(w>0&&h>0&&(w!==prevW||h!==prevH)){prevW=w;prevH=h;draw()}
  });
  observer.observe(target);
}
type Step={label:string;from:number;to:number;effect:number;total:boolean};
export function priceFanChart(){
  const target=byId('fan');
  let sim:Simulation|undefined,first=0,last=0;
  function draw(){
    if(!sim||!target.clientWidth||!target.clientHeight)return;
    const visible=sim.fan.slice(first,last+1);
    const {w,h,plot,tip}=stage(target);
    const left=47,right=w-12,top=12,bottom=h-28;
    const min=Math.min(...visible.map(row=>row.p05)),max=Math.max(...visible.map(row=>row.p95));
    const pad=Math.max(1,(max-min)*.07),lo=Math.max(0,min-pad),hi=max+pad;
    const x=(i:number)=>left+(right-left)*i/Math.max(1,visible.length-1);
    const y=(v:number)=>bottom-(v-lo)/(hi-lo)*(bottom-top);
    for(let i=0;i<=4;i++){
      const v=lo+(hi-lo)*i/4,yy=y(v);
      line(plot,left,yy,right,yy,colors.grid,'3 3');label(plot,left-5,yy+3,fmt.format(v),'end');
    }
    const every=Math.max(1,Math.ceil((visible.length-1)/Math.max(2,Math.floor((right-left)/44))));
    for(let i=0;i<visible.length;i++){
      if(i%every===0||i===visible.length-1)label(plot,x(i),bottom+15,'M'+visible[i].month);
    }
    const polygon=(low:keyof FanPoint,high:keyof FanPoint,color:string)=>{
      const path=visible.map((row,i)=>[x(i),y(row[high])]);
      path.push(...visible.map((row,i)=>[x(i),y(row[low])]).reverse());
      plot.append(svg('polygon',{points:path.map(point=>point.join(',')).join(' '),fill:color}));
    };
    polygon('p05','p95','#584928');polygon('p25','p75','#8b6b31');
    plot.append(svg('polyline',{points:visible.map((row,i)=>x(i)+','+y(row.p50)).join(' '),
      fill:'none',stroke:colors.highlight,'stroke-width':2.4,'stroke-linejoin':'round'}));
    line(plot,left,bottom,right,bottom);
    const guide=svg('line',{y1:top,y2:bottom,stroke:colors.muted,'stroke-dasharray':'3 3',visibility:'hidden'});
    plot.append(guide);
    function inspect(e:PointerEvent){
      const r=target.getBoundingClientRect(),xx=e.clientX-r.left,yy=e.clientY-r.top;
      const i=Math.max(0,Math.min(visible.length-1,Math.round((xx-left)/(right-left)*(visible.length-1))));
      const row=visible[i];
      guide.setAttribute('x1',String(x(i)));guide.setAttribute('x2',String(x(i)));
      guide.setAttribute('visibility','visible');
      tooltip(tip,target,'Month '+row.month,[`P05: ${fmt.format(row.p05)} · P25: ${fmt.format(row.p25)}`,
        'Median: '+fmt.format(row.p50),`P75: ${fmt.format(row.p75)} · P95: ${fmt.format(row.p95)}`],xx,yy);
    }
    plot.addEventListener('pointermove',inspect);
    plot.addEventListener('pointerdown',inspect);
    plot.addEventListener('pointerleave',()=>{tip.hidden=true;guide.setAttribute('visibility','hidden')});
  }
  button('fan-reset').addEventListener('click',()=>{if(sim){first=0;last=sim.fan.length-1;draw()}});
  button('fan-focus').addEventListener('click',()=>{if(sim){last=sim.fan.length-1;first=Math.max(0,last-6);draw()}});
  target.addEventListener('wheel',e=>{
    if(!e.ctrlKey||!sim)return;
    e.preventDefault();
    const n=sim.fan.length,span=last-first;
    const next=Math.max(Math.min(2,n-1),Math.min(n-1,span+(e.deltaY>0?2:-2)));
    const frac=Math.max(0,Math.min(1,(e.clientX-target.getBoundingClientRect().left-47)/Math.max(1,target.clientWidth-59)));
    const anchor=first+span*frac;
    first=Math.max(0,Math.min(n-1-next,Math.round(anchor-next*frac)));
    last=first+next;draw();
  },{passive:false});
  resize(target,draw);
  return (value:Simulation)=>{
    sim=value;first=0;last=value.fan.length-1;
    table(byId('fan-table'),['Month','P05','P25','P50','P75','P95'],
      value.fan.map(p=>[String(p.month),...[p.p05,p.p25,p.p50,p.p75,p.p95].map(v=>fmt.format(v))]));
    draw();
  };
}
export function factorWaterfall(){
  const target=byId('contributions');
  let rows:Step[]=[];
  function draw(){
    if(!rows.length||!target.clientWidth||!target.clientHeight)return;
    const {w,h,plot,tip}=stage(target),left=w<300?83:100,right=w-13,top=8,bottom=h-25;
    const min=Math.min(0,...rows.flatMap(row=>[row.from,row.to])),max=Math.max(0,...rows.flatMap(row=>[row.from,row.to]));
    const pad=Math.max(.24,(max-min)*.09),lo=min-pad,hi=max+pad;
    const scale=(v:number)=>left+(right-left)*(v-lo)/(hi-lo);
    const pitch=(bottom-top)/rows.length;
    const barHeight=Math.min(14,Math.max(6,pitch*.56));
    for(let i=0;i<=3;i++){
      const at=lo+(hi-lo)*i/3,xx=scale(at);
      line(plot,xx,top,xx,bottom,colors.grid,'3 3');
      label(plot,xx,bottom+15,sign(at)+'%');
    }
    line(plot,scale(0),top,scale(0),bottom,'#6c675b');
    for(const [i,row] of rows.entries()){
      const y=top+(i+.5)*pitch,a=scale(row.from),b=scale(row.to);
      const short=row.label.length>(w<300?15:18)?row.label.slice(0,w<300?14:17)+'…':row.label;
      label(plot,left-6,y+3,short,'end',9);
      const rect=svg('rect',{x:Math.min(a,b),y:y-barHeight/2,width:Math.max(2,Math.abs(b-a)),height:barHeight,
        rx:2,fill:row.total?colors.positive:row.to>=row.from?colors.highlight:colors.negative});
      plot.append(rect);
    }
    function inspect(e:PointerEvent){
      const rect=target.getBoundingClientRect(),x=e.clientX-rect.left,y=e.clientY-rect.top;
      const row=rows[Math.max(0,Math.min(rows.length-1,Math.floor((y-top)/pitch)))];
      tooltip(tip,target,row.label,[`Effect: ${sign(row.effect,2)} pp`,
        `From ${sign(row.from,2)}% to ${sign(row.to,2)}%`],x,y);
    }
    plot.addEventListener('pointermove',inspect);plot.addEventListener('pointerdown',inspect);
    plot.addEventListener('pointerleave',()=>{tip.hidden=true});
  }
  resize(target,draw);
  return (sim:Simulation)=>{
    const initial=sim.request.annual_drift_pct;
    rows=[{label:'Baseline',from:0,to:initial,effect:initial,total:true}];
    let drift=initial;
    for(const factor of sim.request.factors){
      const effect=impact(factor);
      rows.push({label:factorLabel(factor.name),from:drift,to:drift+effect,effect,total:false});drift+=effect;
    }
    rows.push({label:'Effective drift',from:0,to:drift,effect:drift,total:true});
    table(byId('contributions-table'),['Step','From','To','Effect (pp)'],
      rows.map(row=>[row.label,sign(row.from,2)+'%',sign(row.to,2)+'%',sign(row.effect,2)]));
    draw();
  };
}

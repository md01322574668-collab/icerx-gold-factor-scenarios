import {simulate} from '../api/client.js';
import {DEFAULT,demoSimulation,factorLabel,fmt,sign} from '../model.js';
import type {Scenario,Simulation} from '../model.js';
import type {Store} from '../state/store.js';
import {byId,button,input,message,put} from '../view.js';

interface Range {
  label:string; min:number; max:number; step:number; unit:string;
  get(s:Scenario):number; set(s:Scenario,v:number):void;
}
const controls:Range[]=[
  {label:'Horizon',min:1,max:36,step:1,unit:' mo',get:s=>s.horizon_months,set:(s,v)=>{s.horizon_months=v}},
  {label:'Baseline drift',min:-12,max:18,step:.5,unit:'%',get:s=>s.annual_drift_pct,set:(s,v)=>{s.annual_drift_pct=v}},
  {label:'Annual volatility',min:1,max:40,step:1,unit:'%',get:s=>s.annual_volatility_pct,set:(s,v)=>{s.annual_volatility_pct=v}},
  ...DEFAULT.factors.map((f,i):Range=>({label:factorLabel(f.name)+' shock',min:-5,max:5,step:.1,unit:'%',
    get:s=>s.factors[i].shock_pct,set:(s,v)=>{s.factors[i].shock_pct=v}})),
];

export function mountScenarioLab(store:Store){
  let drawFan:((value:Simulation)=>void)|undefined,drawWaterfall:((value:Simulation)=>void)|undefined;
  let pending:number|undefined,runAbort:AbortController|null=null;
  const status=(value:string)=>put('run-status',value);
  const sync=()=>{
    const disabled=!store.fresh||!!runAbort;
    button('export').disabled=disabled;
    button('freeze').disabled=disabled;
  };
  const localRun=()=>{
    if(pending!==undefined){clearTimeout(pending);pending=undefined}
    const {scenario,revision}=store.current;
    store.submit(demoSimulation(scenario),'local',revision);
    status('Local simulation updated · no network.');
  };
  function schedule(){
    sync();
    if(store.current.mode==='server'){
      status('Inputs changed. Select Run scenario to compute via the API.');
      return;
    }
    if(pending!==undefined)clearTimeout(pending);
    pending=window.setTimeout(localRun,140);
  }
  function sliders(){
    for(const [i,c] of controls.entries()){
      const holder=document.createElement('div');holder.className='slider';
      const top=document.createElement('div');top.className='slider-head';
      const label=document.createElement('label');label.htmlFor='slider-'+i;label.textContent=c.label;
      const output=document.createElement('output');output.id='output-'+i;output.htmlFor.add(label.htmlFor);
      const range=document.createElement('input');range.type='range';range.id=label.htmlFor;
      range.min=String(c.min);range.max=String(c.max);range.step=String(c.step);
      range.addEventListener('input',()=>{
        store.changeAssumptions(s=>c.set(s,Number(range.value)));updateControl(i);schedule();
      });
      top.append(label,output);holder.append(top,range);byId('sliders').append(holder);
    }
  }
  function updateControl(i:number){
    const c=controls[i],value=c.get(store.current.scenario);
    input('slider-'+i).value=String(value);put('output-'+i,value+c.unit);
  }
  function render(){
    const {result,resultMode}=store.current,end=result.fan.at(-1)!;
    put('median',fmt.format(end.p50));put('drift',sign(result.effective_annual_drift_pct,2)+'%');
    put('band',fmt.format(end.p05)+' – '+fmt.format(end.p95));
    put('chart-mode',resultMode==='local'?'Local simulation':'API simulation');
    put('method',result.algorithm+(result.run_sha256?' · SHA-256 '+result.run_sha256.slice(0,12)+'…':' · Generated on this device'));
    byId('limitations').replaceChildren(...result.limitations.slice(0,6).map(s=>{
      const li=document.createElement('li');li.textContent=s;return li;
    }));
    drawFan?.(result);drawWaterfall?.(result);sync();
  }
  async function run(){
    if(store.current.mode==='local'){localRun();return}
    runAbort?.abort();const ctrl=new AbortController();runAbort=ctrl;
    const {revision,scenario}=store.current;
    button('run').disabled=true;sync();status('Computing with the connected API…');
    try{
      const result=await simulate(scenario,ctrl.signal);
      if(ctrl.signal.aborted)return;
      if(!store.submit(result,'server',revision)){
        status('Inputs changed during the run. Run again to use the new assumptions.');
        return;
      }
      status('API simulation ready. Not an observed market value.');
    }catch(e){if(!ctrl.signal.aborted)status(message(e)+' No local result was substituted.')}
    finally{if(runAbort===ctrl){runAbort=null;button('run').disabled=false;sync()}}
  }
  function preset(name:string){
    store.changeAssumptions(s=>{
      Object.assign(s,structuredClone(DEFAULT));
      if(name==='easing'){s.factors[0].shock_pct=-2;s.factors[1].shock_pct=-1.4;s.annual_volatility_pct=18}
      if(name==='tight'){s.factors[0].shock_pct=2;s.factors[1].shock_pct=2.2;s.annual_volatility_pct=22}
    });
    controls.forEach((_,i)=>updateControl(i));schedule();
  }
  function download(){
    if(!store.fresh)return;
    const url=URL.createObjectURL(new Blob([JSON.stringify(store.current.result,null,2)+'\n'],{type:'application/json'}));
    const a=document.createElement('a');a.href=url;a.download='goldmind-hypothetical-scenario.json';
    a.click();setTimeout(()=>URL.revokeObjectURL(url),0);
  }
  sliders();controls.forEach((_,i)=>updateControl(i));render();
  // The public Pages build excludes the optional heavy ECharts engine at
  // compile time. The connected terminal keeps the same ECharts interactions.
  async function loadCharts(){
    if(import.meta.env.VITE_STATIC_DEMO==='true'){
      const native=await import('./NativeCharts.js');
      drawFan=native.priceFanChart();drawWaterfall=native.factorWaterfall();
    }else{
      try{
        const [fan,waterfall]=await Promise.all([import('./connected/PriceFanChart.js'),import('./connected/FactorWaterfall.js')]);
        drawFan=fan.priceFanChart();drawWaterfall=waterfall.factorWaterfall();
      }catch{
        const native=await import('./NativeCharts.js');
        drawFan=native.priceFanChart();drawWaterfall=native.factorWaterfall();
      }
    }
    render();
  }
  void loadCharts().catch(()=>{put('chart-mode','Charts unavailable');status('Chart rendering could not start. Model export remains available.');});

  for(const b of document.querySelectorAll<HTMLButtonElement>('[data-preset]')){
    b.addEventListener('click',()=>preset(b.dataset.preset??'base'));
  }
  byId('scenario-form').addEventListener('submit',event=>{event.preventDefault();void run()});
  button('reset').addEventListener('click',()=>preset('base'));
  button('export').addEventListener('click',download);
  store.subscribe((state,previous)=>{
    if(state.result!==previous.result)render();
    if(state.mode!==previous.mode){
      if(pending!==undefined){clearTimeout(pending);pending=undefined}
      runAbort?.abort();runAbort=null;button('run').disabled=false;
      if(state.mode==='local')localRun();
      else{sync();status('Connected API selected. The chart remains the last labeled result until you run a scenario.')}
    }
  });
}

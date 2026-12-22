const ASSETS = [['gold','Gold',''],['silver','Silver','8 5'],['platinum','Platinum','2 5'],['brent','Brent','10 4 2 4']];
const form=document.querySelector('#controls'), status=document.querySelector('#status');
const result=document.querySelector('#result'), svgNS='http://www.w3.org/2000/svg';
function el(tag,text,attributes={}) {
  const node=document.createElement(tag);
  for(const [key,val] of Object.entries(attributes)) node.setAttribute(key,val);
  if (text!==undefined) node.textContent=text;
  return node;
}
function sn(tag,attributes={}) {
  const node=document.createElementNS(svgNS,tag);
  for(const [key,val] of Object.entries(attributes)) node.setAttribute(key,val);
  return node;
}
function numeric(value, digits=2) {
  return typeof value==='number'&&Number.isFinite(value)
    ? new Intl.NumberFormat('en',{minimumFractionDigits:digits,maximumFractionDigits:digits}).format(value) : '—';
}
function table(headers, rows) {
  const table=el('table'), head=el('thead'), row=el('tr'), body=el('tbody');
  for (const h of headers) row.append(el('th',h,{scope:'col'}));
  head.append(row); table.append(head,body);
  for (const entry of rows) {
    const line=el('tr');
    entry.forEach((value,index)=>line.append(el(index===0?'th':'td',String(value),index===0?{scope:'row'}:{})));
    body.append(line);
  }
  return table;
}
function chart(period,label,min,max) {
  const figure=el('figure',undefined,{class:'chart'});
  figure.append(el('figcaption',`${label} · ${period.window.start} to ${period.window.end}`));
  const svg=sn('svg',{viewBox:'0 0 430 225',role:'img','aria-label':`${label} indexed price chart, monthly detail follows the coverage table.`});
  const y=(x)=>14+(max-x)*171/(max-min);
  const x=(i)=>48+i*366/Math.max(period.series.length-1,1);
  for(const tick of [...new Set([min,(min+max)/2,100,max])].sort((a,b)=>a-b)) {
    if(tick<min||tick>max) continue;
    svg.append(sn('line',{class:'grid',x1:48,x2:414,y1:y(tick),y2:y(tick),'stroke-dasharray':tick===100?'5 4':''}));
    const t=sn('text',{class:'axis',x:42,y:y(tick)+4,'text-anchor':'end'});t.textContent=numeric(tick,0);svg.append(t);
  }
  for(const [key,,dash] of ASSETS) {
    let run=[];
    const append=()=>{
      if(run.length===1) svg.append(sn('circle',{cx:run[0][0],cy:run[0][1],r:3,class:`dot s-${key}`}));
      if(run.length>1) svg.append(sn('polyline',{class:`trace s-${key}`,'stroke-dasharray':dash,points:run.map((p)=>p.join(',')).join(' ')}));
      run=[];
    };
    period.series.forEach(({level_100},i)=>{
      if(typeof level_100[key]==='number'&&Number.isFinite(level_100[key])) run.push([x(i),y(level_100[key])]);else append();
    });
    append();
  }
  for(const [i,value] of [[0,period.window.start],[period.series.length-1,period.window.end]]) {
    const label=sn('text',{class:'axis',x:x(i),y:209,'text-anchor':i?'end':'start'});label.textContent=value;svg.append(label);
  }
  figure.append(svg);return figure;
}
function present(data,params) {
  const {period_a:a,period_b:b,edition}=data;
  document.querySelector('#result-title').textContent=`${a.window.start}–${a.window.end} vs ${b.window.start}–${b.window.end}`;
  document.querySelector('#csv').href='../api/v2/compare.csv?'+params;
  document.querySelector('#json').href='../api/v2/compare?'+params;
  const normalized=[...a.series,...b.series].flatMap((row)=>Object.values(row.level_100));
  const low=Math.floor(Math.min(95,...normalized)/10)*10, high=Math.ceil(Math.max(105,...normalized)/10)*10;
  document.querySelector('#legend').replaceChildren(...ASSETS.map(([key,label,dash])=>{
    const item=el('li');
    item.append(el('span',undefined,{class:`s-${key} ${dash.startsWith('2')?'dotted':dash?'dashed':''}`,'aria-hidden':'true'}),label);
    return item;
  }));
  document.querySelector('#charts').replaceChildren(chart(a,'Period A',low,high),chart(b,'Period B',low,high));
  const description=(p,key)=>{
    const {pearson_r:rho,n,reason}=p.gold_correlations[key];
    return numeric(rho,3)+` · n=${n}`+(reason==='constant_series'?' · no variation':reason?' · fewer than 3 pairs':'');
  };
  document.querySelector('#correlations').replaceChildren(table(['Gold vs.','Period A','Period B'],
    ASSETS.slice(1).map(([key,label])=>[label,description(a,key),description(b,key)])));
  const coverage=[];
  for (const [key,label] of ASSETS) for (const [letter,period] of [['A',a],['B',b]]) {
    const audit=period.coverage[key];
    coverage.push([`${label} · ${letter}`,`${audit.valid_quotes}/${period.calendar_months}`,
      `${audit.valid_adjacent_returns}/${period.possible_return_months}`,
      audit.missing_quotes.join(', ')||'None',audit.missing_adjacent_returns.join(', ')||'None',
      audit.period_return_pct===null?'—':numeric(audit.period_return_pct)+'%']);
  }
  document.querySelector('#coverage').replaceChildren(table(
    ['Asset / period','Quotes','Returns','Quote gaps','Return gaps','Endpoint change'],coverage));
  const observations=[];
  for(const [name,period] of [['A',a],['B',b]]) for(const row of period.series) {
    observations.push([`${row.month} · ${name}`,...ASSETS.map(([key])=>`${numeric(row.level_100[key])} / ${numeric(row.change_pct[key])}`),row.complete_case?'Yes':'No']);
  }
  document.querySelector('#observations').replaceChildren(table(['Month / period',...ASSETS.map(([,label])=>label+' index / Δ%'),'Common cohort'],observations));
  const pane=document.querySelector('#provenance');
  pane.replaceChildren(el('p',`Mode: ${edition.mode} · values cover ${edition.first} to ${edition.last} · upstream acquisition: ${edition.source.downloaded_at||'not verified'}`),
    el('p',edition.transform),el('p',`Upstream workbook SHA-256: ${edition.source.workbook_sha256}`));
  if(edition.artifact_sha256) pane.append(el('p',`Frozen artifact SHA-256: ${edition.artifact_sha256}`));
  pane.append(el('p',`Workbook state at acquisition: ${edition.source.mode}`));
  if(edition.source.note) pane.append(el('p',edition.source.note));
  const attribution=el('p','Source: ');
  attribution.append(el('a','World Bank · Commodity Prices – History and Projections',{href:'https://datacatalog.worldbank.org/search/dataset/0038238/commodity-prices-history-and-projections'}));
  const source=edition.source.source_url;
  if (typeof source==='string'&&source.startsWith('https://thedocs.worldbank.org/en/doc/')) {
    attribution.append(document.createTextNode(' · '),el('a','Acquired workbook',{href:source}));
  }
  pane.append(attribution);
  const notes=el('ul');
  for (const message of [...Object.values(data.metric_definitions),...data.limitations]) notes.append(el('li',message));
  pane.append(notes);
  result.hidden=false;
}
async function load() {
  const params=new URLSearchParams(new FormData(form));
  const button=form.querySelector('button');
  button.disabled=true;document.querySelector('#setup').hidden=true;status.textContent='Loading comparison…';status.className='';
  try {
    const response=await fetch('../api/v2/compare?'+params,{headers:{Accept:'application/json'}});
    const data=await response.json();
    if(!response.ok) {
      if(response.status===503&&params.get('mode')==='frozen') document.querySelector('#setup').hidden=false;
      throw new Error(typeof data.detail==='string'?data.detail:'Invalid comparison settings.');
    }
    present(data,params);
    status.textContent=`Ready · ${data.edition.mode} edition · ${data.period_a.common_return_months.length} & ${data.period_b.common_return_months.length} matched return months.`;
  } catch (error) {
    result.hidden=true;status.className='error';
    status.textContent=(error instanceof Error ?error.message:'Could not load the selected edition.');
  } finally {
    button.disabled=false;
  }
}
form.addEventListener('submit',(event)=>{event.preventDefault();void load();});
void load();

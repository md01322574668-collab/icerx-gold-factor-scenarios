import type { Simulation } from './model.js';
import { factorLabel, fmt, impact, sign } from './model.js';

export function byId<T extends HTMLElement>(id: string): T { return document.getElementById(id) as T; }
export function put(id: string, value: string) { byId(id).textContent = value; }
export function table(target: HTMLElement, headers: string[], data: string[][]) {
  const t = document.createElement('table'), header = t.createTHead().insertRow(), body = t.createTBody();
  for (const label of headers) {
    const h = document.createElement('th'); h.scope = 'col'; h.textContent = label; header.append(h);
  }
  for (const values of data) {
    const row = body.insertRow();
    for (const v of values) row.insertCell().textContent = v;
  }
  target.replaceChildren(t);
}
export function renderFan(sim: Simulation) {
  const w = 690, h = 295, l = 52, t = 13, r = 20, b = 31;
  const lo = Math.min(...sim.fan.map(p => p.p05)), hi = Math.max(...sim.fan.map(p => p.p95));
  const range = Math.max(hi-lo, .01), min = lo-range*.05, max = hi+range*.05;
  const x = (m: number) => l + m/sim.request.horizon_months*(w-l-r);
  const y = (v: number) => h-b-(v-min)/(max-min)*(h-b-t);
  type Quant = 'p05'|'p25'|'p50'|'p75'|'p95';
  const coord = (q: Quant, reverse = false) => (reverse ? [...sim.fan].reverse() : sim.fan)
    .map(p => x(p.month).toFixed(1)+','+y(p[q]).toFixed(1)).join(' ');
  const gy = Array.from({length: 5}, (_, i) => {
    const v = min + (max-min)*i/4;
    return `<line x1="${l}" x2="${w-r}" y1="${y(v)}" y2="${y(v)}" stroke="#383a32" stroke-dasharray="3 4"/><text x="${l-8}" y="${y(v)+4}" text-anchor="end" class="chart-label">${fmt.format(v)}</text>`;
  }).join('');
  const labels = [...new Set(Array.from({length: 7}, (_, i) => Math.round(i*sim.request.horizon_months/6)))];
  const gx = labels.map(m => `<text x="${x(m)}" y="${h-8}" text-anchor="middle" class="chart-label">M${m}</text>`).join('');
  byId('fan').innerHTML = `<svg viewBox="0 0 ${w} ${h}" role="img" aria-labelledby="fan-title fan-desc">
    <title id="fan-title">Hypothetical index percentile fan</title><desc id="fan-desc">Outer band is 5th to 95th percentile, inner band is 25th to 75th percentile, and line is median. Use the following table for values.</desc>
    ${gy}${gx}
    <polygon fill="#584928" fill-opacity=".85" points="${coord('p95')} ${coord('p05',true)}"/>
    <polygon fill="#8b6b31" fill-opacity=".86" points="${coord('p75')} ${coord('p25',true)}"/>
    <polyline fill="none" stroke="#fad17d" stroke-width="2.15" vector-effect="non-scaling-stroke" points="${coord('p50')}"/>
  </svg>`;
  table(byId('fan-table'), ['Month','P05','P25','P50','P75','P95'],
    sim.fan.map(p => [String(p.month),...[p.p05,p.p25,p.p50,p.p75,p.p95].map(v=>fmt.format(v))]));
}

export function renderContributions(sim: Simulation) {
  const factors = sim.request.factors;
  const peak = Math.max(1, ...factors.map(f => Math.abs(impact(f))));
  const rows = factors.map(f => {
    const score = impact(f), width = Math.abs(score) / peak * 50;
    const row = document.createElement('div'); row.className = 'bar-row';
    const label = document.createElement('span'); label.textContent = factorLabel(f.name);
    const track = document.createElement('span'); track.className = 'bar-track'; track.setAttribute('aria-hidden','true');
    const bar = document.createElement('i'); bar.className = 'bar' + (score < 0 ? ' neg' : '');
    bar.style.width=width+'%'; bar.style.left=(score >= 0 ? 50 : 50-width)+'%'; track.append(bar);
    const num = document.createElement('span'); num.className='bar-value'; num.textContent=sign(score,2);
    row.append(label,track,num); return row;
  });
  byId('contributions').replaceChildren(...rows);
}

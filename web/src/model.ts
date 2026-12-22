export interface Factor {name: string; shock_pct: number; elasticity: number}
export interface Scenario {
  base_price: number; base_mode: 'hypothetical'|'operator_assumption'; horizon_months: number;
  annual_drift_pct: number; annual_volatility_pct: number; paths: number; seed: number; factors: Factor[];
}
export interface FanPoint {month: number; p05: number; p25: number; p50: number; p75: number; p95: number}
export interface Simulation {
  mode: 'hypothetical_simulation'; request: Scenario; algorithm: string;
  effective_annual_drift_pct: number; fan: FanPoint[]; limitations: string[];
  run_sha256?: string;
}
export const DEFAULT: Scenario = {
  base_price: 100, base_mode: 'hypothetical', horizon_months: 18,
  annual_drift_pct: 2, annual_volatility_pct: 16, paths: 800, seed: 42,
  factors: [
    {name: 'real_yields', shock_pct: -0.5, elasticity: -2},
    {name: 'us_dollar', shock_pct: 1, elasticity: -0.6},
    {name: 'inflation_expectations', shock_pct: .6, elasticity: .8},
    {name: 'risk_premium', shock_pct: 1, elasticity: .6},
  ],
};
export const fmt = new Intl.NumberFormat('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
export const sign = (num: number, digits = 1) => (num > 0 ? '+' : '') + num.toFixed(digits);
const labels: Record<string, string> = {
  real_yields:'Real yields', us_dollar:'US dollar', inflation_expectations:'Inflation expectations', risk_premium:'Risk premium',
};
export const factorLabel = (name: string) => labels[name] ?? name.replaceAll('_',' ');
export const impact = (factor: Factor) => factor.shock_pct * factor.elasticity;
export function quantile(sorted: number[], q: number) {
  const at = q * (sorted.length - 1);
  const lower = Math.floor(at), upper = Math.ceil(at);
  return sorted[lower] * (1 - (at - lower)) + sorted[upper] * (at - lower);
}
export function demoSimulation(scenario: Scenario): Simulation {
  // Bounded in-browser illustrative model, not a replay of server-side results.
  const request = structuredClone(scenario);
  const drift = request.annual_drift_pct + request.factors.reduce((sum, f) => sum + impact(f), 0);
  const vol = request.annual_volatility_pct / 100;
  let state = request.seed >>> 0;
  const uniform = () => {
    state = (Math.imul(1664525, state) + 1013904223) >>> 0;
    return (state + .5) / 4294967296;
  };
  const slots = Array.from({length: request.horizon_months + 1}, () => [] as number[]);
  const logStep = (drift / 100 - vol * vol / 2) / 12;
  for (let path = 0; path < request.paths; path++) {
    let value = request.base_price;
    slots[0].push(value);
    for (let i = 1; i < slots.length; i++) {
      const z = Math.sqrt(-2 * Math.log(uniform())) * Math.cos(2 * Math.PI * uniform());
      value *= Math.exp(logStep + vol / Math.sqrt(12) * z);
      slots[i].push(value);
    }
  }
  const fan = slots.map((ys, month) => {
    ys.sort((a, b) => a - b);
    return {month, p05: quantile(ys, .05), p25: quantile(ys, .25), p50: quantile(ys, .5),
      p75: quantile(ys, .75), p95: quantile(ys, .95)};
  });
  return {mode: 'hypothetical_simulation', request, algorithm: 'Local GBM demo · fixed seed',
    effective_annual_drift_pct: drift, fan, limitations: [
      'This display uses an illustrative normalized index, not a gold quote or observed history.',
      'Fan quantiles summarize simulated paths under the selected assumptions, not calibrated prediction probabilities.',
      'Factor effects are simple shock × elasticity contributions. No trading recommendation or portfolio advice.',
    ]};
}

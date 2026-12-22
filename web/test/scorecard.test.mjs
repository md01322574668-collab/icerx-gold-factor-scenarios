import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { validateScorecard,displayMetric } from '../.test-build/scorecard.js';
import { demoSimulation,DEFAULT } from '../.test-build/model.js';
import { waterfallRows,fanTable,waterfallTable } from '../.test-build/components/chartData.js';

const publication=JSON.parse(readFileSync(new URL('../src/scorecard.json',import.meta.url),'utf8'));
// Independent test fixture, not a second published scorecard.
const raw={schema_version:1,mode:'prospective_scenario_scorecard',status:'no_scored_observations',horizon:'30d',
  as_of:'2026-01-01T00:00:00Z',observation_mode:'not_configured',observations_sha256:null,
  sample_count:0,registered_count:0,pending_count:0,missing_count:0,mape_pct:null,interval_coverage_pct:null,
  directional_accuracy_pct:null,limitations:['Synthetic test fixture'],cohorts:[]};
test('bundled publication validates and an unconfigured source has no false scores',()=>{
  const score=validateScorecard(publication);
  if(score.observation_mode==='not_configured'){
    assert.equal(score.status,'no_scored_observations');
    assert.equal(score.sample_count,0);
    assert.deepEqual([score.mape_pct,score.interval_coverage_pct,score.directional_accuracy_pct],[null,null,null]);
  }
  assert.equal(validateScorecard(raw).registered_count,0);
  assert.deepEqual(validateScorecard(raw).cohorts,[]);
  assert.equal(displayMetric(null),'—');
  assert.equal(displayMetric(0),'0.0%'); // legitimate measurements may be zero
});
test('validator fails closed on synthetic scores, malformed counts, look-alike status, or inconsistent cohorts',()=>{
  for(const invalid of [
    {...raw,mape_pct:0},{...raw,interval_coverage_pct:100},
    {...raw,status:'available'},{...raw,registered_count:-1},{...raw,missing_count:1},
    {...raw,mode:'historic'}, {...raw,sample_count:1,status:'available',registered_count:1},
    {...raw,observations_sha256:'x'},{...raw,as_of:'invalid'},
  ])assert.throws(()=>validateScorecard(invalid));
});
test('one or multiple comparable cohorts are displayed without fabricating aggregate values',()=>{
  const cohort={series_id:'operator-xau',source:'Local test fixture: not an observed market price',basis:'spot_close',
    unit:'troy_ounce',currency:'USD',sample_count:1,mape_pct:8,interval_coverage_pct:100,directional_accuracy_pct:0};
  const cohort2={...cohort,series_id:'operator-xau-fixing',basis:'spot_fixing'};
  const score=validateScorecard({...raw,status:'available',observation_mode:'operator_supplied_unverified',
    observations_sha256:'a'.repeat(64),sample_count:2,registered_count:2,cohorts:[cohort,cohort2]});
  assert.equal(score.cohorts.length,2);
  assert.equal(displayMetric(score.cohorts[0].directional_accuracy_pct),'0.0%');
  assert.equal(displayMetric(score.mape_pct),'—');
  assert.throws(()=>validateScorecard({...score,cohorts:[cohort,cohort]}));
  assert.throws(()=>validateScorecard({...score,mape_pct:88}));
  assert.throws(()=>validateScorecard({...score,cohorts:[{...cohort,interval_coverage_pct:110},cohort2]}));
});
test('static and connected renderers share factor projections and accessible data',()=>{
  const sim=demoSimulation(DEFAULT);
  const rows=waterfallRows(sim);
  assert.equal(rows.length,DEFAULT.factors.length+2);
  assert.equal(rows[0].label,'Baseline');
  assert.equal(rows.at(-1).effect,sim.effective_annual_drift_pct);
  assert.equal(waterfallTable(rows).at(-1)[0],'Effective drift');
  assert.equal(fanTable(sim).length,sim.fan.length);
});

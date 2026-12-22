import assert from 'node:assert/strict';
import test from 'node:test';
import {DEFAULT,demoSimulation,impact} from '../.test-build/model.js';
import {readEventStream,validateSimulation} from '../.test-build/protocol.js';

test('demo is deterministic and statistically ordered; neither observed price nor remote fingerprint is claimed',()=>{
  const a=demoSimulation(DEFAULT), b=demoSimulation(DEFAULT);
  assert.deepEqual(a,b);
  assert.equal(a.mode,'hypothetical_simulation');
  assert.equal(a.run_sha256,undefined);
  assert.equal(a.fan.length,DEFAULT.horizon_months+1);
  assert.equal(a.fan[0].p50,100);
  for(const p of a.fan) assert.ok(p.p05<=p.p25&&p.p25<=p.p50&&p.p50<=p.p75&&p.p75<=p.p95);
  assert.equal(validateSimulation(a).fan.length,a.fan.length);
});

test('only the hypothetical shock alters its declared contribution',()=>{
  const modified=structuredClone(DEFAULT);
  modified.factors[0].shock_pct+=1;
  const original=demoSimulation(DEFAULT), changed=demoSimulation(modified);
  const expected=impact(modified.factors[0])-impact(DEFAULT.factors[0]);
  assert.ok(Math.abs(changed.effective_annual_drift_pct-original.effective_annual_drift_pct-expected)<1e-10);
  assert.ok(changed.fan.at(-1).p50<original.fan.at(-1).p50);
});

test('backend simulated rows are validated, missing or unordered values rejected',()=>{
  const sim=demoSimulation(DEFAULT);
  assert.throws(()=>validateSimulation({...sim,mode:'live'}));
  const malformed=structuredClone(sim);
  malformed.fan[1].p05=Infinity;
  assert.throws(()=>validateSimulation(malformed));
  malformed.fan[1].p05=malformed.fan[1].p95+1;
  assert.throws(()=>validateSimulation(malformed));
});

test('SSE parser handles split chunks, CRLF, multiline JSON and invalid output',async()=>{
  const encoder=new TextEncoder(), frames=[];
  const from=(chunks)=>new ReadableStream({start(c){for(const p of chunks)c.enqueue(encoder.encode(p));c.close()}});
  await readEventStream(from(['event: stage\r\ndata: {"stage":"quant"}\r','\n\r\nevent: result\ndata: {"mode":"deterministic",','\ndata: "answer":"done"}\n\n']),x=>frames.push(x));
  assert.deepEqual(frames,[{event:'stage',data:{stage:'quant'}},{event:'result',data:{mode:'deterministic',answer:'done'}}]);
  await assert.rejects(readEventStream(from(['data: invalid\n\n']),()=>{}),/Invalid JSON/);
  await assert.rejects(readEventStream(from(['a'.repeat(270000)]),()=>{}),/maximum/);
});

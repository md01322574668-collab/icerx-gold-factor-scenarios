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

test('stale results cannot replace an updated scenario or cross mode', async()=>{
  const {createStore}=await import('../.test-build/state/store.js');
  const store=createStore();
  const old=store.current;
  store.changeAssumptions(s=>{s.annual_drift_pct=6});
  assert.equal(store.fresh,false);
  assert.equal(old.scenario.annual_drift_pct,DEFAULT.annual_drift_pct);
  assert.equal(store.submit(old.result,'local',old.revision),false);
  const next=store.current;
  assert.equal(store.submit(demoSimulation(next.scenario),'local',next.revision),true);
  assert.equal(store.fresh,true);
  store.setMode('server');
  assert.equal(store.fresh,false);
  assert.equal(store.submit(store.current.result,'local',store.current.revision),false);
});

test('SSE parser captures bounded numeric cursor IDs across broken chunks',async()=>{
  const encoder=new TextEncoder(),items=[];
  const stream=new ReadableStream({start(controller){
    for(const v of ['id: ', '17\nevent: stage\ndata: {"stage":"quant"}\n\n','id: invalid\ndata: {"bad":"id"}\n\n'])
      controller.enqueue(encoder.encode(v));
    controller.close();
  }});
  await readEventStream(stream,frame=>items.push(frame));
  assert.deepEqual(items,[{id:17,event:'stage',data:{stage:'quant'}},{event:'message',data:{bad:'id'}}]);
});

import type { FanPoint, Simulation } from './model.js';
type RecordLike = Record<string, unknown>;
export const obj = (x: unknown): RecordLike =>
  x && typeof x === 'object' && !Array.isArray(x) ? x as RecordLike : {};
const finite = (x: unknown): x is number => typeof x === 'number' && Number.isFinite(x);
export const asText = (x: unknown) => typeof x === 'string' ? x : '';
export function validateSimulation(payload: unknown): Simulation {
  const v = obj(payload);
  if (v.mode !== 'hypothetical_simulation' || !Array.isArray(v.fan) || v.fan.length < 2 ||
      v.fan.length > 61 || !finite(v.effective_annual_drift_pct) || !Array.isArray(v.limitations) ||
      !v.limitations.every(t => typeof t === 'string') || !asText(v.algorithm)) {
    throw Error('Server did not return the expected bounded simulation.');
  }
  const request = obj(v.request);
  if (request.horizon_months !== v.fan.length - 1 || !finite(request.base_price) || request.base_price <= 0
      || !Array.isArray(request.factors) || request.factors.length > 20 ||
      !request.factors.every(f => !!asText(obj(f).name) && finite(obj(f).shock_pct) && finite(obj(f).elasticity))) {
    throw Error('Server response does not describe the expected request.');
  }
  const fan = v.fan.map((point: unknown, i: number): FanPoint => {
    const p = obj(point), values = [p.p05, p.p25, p.p50, p.p75, p.p95];
    if (p.month !== i || !values.every(finite) || values.some((n, j) => n < 0 || (j > 0 && n < values[j - 1]))) {
      throw Error('Invalid percentile series from the server.');
    }
    return p as unknown as FanPoint;
  });
  return {...v, fan} as unknown as Simulation;
}

export interface StreamFrame {event: string; data: unknown; id?: number}
export async function readEventStream(stream: ReadableStream<Uint8Array>, onFrame: (frame: StreamFrame) => void) {
  const reader = stream.getReader();
  const decoder = new TextDecoder();
  let buffer = '', size = 0;
  const handle = (packet: string) => {
    let event = 'message';
    let id:number|undefined;
    const data: string[] = [];
    for (const line of packet.split(/\r?\n/)) {
      if (line.startsWith('event:')) event = line.slice(6).trim();
      if (line.startsWith('id:') && /^\d{1,9}$/.test(line.slice(3).trim())) id=Number(line.slice(3).trim());
      if (line.startsWith('data:')) data.push(line.slice(5).replace(/^ /, ''));
    }
    if (data.length) {
      let parsed: unknown;
      try { parsed = JSON.parse(data.join('\n')); } catch { throw Error('Invalid JSON event from service.'); }
      onFrame({event, data: parsed, ...(id===undefined?{}:{id})});
    }
  };
  try {
    for (;;) {
      const next = await reader.read();
      if (!next.done) {
        size += next.value.length;
        if (size > 256 * 1024) throw Error('Stream exceeded the maximum supported length.');
        buffer += decoder.decode(next.value, {stream: true});
      } else { buffer += decoder.decode(); }
      // Parse only complete packet delimiters; a CRLF can span chunks.
      while (true) {
        const boundary = /\r?\n\r?\n/.exec(buffer);
        if (!boundary || boundary.index === undefined) break;
        handle(buffer.slice(0, boundary.index));
        buffer = buffer.slice(boundary.index + boundary[0].length);
      }
      if (next.done) {
        if (buffer.trim()) handle(buffer);
        return;
      }
    }
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}

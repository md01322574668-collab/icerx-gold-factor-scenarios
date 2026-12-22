import {readFileSync} from 'node:fs';
import {defineConfig} from 'vite';

// The full evaluator report contains individual scenario and observed-price
// samples. Only a deliberately curated aggregate snapshot belongs in a public
// JS bundle, so reject additional fields at build time before bundling.
const publicFields=new Set(['schema_version','mode','status','horizon','observation_mode','as_of','observations_sha256',
  'sample_count','registered_count','pending_count','missing_count','mape_pct','interval_coverage_pct',
  'directional_accuracy_pct','limitations','cohorts']);
const cohortFields=new Set(['series_id','source','unit','currency','basis','sample_count','registered_count','pending_count',
  'missing_count','mape_pct','interval_coverage_pct','directional_accuracy_pct']);
function onlyAggregateFields(value,allowed){
  return value && typeof value==='object' && !Array.isArray(value)&&Object.keys(value).every(key=>allowed.has(key));
}
const publication=JSON.parse(readFileSync(new URL('./src/scorecard.json',import.meta.url),'utf8'));
const scalar=value=>value===null||typeof value==='string'||typeof value==='number';
if(!onlyAggregateFields(publication,publicFields)||!Array.isArray(publication.cohorts)||
   !Array.isArray(publication.limitations)||publication.limitations.some(value=>typeof value!=='string')||
   Object.entries(publication).some(([key,value])=>!['cohorts','limitations'].includes(key)&&!scalar(value))||
   publication.cohorts.some(row=>!onlyAggregateFields(row,cohortFields)||Object.values(row).some(value=>!scalar(value)))) {
  throw Error('Public scorecard must contain only reviewed aggregate fields, not individual observations or samples.');
}
export default defineConfig({
  base: './',
  server: { proxy: { '/api/v2': 'http://127.0.0.1:8000' } },
  build: {
    rollupOptions: {
      output: { manualChunks(id) {
        if (id.includes('/node_modules/zrender/')) return 'zrender';
        if (id.includes('/node_modules/echarts/')) return 'echarts';
      } },
    },
  },
});

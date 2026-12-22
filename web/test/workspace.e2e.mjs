import assert from 'node:assert/strict';
import { accessSync, createReadStream, existsSync, readFileSync, statSync } from 'node:fs';
import { createServer, request } from 'node:http';
import { once } from 'node:events';
import { dirname, extname, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import test from 'node:test';
import { chromium } from 'playwright-core';

const root=process.env.GOLDMIND_TEST_DIST ? resolve(process.env.GOLDMIND_TEST_DIST) : resolve(dirname(fileURLToPath(import.meta.url)),'../dist');
const content={'.html':'text/html','.js':'text/javascript','.css':'text/css'};
function browserPath(){
  const systemChromium = existsSync('/usr/lib/chromium/chromium') ? '/usr/bin/chromium' : '';
  for(const executable of [process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE, process.env.CHROMIUM_PATH,
    '/usr/bin/google-chrome','/usr/bin/google-chrome-stable',systemChromium,chromium.executablePath()]){
    if(!executable)continue;try{accessSync(executable);return executable;}catch{}
  }
  return undefined;
}
const executablePath=browserPath();
const publicScorecard=JSON.parse(readFileSync(new URL('../src/scorecard.json',import.meta.url),'utf8'));
const percent=value=>value===null?'—':new Intl.NumberFormat('en-US',{minimumFractionDigits:1,maximumFractionDigits:1}).format(value)+'%';

async function workspace(t,backend) {
  t.assert.ok(statSync(root).isDirectory(),'Run npm run build first.');
  const server=createServer((req,res)=>{
    if(backend && req.url?.startsWith('/api/v2/')){
      const dest=new URL(req.url,backend);
      const relay=request(dest,{method:req.method,headers:{...req.headers,host:dest.host}},source=>{
        res.writeHead(source.statusCode??500,source.headers);
        source.pipe(res);
      });
      relay.on('error',()=>{res.writeHead(502);res.end()});
      req.pipe(relay);return;
    }
    const pathname=new URL(req.url,'http://test.invalid').pathname;
    if(!pathname.startsWith('/goldmind/')){res.writeHead(404);res.end();return;}
    const file=resolve(root,pathname.slice('/goldmind/'.length)||'index.html');
    if(!file.startsWith(root+sep)){res.writeHead(400);res.end();return;}
    try{if(!statSync(file).isFile())throw Error();}
    catch{res.writeHead(404);res.end();return;}
    res.writeHead(200,{'content-type':content[extname(file)]??'application/octet-stream'});
    createReadStream(file).pipe(res);
  });
  server.listen(0,'127.0.0.1');await once(server,'listening');
  t.after(()=>{server.closeAllConnections();server.close();});
  const browser=await chromium.launch({executablePath,headless:true,args:['--no-sandbox']});
  t.after(()=>browser.close());
  const page=await browser.newPage({viewport:{width:320,height:844}});
  const errors=[];page.on('pageerror',err=>errors.push(err.message));
  const origin='http://127.0.0.1:'+server.address().port;
  const initialRequests=[];page.on('request',r=>initialRequests.push(r.url()));
  await page.goto(origin+'/goldmind/');
  assert.deepEqual(errors,[]);
  return {page,errors,initialRequests,origin};
}

test('mobile offline workspace adjusts assumptions, freezes, compares and emits a deterministic brief without API traffic',
  {skip:!executablePath},async t=>{
    const {page,errors,initialRequests,origin}=await workspace(t);const requests=[];
    page.on('request',r=>requests.push(r.url()));
    const scoreStatus=publicScorecard.sample_count===0?'No scored observations':'Scored observations available';
    await page.locator('#scorecard-status').filter({hasText:scoreStatus}).waitFor();
    assert.equal(await page.locator('#scorecard-count').textContent(),String(publicScorecard.sample_count));
    assert.equal(await page.locator('#scorecard-mape').textContent(),percent(publicScorecard.mape_pct));
    assert.equal(await page.locator('#scorecard-coverage').textContent(),percent(publicScorecard.interval_coverage_pct));
    assert.equal(await page.locator('#scorecard-direction').textContent(),percent(publicScorecard.directional_accuracy_pct));
    await page.getByText('How this is measured',{exact:true}).click();
    assert.deepEqual(await page.locator('#scorecard-limitations li').allTextContents(),publicScorecard.limitations);
    await page.getByText('How this is measured',{exact:true}).click();
    await page.locator('#fan svg').waitFor();
    await page.locator('#contributions svg').waitFor();
    assert.equal(await page.locator('#fan svg').count(),1);
    assert.equal(await page.locator('#contributions svg').count(),1);
    if(process.env.GOLDMIND_TEST_STATIC==='1'){
      assert.equal(await page.locator('#mode option[value=server]').count(),0);
      assert.equal(await page.locator('#fan').getAttribute('data-render-engine'),'native');
      assert.equal(await page.locator('#contributions').getAttribute('data-render-engine'),'native');
    }
    await page.locator('#fan').hover({position:{x:135,y:75}});
    await page.locator('#fan strong').filter({hasText:/Month/}).waitFor();
    await page.getByText('Accessible percentile data',{exact:true}).click();
    assert.ok(await page.locator('#fan-table tbody tr').count()>1);
    await page.getByText('Accessible percentile data',{exact:true}).click();
    await page.getByRole('button',{name:'Last 6 months'}).click();
    if(process.env.GOLDMIND_TEST_STATIC==='1'){
      // Native SVG static renderer retains real chart zoom and complete table.
      assert.match(await page.locator('#fan svg').textContent(),/M12/);
      assert.doesNotMatch(await page.locator('#fan svg').textContent(),/M0(?:[^0-9]|$)/);
    }
    await page.getByRole('button',{name:'Reset chart zoom'}).click();
    if(process.env.GOLDMIND_TEST_STATIC==='1')assert.match(await page.locator('#fan svg').textContent(),/M0/);
    await page.getByText('Accessible factor contribution data',{exact:true}).click();
    assert.match(await page.locator('#contributions-table').textContent(),/Effective drift/);
    await page.getByText('Accessible factor contribution data',{exact:true}).click();
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true);
    const median=await page.locator('#median').textContent();
    await page.getByRole('button',{name:'Freeze version'}).click();
    await page.getByRole('button',{name:'Easing',exact:true}).click();
    await page.waitForFunction(v=>document.querySelector('#median').textContent!==v,median);
    await page.getByRole('button',{name:'Freeze version'}).click();
    await page.getByRole('button',{name:'Edition diff'}).click();
    await page.getByRole('button',{name:'Compare editions'}).click();
    assert.match(await page.locator('#compare-results').textContent(),/Terminal median/);
    await page.getByRole('button',{name:'Research stream'}).click();
    await page.getByRole('button',{name:'Run brief'}).click();
    assert.match(await page.locator('#agent-answer').textContent(),/not a market quote/);
    assert.equal(await page.locator('#agent-context').isVisible(),false);
    await page.locator('#agent-language').selectOption('zh');
    await page.getByRole('button',{name:'Run brief'}).click();
    assert.match(await page.locator('#agent-answer').textContent(),/不是市场报价/);
    assert.equal(await page.locator('#agent-answer').getAttribute('lang'),'zh-CN');
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true);
    assert.equal(initialRequests.filter(url=>url.includes('/api/')).length,0);
    assert.equal(requests.filter(url=>url.includes('/api/')).length,0);
    assert.ok(initialRequests.every(url=>url.startsWith(origin)));
    if(process.env.GOLDMIND_TEST_STATIC==='1')assert.ok(initialRequests.every(url=>!url.includes('echarts')&&!url.includes('zrender')));
    assert.deepEqual(errors,[]);
  });

test('connected browser calls actual server: simulate, freeze two versions, compare, and parse research SSE',
  {skip:!executablePath||!process.env.GOLDMIND_TEST_BACKEND},async t=>{
    const {page,errors,initialRequests}=await workspace(t,process.env.GOLDMIND_TEST_BACKEND);
    await page.locator('#fan[data-render-engine=echarts] svg').waitFor();
    await page.locator('#contributions[data-render-engine=echarts] svg').waitFor();
    assert.ok(initialRequests.some(url=>url.includes('echarts-')));
    assert.ok(initialRequests.some(url=>url.includes('zrender-')));
    await page.locator('#mode').selectOption('server');
    await page.getByRole('button',{name:'Run scenario'}).click();
    await page.waitForFunction(()=>document.querySelector('#run-status').textContent.startsWith('API simulation ready'));
    await page.getByRole('button',{name:'Freeze version'}).click();
    await page.waitForFunction(()=>document.querySelector('#freeze-status').textContent.startsWith('API edition stored'));
    await page.getByRole('button',{name:'Tightening',exact:true}).click();
    await page.getByRole('button',{name:'Run scenario'}).click();
    await page.waitForFunction(()=>document.querySelector('#run-status').textContent.startsWith('API simulation ready'));
    await page.getByRole('button',{name:'Freeze version'}).click();
    await page.waitForFunction(()=>document.querySelector('#freeze-status').textContent.startsWith('API edition stored'));
    let posts=0,gets=0,interruptedAt;
    await page.route('**/api/v2/agent/research/stream',async route=>{
      if(route.request().method()==='POST'){
        posts++;
        const body=route.request().postDataJSON();
        assert.equal(body.language,'zh');
        assert.equal(body.context,'illustrative_news');
        const full=await route.fetch();
        assert.equal(full.status(),200);
        const token=full.headers()['x-goldmind-checkpoint'];
        assert.match(token,/^[A-Za-z0-9_-]{32}$/);
        const prefix=(await full.text()).split(/\r?\n\r?\n/,1)[0];
        interruptedAt=prefix.match(/^id: (\d+)/m)?.[1];
        assert.ok(interruptedAt);
        // Simulated client interruption: backend created a true checkpoint; only
        // the first frame of the real response reaches the browser.
        return await route.fulfill({status:200,headers:{'content-type':'text/event-stream',
          'x-goldmind-checkpoint':token},body:prefix+'\n\n'});
      }
      gets++;
      assert.equal(route.request().headers()['last-event-id'],interruptedAt);
      await route.continue();
    });
    await page.getByRole('button',{name:'Research stream'}).click();
    await page.locator('#agent-language').selectOption('zh');
    await page.locator('#agent-context').selectOption('illustrative_news');
    await page.getByRole('button',{name:'Run brief'}).click();
    await page.getByRole('button',{name:'Resume research stream'}).click();
    await page.waitForFunction(()=>document.querySelector('#agent-status').textContent.includes('brief ready'));
    assert.ok((await page.locator('#agent-answer').textContent()).length>40);
    assert.match(await page.locator('#agent-answer').textContent(),/[\u4e00-\u9fff]/);
    assert.equal(await page.locator('#agent-answer').getAttribute('lang'),'zh-CN');
    assert.ok(await page.locator('#agent-events li').count()>0);
    assert.equal(posts,1);assert.equal(gets,1);
    assert.equal(await page.getByRole('button',{name:'Resume research stream'}).isVisible(),false);
    await page.getByRole('button',{name:'Edition diff'}).click();
    await page.getByRole('button',{name:'Compare editions'}).click();
    await page.waitForFunction(()=>document.querySelector('#compare-results').textContent.includes('Terminal median'));
    assert.deepEqual(errors,[]);
  });

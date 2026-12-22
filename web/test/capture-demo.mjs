// Regenerate the public demo asset from the actual static build:
// VITE_STATIC_DEMO=true npm run build
// PLAYWRIGHT_CHROMIUM_EXECUTABLE=/path/to/chromium node test/capture-demo.mjs /tmp/gold-frames
// ffmpeg -framerate 1 -i /tmp/gold-frames/%02d.png -vf fps=5 -c:v libwebp_anim \
//   -compression_level 6 -quality 85 -loop 0 ../docs/assets/goldmind-demo.webp
import {mkdir,copyFile,readFile} from 'node:fs/promises';
import {createServer} from 'node:http';
import {once} from 'node:events';
import {resolve,dirname,extname,sep} from 'node:path';
import {fileURLToPath} from 'node:url';
import {chromium} from 'playwright-core';

const root=process.env.GOLDMIND_TEST_DIST?resolve(process.env.GOLDMIND_TEST_DIST):resolve(dirname(fileURLToPath(import.meta.url)),'../dist');
const out=resolve(process.argv[2]??'/tmp/gold-frames');
const types={'.html':'text/html','.js':'text/javascript','.css':'text/css'};
await mkdir(out,{recursive:true});
const server=createServer(async(req,res)=>{
  const path=resolve(root,new URL(req.url,'http://localhost').pathname.slice(1)||'index.html');
  if(!path.startsWith(root+sep)){res.writeHead(400);return res.end()}
  try{
    const body=await readFile(path);
    res.writeHead(200,{'content-type':types[extname(path)]??'application/octet-stream'});res.end(body);
  }catch{res.writeHead(404);res.end()}
});
server.listen(0,'127.0.0.1');await once(server,'listening');
const browser=await chromium.launch({executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE||undefined,headless:true,args:['--no-sandbox']});
try{
  const page=await browser.newPage({viewport:{width:996,height:724},deviceScaleFactor:1});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto('http://127.0.0.1:'+server.address().port+'/');
  await page.locator('#scorecard-status').filter({hasText:/No scored observations|Scored observations available/}).waitFor();
  if(await page.locator('#mode option[value=server]').count())throw Error('Capture requires a static public build.');
  await page.locator('#fan svg').waitFor();
  await page.locator('#contributions svg').waitFor();
  let next=0;
  const shot=async seconds=>{
    const file=resolve(out,String(next).padStart(2,'0')+'.png');
    await page.screenshot({path:file,animations:'disabled'});
    for(let i=1;i<seconds;i++)await copyFile(file,resolve(out,String(next+i).padStart(2,'0')+'.png'));
    next+=seconds;
  };
  await shot(2);
  await page.locator('#fan').hover({position:{x:210,y:85}});
  await page.locator('#fan strong').waitFor();
  await shot(1);
  const prior=await page.locator('#median').textContent();
  await page.getByRole('button',{name:'Freeze version'}).click();
  await page.getByRole('button',{name:'Easing',exact:true}).click();
  await page.waitForFunction(v=>document.querySelector('#median').textContent!==v,prior);
  await shot(2);
  await page.getByRole('button',{name:'Last 6 months'}).click();
  await shot(1);
  await page.getByRole('button',{name:'Reset chart zoom'}).click();
  await page.locator('#contributions').scrollIntoViewIfNeeded();
  await page.locator('#contributions').hover({position:{x:220,y:100}});
  await shot(2);
  await page.getByRole('button',{name:'Freeze version'}).click();
  await page.getByRole('button',{name:'Edition diff'}).click();
  await page.getByRole('button',{name:'Compare editions'}).click();
  await page.locator('#compare-results').getByText('Terminal median (index points)',{exact:true}).waitFor();
  await page.evaluate(()=>window.scrollTo(0,0));
  await shot(2);
  await page.getByRole('button',{name:'Research stream'}).click();
  await page.getByRole('button',{name:'Run brief'}).click();
  await page.getByText('Local deterministic brief · no model or network.').waitFor();
  await shot(2);
  await page.locator('#agent-language').selectOption('zh');
  await page.getByRole('button',{name:'Run brief'}).click();
  await page.locator('#agent-answer').filter({hasText:'不是市场报价'}).waitFor();
  await shot(3);
  if(next!==15||errors.length)throw Error('Capture incomplete: '+next+' frames; '+errors.join('; '));
  console.log('Captured 15 one-second frames from the live static build at 996×724.');
}finally{
  await browser.close();server.closeAllConnections();server.close();
}

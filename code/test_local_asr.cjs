// Use code/test_preview.py local_asr with work/asr/rehearsal.wav (synthetic speech only).
const assert=require('node:assert/strict');
const {chromium}=require('playwright-core');
const fs=require('node:fs');
(async()=>{
  const port=process.env.HR_TEST_PORT;
  if(!port||port==='18974')throw Error('Use code/test_preview.py with disposable test data');
  const base='http://127.0.0.1:'+port;
  const sample='work/asr/rehearsal.wav';
  if(!fs.existsSync(sample))throw Error('Generate the local test speech fixture first');
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  try{
    for(const width of [1380,390]){
      const page=await browser.newPage({viewport:{width,height:900},locale:'zh-CN'});
      page.setDefaultTimeout(25000);
      const errors=[],sent=[],speech=[];
      page.on('pageerror',e=>errors.push(e.message));
      page.on('request',req=>{
        if(req.url().endsWith('/flow'))sent.push(req.postDataJSON());
        if(req.url().endsWith('/asr-transcribe'))speech.push(req);
      });
      const $=selector=>page.locator(selector).first();
      const click=selector=>$(selector).click();
      await page.goto(base+'/?layout='+(width>800?'classic':'fusion')+'#hiring');
      await $('#flowSearch').fill('方晴');
      await $('#archive').filter({hasText:'方晴'}).waitFor();
      await click('#advance');await click('#fillDemo');await click('.ivPanel summary');
      const input=$('.ivMusic');
      const consent=$('.ivConsent');
      await input.setInputFiles(sample);
      assert.equal(await $('.ivPlayer audio').count(),0);
      assert.equal(speech.length,0);
      const initial=sent.length;
      await consent.check();await input.setInputFiles(sample);
      await $('.ivStart').waitFor();
      assert.equal(speech.length,0);
      await $('.ivText').fill('保留原有答复');
      await click('.ivStart');
      await page.waitForSelector('.ivSnippet textarea',{timeout:90000});
      assert.equal(speech.length,1);
      assert.equal(speech[0].headers()['x-asr-consent'],'1');
      assert.ok(speech[0].postDataBuffer().length>300000);
      const words=await $('.ivSnippet textarea').inputValue();
      for(const word of ['河南','12家','经销商','回款'])assert.ok(words.includes(word),words);
      assert.equal(await $('.ivText').inputValue(),'保留原有答复');
      await click('.ivSeek');
      await page.waitForFunction(()=>document.querySelector('.ivPlayer audio').currentTime>0);
      await $('.ivPlayer audio').evaluate(el=>el.pause());
      await $('.ivSnippet textarea').fill(words+'（已核对）');
      const dl=page.waitForEvent('download');await click('.ivExport');
      const download=await dl;
      assert.ok(fs.readFileSync(await download.path(),'utf8').includes('已核对'));
      await download.delete();
      await click('.ivUse');
      assert.equal(await $('.ivText').inputValue(),'保留原有答复\n[00:00] '+words+'（已核对）');
      assert.ok(await $('.ivUse').isDisabled());
      assert.equal(sent.length,initial);
      await $('.ivSnippet').evaluate(el=>el.scrollIntoView({block:'center'}));
      assert.ok(await $('#dialog').evaluate(el=>el.scrollWidth<=el.clientWidth+1));
      await page.screenshot({path:'work/asr/transcribe'+width+'.png'});
      await consent.uncheck();
      assert.equal(await $('.ivSnippet').count(),0);
      assert.ok((await $('.ivText').inputValue()).includes('已核对'));
      await consent.check();await input.setInputFiles(sample);
      await click('.ivStart');await click('.ivPlayer button');
      assert.equal(await $('.ivPlayer audio').count(),0);
      await click('#close');
      assert.deepEqual(errors,[]);
      await page.close();
      console.log('PASS',width,'actual WAV transcription, preview, edit, playback, TXT export, consent, no submission',words);
    }
    const req=await browser.newContext();
    const headers={'X-HR-Demo':'1'};
    for(const [role,subject] of [['hr',''],['boss',''],['employee','0126'],['manager','周岑']]){
      const v=await req.request.post(base+'/view',{headers,data:{role,subject,month:'2026-12'}});assert.equal(v.status(),200);
      const token=(await v.json()).token;
      const r=await req.request.post(base+'/asr-transcribe',{headers:{...headers,'X-View':token},data:Buffer.alloc(32000)});
      assert.equal(r.status(),role==='hr'?400:403);
    }
    console.log('PASS HR consent header required, other roles rejected');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

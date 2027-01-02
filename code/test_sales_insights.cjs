// From Project067: node code/test_sales_insights.cjs (requires playwright-core and the isolated sales server).
const assert=require('node:assert/strict');
const {chromium}=require('playwright-core');
(async()=>{
  const browser=await chromium.launch({channel:'chrome',headless:true});
  try{
    const page=await browser.newPage({viewport:{width:1440,height:960},reducedMotion:'reduce'});
    page.setDefaultTimeout(7000);
    const errors=[];
    page.on('pageerror',e=>errors.push(String(e)));
    page.on('console',m=>{if(m.type()==='error'&&m.text().includes('Content Security'))errors.push(m.text())});
    const base='http://127.0.0.1:'+(process.env.HR_TEST_PORT||'18978')+'/';
    await page.goto(base+(process.env.CLASSIC?'?layout=classic':'')+'#dashboard');
    const noAccess=async()=>{
      assert.equal(await page.locator('#salesOpen').count(),0);
      await page.evaluate(()=>window.salesInsights('2026-11'));
      assert.equal(await page.locator('.salesInsight').count(),0);
      assert.equal(await page.evaluate(async()=>(await demoFetch('/sales-preview',{method:'POST',headers:{'X-HR-Demo':'1'},body:'x'})).status),403);
    };
    const role=async role=>{
      await page.selectOption('#viewRole',role);
      await page.waitForFunction(r=>!switching&&roleView.role===r,role);
    };
    await page.waitForSelector('#boardMonth');
    await noAccess();
    await role('boss');
    await page.click('#dashboard');
    await page.waitForSelector('#salesOpen');
    const before=await page.textContent('#boardCount');
    await page.click('#salesOpen');
    await page.waitForSelector('#siPeriod');
    const checkWidth=async width=>{
      await page.setViewportSize({width,height:920});
      const excess=await page.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth);
      assert.ok(excess<=0,'Overflow '+width+' by '+excess);
    };
    const reconcile=async n=>{
      const data=await page.evaluate(()=>({
        metrics:[...document.querySelectorAll('.salesInsight .statVal b')].map(el=>el.textContent),
        rows:[...document.querySelectorAll('.siScroll tbody tr')].map(tr=>[...tr.cells].map(td=>td.textContent)),
        footer:[...document.querySelectorAll('.siScroll tfoot td')].map(td=>td.textContent)
      }));
      const {metrics,rows,footer}=data;
      assert.equal(rows.length,n);
      assert.equal(new Set(rows.map(r=>r[0])).size,n);
      const num=s=>s==='未设'?0:Number(s.replaceAll(',',''));
      const total=i=>rows.reduce((a,r)=>a+num(r[i]),0);
      for(const i of [4,5,6,8,9])assert.equal(total(i),num(footer[i]));
      assert.equal(total(5),total(8)+total(9));
      assert.equal(metrics[0],(total(5)/1e4).toFixed(2));
      const eligible=rows.filter(r=>r[4]!=='未设').reduce((a,r)=>a+num(r[5]),0);
      assert.equal(metrics[1],total(4)?(100*eligible/total(4)).toFixed(1)+'%':'—');
      assert.equal(metrics[2],(total(8)/1e4).toFixed(2));
      assert.equal(metrics[3],(total(5)/1e4/new Set(rows.map(r=>r[2])).size).toFixed(2));
      assert.equal(footer[7],(total(5)>total(6)?'+':'')+(100*(total(5)-total(6))/total(6)).toFixed(1)+'%');
      return rows;
    };
    await page.screenshot({path:'work/sales/sales-1440.png',fullPage:true});
    await page.click('#siReveal');
    const first=await reconcile(87);
    for(let width of [320,390,768,1024,1440])await checkWidth(width);
    for(const m of await page.locator('#siPeriod option').allTextContents()){
      await page.click('[data-si-month="'+m+'"]');
      assert.equal(await page.inputValue('#siPeriod'),m);
      const rows=await reconcile(87);
      if(m==='2027-02'){
        await page.selectOption('#siPeriod','2026-02');
        const prev=await reconcile(87);
        assert.deepEqual(rows.map(r=>r[6]),prev.map(r=>r[5]));
      }
    }
    await page.selectOption('#siPeriod','2026-11');
    assert.deepEqual(await reconcile(87),first);
    await page.click('[data-si-pick="郑州"]');
    await reconcile(21);
    await page.click('[data-si-pick="主管 A"]');
    await reconcile(12);
    await page.click('[data-si-pick="炊具"]');
    const cut=await reconcile(4);
    assert.ok(cut.every(r=>r[1]==='郑州 / 主管 A'&&r[3]==='炊具'));
    await page.click('[data-si-alert="missing"]');
    assert.equal(await page.locator('.siScroll tbody tr').count(),1);
    assert.equal(await page.locator('.siScroll tbody td').nth(4).textContent(),'未设');
    assert.equal(await page.locator('.siScroll tfoot td').nth(4).textContent(),'未设');
    await page.click('[data-si-all]');
    assert.deepEqual(await reconcile(4),cut);
    await page.click('[data-si-reset]');
    await page.click('#siReveal');
    await reconcile(87);
    for(const name of ['short','slow','missing']){
      const expected=first.filter(r=>{
        const num=i=>Number(r[i].replaceAll(',',''));
        return name==='short'?num(5)<num(4):name==='slow'?num(8)<num(5)*.8:r[4]==='未设';
      });
      await page.click('[data-si-alert="'+name+'"]');
      const shown=await page.locator('.siScroll tbody tr td:first-child').allTextContents();
      assert.deepEqual(shown,expected.map(r=>r[0]));
      const [download]=await Promise.all([page.waitForEvent('download'),page.click('#siExport')]);
      const content=require('node:fs').readFileSync(await download.path(),'utf8');
      const csv=content.split('\r\n');
      assert.equal(csv.length,expected.length+1);
      assert.ok(csv[0].includes('模拟T+'));
      assert.deepEqual(csv.slice(1).map(r=>r.split(',')[0]),shown.map(x=>'"'+x+'"'));
      if(name==='missing')assert.equal(csv[1].split(',')[6],'""');
      await download.delete();
      await page.click('[data-si-all]');
      await reconcile(87);
      console.log(name,expected.length,'rows matched and exported');
    }
    const source=require('node:fs').readFileSync(__dirname+'/sales_insights.js','utf8');
    const cell=require('node:vm').runInNewContext('('+source.slice(source.indexOf('function csvCell'),source.indexOf('const allowed')).trim()+')');
    for(const bad of ['=1+1',' @x','\t-1','\n+2','＝2'])assert.equal(cell(bad)[1],"'");
    assert.equal(cell('a,"b"'),'"a,""b"""');
    await page.click('[data-si-group="category"]');
    await page.click('[data-si-pick="生活电器"]');
    await reconcile(29);
    await checkWidth(390);
    await page.screenshot({path:'work/sales/sales-390.png',fullPage:true});
    await page.click('#siImport');
    const example=await page.request.get(base+'sales-template.xlsx');
    assert.equal(example.status(),200);
    await page.setInputFiles('#siFile',{name:'monthly.xlsx',mimeType:'application/octet-stream',buffer:await example.body()});
    await page.waitForSelector('#siApply');
    assert.ok((await page.textContent('#siPreview')).includes('4 条'));
    await page.click('#siApply');
    assert.equal(await page.locator('.siScroll tbody tr').count(),4);
    assert.equal(await page.locator('.siScroll tfoot td').nth(6).textContent(),'—');
    assert.equal(await page.locator('.salesInsight .statVal b').first().textContent(),'33.00');
    assert.equal(await page.locator('.salesInsight .statVal b').nth(1).textContent(),'103.6%');
    assert.equal(await page.locator('.siBars').count(),0);
    await checkWidth(390);
    await page.click('[data-si-pick="豫北"]');
    assert.equal(await page.locator('.siScroll tbody tr').count(),2);
    const [exported]=await Promise.all([page.waitForEvent('download'),page.click('#siExport')]);
    const content=require('node:fs').readFileSync(await exported.path());
    await exported.delete();
    await page.click('#siImport');
    await page.setInputFiles('#siFile',{name:'monthly.csv',mimeType:'text/csv',buffer:content});
    await page.click('#siApply');
    assert.equal(await page.locator('.siScroll tbody tr').count(),2);
    assert.equal(await page.locator('.salesInsight .statVal b').first().textContent(),'14.70');
    await page.click('#siRestore');
    await page.click('#siReveal');
    await reconcile(87);
    await page.click('#siBack');
    assert.equal(await page.textContent('#boardCount'),before);
    await checkWidth(390);
    await page.click('#salesOpen');
    await role('manager');
    await page.click('#dashboard');
    await page.waitForSelector('#boardMonth');
    await noAccess();
    await role('employee');
    await noAccess();
    assert.deepEqual(errors,[]);
    console.log('PASS 14 periods, exact totals and YoY, 87/21/12/4/29 rows, 4 roles, 5 widths, XLSX/CSV roundtrip');
  }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});

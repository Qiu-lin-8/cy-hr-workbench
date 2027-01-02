const assert=require('node:assert/strict');
const {chromium}=require('playwright-core');
const fs=require('node:fs');
(async()=>{
  const port=process.env.HR_TEST_PORT;
  if(!port||port==='18974')throw Error('Use test_preview.py incentive_estimate');
  const browser=await chromium.launch({channel:'chrome',headless:true});
  fs.mkdirSync('work/rules',{recursive:true});
  try{
    for(const [layout,w,number,expected] of [['fusion',1360,'S031','915.00'],['classic',390,'P021','895.00']]){
      const page=await browser.newPage({viewport:{width:w,height:870},locale:'zh-CN'});
      page.setDefaultTimeout(16000);
      const errors=[];
      page.on('pageerror',e=>{errors.push(e.message);console.error(e.stack)});
      const click=s=>page.locator(s).first().click();
      const matching=page.locator('.incRecord').filter({hasText:number});
      const fill=(key,v)=>page.fill('#incentiveForm [name='+key+']',v);
      await page.goto(`http://127.0.0.1:${port}/?layout=${layout}#desk`);
      await click('[data-module=incentives]');
      await click('#incentiveNew');
      const target=await page.evaluate(n=>flowState.incentives.eligible.find(p=>p.number===n).employee,number);
      await page.selectOption('#incentiveEmployee',target);
      await click('#incEstimate summary');
      for(const amount of ['-10','0','10.123','abc']){
        await page.fill('#incBase',amount);
        assert.ok(await page.isDisabled('#incAdopt'));
      }
      await page.fill('#incBase','0.01');
      assert.match(await page.textContent('#incPreview'),/0\.01 元/);
      await click('#incAdopt');
      await page.fill('#incBase','1000');
      await click('#incAdopt');
      assert.equal(await page.locator('.incPart').count(),1);
      assert.equal(await page.inputValue('#incentiveParts [name=amount]'),expected);
      assert.equal(await page.inputValue('#incentiveForm [name=total]'),'');
      assert.equal(await page.inputValue('#incentiveForm [name=source]'),'');
      assert.ok(await page.isDisabled('#incAdopt'));
      assert.ok(await page.locator('#dialog').evaluate(d=>d.scrollWidth<=d.clientWidth+1));
      await page.screenshot({path:'work/rules/estimate'+w+'.png'});
      await click('[data-inc-remove]');
      assert.equal(await page.locator('.incEstimateRow').count(),0);
      await click('#incAdopt');
      await page.selectOption('#incentiveEmployee',{index:0});
      await page.selectOption('#incentiveEmployee',target);
      assert.equal(await page.inputValue('#incBase'),'');
      assert.equal(await page.locator('.incEstimateRow').count(),0);
      await fill('source','DEMO-'+number);
      await fill('total',String(Number(expected)+5));
      await fill('label','其他');
      await fill('amount','2');
      await click('#incEstimate summary');
      await page.fill('#incBase','1000');
      await click('#incAdopt');
      assert.equal(await page.locator('.incPart').count(),2);
      assert.equal(await page.inputValue('#incentiveForm [name=total]'),String(Number(expected)+5));
      assert.equal(await page.inputValue('#incentiveForm [name=source]'),'DEMO-'+number);
      await click('#incentiveSave');
      await matching.waitFor();
      assert.match(await matching.textContent(),/差额待核实/);
      assert.equal(await matching.locator('[data-inc-check]').count(),0);
      await matching.locator('[data-inc-edit]').click();
      await fill('adjustment','3');await fill('voucher','DEMO-VOUCHER');await fill('reason','原表补充凭证');
      await click('#incentiveSave');
      await matching.locator('[data-inc-check]').click();
      assert.ok((await page.textContent('#incentiveForm')).includes('奖励试算（演示）'));
      await fill('reviewer','核实员');
      await click('#incentiveConfirm');
      await page.waitForSelector('#incentiveForm',{state:'hidden'});
      assert.match(await matching.textContent(),/已确认/);
      await page.reload();await click('[data-module=incentives]');
      assert.match(await matching.textContent(),/奖励试算（演示）/);
      await matching.locator('[data-pay-open]').click();
      assert.ok((await page.textContent('#payForm')).includes(String(Number(expected)+5)));
      await click('#close');
      await click('#toOverview');
      // Both roles render the same six tiles. Wait for activation and the boss projection.
      const hrView=await page.evaluate(()=>viewToken);
      const bossRead=page.waitForResponse(r=>new URL(r.url()).pathname==='/flow'
        &&r.request().method()==='POST'&&r.request().postDataJSON().action==='read'
        &&r.request().headers()['x-view']!==hrView);
      await page.selectOption('#viewRole','boss');
      const response=await bossRead;
      assert.ok(response.ok());
      const projection=await response.json();
      await page.waitForFunction(()=>roleView.role==='boss'&&!switching&&flowState?.executive);
      await click('[data-module=incentives]');
      await page.waitForSelector('#moduleDetail');
      assert.equal(await page.locator('#incentiveNew').count(),0);
      for(const result of [projection,await page.evaluate(()=>flowState)]){
        assert.ok(result.incentives.confirmed>=1);
        for(const key of ['eligible','rows'])assert.ok(!(key in result.incentives));
        for(const key of ['people','rows','cases'])assert.ok(!(key in result.pay));
        assert.doesNotMatch(JSON.stringify(result),/奖励试算（演示）|DEMO-VOUCHER|原表补充凭证|核实员/);
      }
      assert.doesNotMatch(await page.locator('body').textContent(),/奖励试算（演示）|DEMO-VOUCHER|原表补充凭证|核实员/);
      assert.deepEqual(errors,[]);
      console.log(layout,w,'PASS score estimate, duplicate/identity guards, correction voucher, confirmation, payroll and privacy');
      await page.close();
    }
  }finally{await browser.close()}
})();

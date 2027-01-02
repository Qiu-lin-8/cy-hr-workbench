'use strict';
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');
(async()=>{
  const port=process.env.HR_TEST_PORT;
  if(!port||port==='18974')throw Error('Use test_preview.py to run in isolation');
  const browser=await chromium.launch({channel:'chrome',headless:true});
  const base=`http://127.0.0.1:${port}/`;
  try{
    const context=await browser.newContext();
    const boss=await context.newPage(),hr=await context.newPage(),errors=[];
    for(const page of [boss,hr]){
      page.on('pageerror',e=>errors.push(String(e)));
      page.setDefaultTimeout(7000);
    }
    const file=await boss.request.get(base+'ledger-example.xlsx');
    assert(file.ok());
    const source={name:'monthly.xlsx',mimeType:'application/octet-stream',buffer:await file.body()};
    const preview=async()=>{
      await boss.click('#siImport');await boss.setInputFiles('#siFile',source);
      await boss.waitForSelector('#siApply');
    };
    const send=async()=>{
      await preview();await boss.click('#siHand');await boss.click('#siSend');
      await boss.waitForSelector('.siReceipt:has-text("等待 HR 核对")');
    };
    const receive=async()=>{
      await hr.waitForSelector('#lgInbox');
      assert(await hr.isDisabled('#lgPick'));
      assert(await hr.isDisabled('#lgTry'));
      await hr.click('#lgInbox');
      await hr.waitForSelector('#lgSave');
      assert.match(await hr.innerText('#lgCheck'),/95\.75/);
    };
    const load=async layout=>{
      for(const page of [boss,hr]){
        await page.setViewportSize(layout==='classic'?{width:375,height:812}:{width:1366,height:900});
        await page.goto(base+`?layout=${layout}#desk`);
        await page.waitForSelector('#deskMonth');
      }
      await boss.selectOption('#viewRole','boss');
      await boss.waitForFunction(()=>!switching&&roleView.role==='boss'&&!!flowState);
      await boss.click('#operations');await boss.waitForSelector('#siImport');
      assert.equal(await boss.locator('#siHand').count(),0);
    };
    await load('fusion');
    await preview();await boss.click('#siHand');await boss.click('#siCancel');
    await boss.click('#siApply');assert.match(await boss.innerText('.siNotice'),/仅本页分析/);
    assert.equal(await hr.evaluate(async()=>!!(await flowApi({action:'read'})).handoff),false);
    await send();
    await preview();assert.equal(await boss.locator('#siHand').count(),0);await boss.click('#close');
    await hr.waitForFunction(()=>flowState?.handoff?.stage==='pending');
    assert.equal(await hr.evaluate(()=>!!flowState.ledger),false);
    await hr.click('[data-module=performance]');await hr.click('#ledgerImport');
    await receive();
    await hr.click('.lgInbox summary');await hr.fill('#lgReturnNote','  ');await hr.click('#lgReturn');
    assert.match(await hr.innerText('#lgMessage'),/请填写/);
    const note='请核实回款 & 到账单号';
    await hr.fill('#lgReturnNote',note);await hr.click('#lgReturn');
    await hr.waitForSelector('#lgMessage:has-text("已退回")');
    await boss.click('#siRefresh');await boss.waitForSelector('.siReceipt:has-text("已退回")');
    assert((await boss.innerText('.siReceipt')).includes(note));
    assert(await hr.isEnabled('#lgPick'));
    await hr.click('#close');
    console.log('PASS fusion preview, explicit send, live receipt, HR preview, return with escaped reason');
    await load('classic');
    await hr.click('#reviews');await hr.waitForSelector('#ledgerImport');
    await send();
    await hr.click('#ledgerImport');await receive();
    await hr.fill('#ledgerForm [name=ref]','DEMO-交接联测');await hr.check('#ledgerForm [name=checked]');
    await hr.click('#lgSave');await hr.waitForSelector('[data-lg-review]');
    assert(await hr.isEnabled('#lgPick'));
    assert.equal(await hr.locator('#lgInbox').count(),0);
    assert.equal(await hr.evaluate(()=>$('ledgerForm').scrollWidth-$('ledgerForm').clientWidth<=2),true);
    await hr.locator('[data-lg-review]').first().click();await hr.waitForSelector('[data-ledger-source]');
    assert.equal(await hr.locator('#archive .score strong').first().innerText(),'95.75');
    await boss.click('#siRefresh');await boss.waitForSelector('.siReceipt:has-text("已写入考评")');
    assert.match(await boss.innerText('.siNotice'),/DEMO-交接联测/);
    await preview();await boss.click('#siHand');await boss.click('#siSend');
    await boss.waitForSelector('#siResult:not(:empty)');
    await boss.waitForFunction(()=>!sending);
    assert((await boss.innerText('#siResult')).length>0);
    assert.equal(await boss.evaluate(()=>flowState.ledger.version),1);
    assert.deepEqual(errors,[]);
    console.log('PASS classic mobile handoff, save, linked review, accepted state and duplicate prevention');
  }finally{await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1});

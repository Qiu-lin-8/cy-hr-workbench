'use strict';
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');
(async()=>{
 const port=process.env.HR_TEST_PORT;
 if(!port||port==='18974')throw Error('Use test_preview.py to run in isolation');
 const b=await chromium.launch({channel:'chrome',headless:true});
 try{
  const page=await b.newPage({viewport:{width:1440,height:920},locale:'zh-CN'});
  const errors=[];
  page.on('pageerror',e=>errors.push(String(e)));
  page.setDefaultTimeout(12000);
  const click=s=>page.locator(s).first().click();
  const enter=async role=>{await page.selectOption('#viewRole',role);await page.waitForFunction(r=>!switching&&roleView.role===r&&!!flowState,role)};
  const home=async layout=>{await page.goto(`http://127.0.0.1:${port}/?layout=${layout}#desk`);await page.waitForSelector('#deskMonth')};
  await home('fusion');
  await click('[data-module=performance]');await click('#ledgerImport');await click('#lgTry');
  await page.waitForSelector('#lgSave');assert((await page.innerText('#lgCheck')).includes('95.75'));
  await page.fill('#ledgerForm [name=ref]','DEMO-联动原表');await page.check('#ledgerForm [name=checked]');
  await page.screenshot({path:'work/sales/bridge.png'});
  await click('#lgSave');
  await page.waitForSelector('[data-lg-review]');
  await click('[data-lg-review]');
  await page.waitForSelector('[data-ledger-source]');
  assert.equal(await page.locator('#archive .score strong').first().innerText(),'95.75');
  await click('[data-ledger-source]');await page.waitForSelector('#lgBooks details');await click('#close');
  await enter('boss');
  assert((await page.innerText('.fsRegions')).includes('实绩单 v1'));
  await click('[data-fs-region="郑州"]');
  await page.waitForSelector('#siDetail');
  assert((await page.innerText('#siDetail')).includes('0012'));
  assert((await page.innerText('.siNotice')).includes('DEMO-联动原表'));
  await enter('hr');
  await page.setViewportSize({width:390,height:844});
  await home('classic');await click('#reviews');await click('#ledgerImport');
  await page.waitForSelector('[data-lg-review]');
  assert((await page.innerText('#lgBooks')).includes('95.75'));
  await click('#lgTry');await page.waitForSelector('#lgCheck .lgLine');
  assert.equal(await page.locator('#lgSave').count(),0);
  await page.screenshot({path:'work/sales/bridge390.png'});
  assert(await page.locator('#dialog').evaluate(e=>e.scrollWidth<=e.clientWidth+1));
  await click('#close');await enter('employee');
  assert.equal(await page.evaluate(()=>flowState.ledger),undefined);
  assert.deepEqual(errors,[]);
  console.log('PASS link, actual preview, HR/management/employee, monthly score, source, regional metrics, layouts, repeat import');
 }finally{await b.close()}
})()

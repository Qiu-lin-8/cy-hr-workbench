'use strict';
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');
(async()=>{
 const port=process.env.HR_TEST_PORT;
 if(!port||port==='18974')throw Error('Only use with a disposable SQLite server');
 const browser=await chromium.launch({headless:true,channel:'chrome'});
 try{
   const p=await browser.newPage({viewport:{width:1280,height:818}});
   p.setDefaultTimeout(12000);
   const errors=[];
   p.on('pageerror',e=>errors.push(e.message));
   const ask=async t=>{
     await p.fill('#cpQuery',t);await p.press('#cpQuery','Enter');await p.waitForFunction(t=>document.querySelector('#cpAnswer').dataset.question===t,t);
     return p.innerText('#cpAnswer');
   };
   await p.goto('http://127.0.0.1:'+port+'/?layout=fusion#reviews');
   await p.waitForSelector('#ledgerImport');
   await p.selectOption('#viewRole','hr');
   await p.waitForFunction(()=>!switching&&!!flowState);
   if(await p.evaluate(()=>roleView.month==='2026-11')){
    await p.click('#desk');await p.selectOption('#deskMonth','2026-12');
    await p.waitForFunction(()=>!switching&&roleView.month==='2026-12');
   }
   await p.click('#reviews');await p.click('#ledgerImport');await p.click('#lgTry');
   await p.waitForSelector('#lgSave');await p.fill('#ledgerForm [name=ref]','复核助手联测');
   await p.check('#ledgerForm [name=checked]');await p.click('#lgSave');await p.click('[data-lg-review]');
   await p.waitForSelector('#archive [data-ledger-source]');
   await p.click('#askHR');await p.waitForSelector('#cpAnswer h3');
   const detail=await p.innerText('#cpAnswer');
   assert(detail.includes('95.75')&&detail.includes('复核助手联测')&&detail.includes('待复核'),detail);
   const result=await ask('哪个区域销售额最高');
   assert(result.includes('郑州')&&result.includes('复核助手联测')&&result.includes('0012'),result);
   await p.locator('[data-cp-go]').first().click();
   await p.waitForSelector('#lgBooks');assert((await p.innerText('#lgBooks')).includes('复核助手联测'));
   await p.click('#close');await p.selectOption('#viewRole','boss');await p.waitForFunction(()=>!switching&&roleView.role==='boss');
   await p.click('#askHR');await p.waitForSelector('#cpAnswer h3');
   assert((await ask('本月销售实绩单')).includes('复核助手联测'));
   await p.locator('[data-cp-go]').first().click();
   await p.waitForSelector('#siDetail');assert((await p.innerText('.siNotice')).includes('复核助手联测'));
   await p.click('#desk');await p.waitForSelector('#deskMonth');
   await p.setViewportSize({width:390,height:844});
   await p.click('#askHR');await p.waitForSelector('#cpAnswer h3');
   const second=await ask('0012的考评依据');
   assert(second.includes('95.75')&&second.includes('复核助手联测'),second);
   await p.locator('[data-cp-go]').first().click();
   await p.waitForSelector('#archive .score strong');assert((await p.innerText('#archive')).includes('95.75'));
   await p.click('#askHR');await p.waitForSelector('#cpAnswer h3');
   const earlier=await ask('11月的0012绩效');assert(earlier.includes('91.70')&&!earlier.includes('复核助手联测'),earlier);
   await p.locator('[data-cp-go]').first().click();await p.waitForFunction(()=>document.querySelector('#whichMonth')?.value==='2026-11');
   assert((await p.innerText('#archive')).includes('91.70'));
   await p.selectOption('#viewRole','employee');await p.waitForFunction(()=>!switching&&roleView.role==='employee');
   await p.click('#askHR');await p.waitForSelector('#cpAnswer h3');
   assert((await ask('本月销售实绩单')).includes('权限'));
   assert.deepEqual(errors,[]);console.log('PASS copilot linked records with confirmed example, exact appraisal and source book');
 }finally{await browser.close()}
})()

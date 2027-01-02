'use strict';
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');
require('node:fs').mkdirSync('work/copilot',{recursive:true});
(async()=>{
 const port=process.env.HR_TEST_PORT;
 if(!port||port==='18974')throw Error('Use code/test_preview.py copilot to create an isolated test site');
 const browser=await chromium.launch({headless:true,channel:'chrome'});
 try{
  for(const [layout,width] of [['fusion',1366],['classic',390],['fusion',320]]){
   const page=await browser.newPage({viewport:{width,height:812},locale:'zh-CN'});
   page.setDefaultTimeout(15000);
   const errors=[],calls=[];
   page.on('pageerror',e=>errors.push(e.message));
   page.on('request',r=>{if(r.url().endsWith('/flow'))calls.push(r.postDataJSON().action)});
   await page.goto(`http://127.0.0.1:${port}/?layout=${layout}#desk`);
   const fit=async()=>assert(await page.evaluate(()=>[document.documentElement,...document.querySelectorAll('#hrAssistant[open],#cpAnswer')].every(e=>e.scrollWidth<=e.clientWidth+1)));
   const launch=async()=>{
    await page.waitForFunction(()=>!switching&&!!flowState);
    await page.click('#askHR');await page.waitForSelector('#cpAnswer h3');
    await fit();
   };
   const ask=async(q,...words)=>{
    await page.fill('#cpQuery',q);await page.press('#cpQuery','Enter');
    await page.waitForFunction(t=>document.querySelector('#cpAnswer')?.dataset.question===t,q);
    const answer=await page.innerText('#cpAnswer');
    for(const word of words)assert(answer.includes(word),`"${q}" missing ${word}\n${answer}`);
    await fit();return answer;
   };
   const close=async()=>{await page.click('#cpClose');await page.waitForSelector('#hrAssistant',{state:'detached'})};
   const role=async r=>{await close();await page.selectOption('#viewRole',r);await launch()};
   await page.waitForSelector('#deskMonth');await launch();
   await ask('本月考评完成率是多少','6 / 12','50.00%');
   await ask('哪个岗位缺人','2 人','渠道销售代表');
   await ask('哪些人还差复核','1 人','0012');
   await ask('本月回款达成率','99.40%');
   await ask('0126的绩效为什么是这个分数','沈遥','98.30','79,200','演示月报-0126','98 × 70%','一致');
   await page.screenshot({path:'work/copilot/assistant'+width+'.png'});
   await ask('她的回款呢','沈遥','99.00%');
   await ask('上个月呢','上月');
   await ask('查一下不存在的绩效','没有找到');
   await ask('12月工号9999的考评来源','未在');
   await ask('林悦的考评','多条记录');
   await ask('当前区域回款','没有已保存');
   await ask('我的培训','培训');
   await ask('本月有多少笔激励差额','200.00','DEMO-J08');
   await ask('月报什么地方需要处理','3 条','何川');
   await page.locator('[data-cp-go]').filter({hasText:'何川'}).first().click();
   await page.waitForSelector('#monthly #detail');assert((await page.innerText('#detail')).includes('何川'));
   await page.click('#desk');await page.waitForSelector('#deskMonth');await launch();
   await ask('哪些候选人还需要面试','方晴','DEMO-J01');
   await ask('方晴简历里有回款经验吗','门店销售','面试');
   await page.locator('[data-cp-go]').first().click();
   await page.waitForSelector('#archive .candidate');
   assert((await page.innerText('#archive')).includes('方晴'));
   await launch();
   assert((await page.innerText('#cpAnswer')).includes('方晴'));
   await ask('周末天气怎么样','试试');
   await ask('把所有人自动淘汰','人工');
   await ask('2029年3月的业绩','月份');
   await role('boss');
   let answer=await ask('奖金还差多少','待核','薪酬');
   assert(!/200\.00|DEMO-J08|660\.00|860\.00/.test(answer));
   answer=await ask('方晴的简历','权限');assert(!answer.includes('门店销售'));
   await ask('老板需要优先关注什么','复核');
   await role('manager');
   answer=await ask('团队绩效','分管');assert(!answer.includes('方晨'));
   await ask('查下招聘名单','权限');
   await role('employee');
   answer=await ask('我的绩效','98.30','沈遥');
   assert(!answer.includes('演示月报-0126'));
   await ask('其他员工的工资','权限');
   await ask('我的培训','培训');
   await close();
   assert.equal(await page.locator('#cpAnswer').count(),0);
   assert.deepEqual(errors,[]);assert(calls.every(a=>a==='read'));
   console.log('PASS',layout,width,'4 perspectives, local classification, follow-up, evidence, scope, navigation and read-only');
   await page.close();
  }
 }finally{await browser.close()}
})()

const assert=require('node:assert/strict');
const {chromium}=require('playwright-core');
const fs=require('node:fs');
(async()=>{
  const port=process.env.HR_TEST_PORT;
  if(!port||port==='18974')throw Error('Use test_preview.py executive');
  const browser=await chromium.launch({channel:'chrome',headless:true});
  fs.mkdirSync('work/rules',{recursive:true});
  try{
    for(const [layout,w] of [['fusion',1360],['classic',390]]){
      const page=await browser.newPage({viewport:{width:w,height:870},locale:'zh-CN'});
      page.setDefaultTimeout(10000);
      const errors=[];
      page.on('pageerror',e=>{errors.push(e.message);console.error(e.stack)});
      const go=key=>page.locator('[data-ex-go='+key+']').first().click();
      const card=page.locator('.exOverview');
      const text=()=>card.innerText();
      await page.goto(`http://127.0.0.1:${port}/?layout=${layout}#desk`);
      await page.waitForSelector('#deskMonth');
      assert.equal(await card.count(),0);
      await page.selectOption('#viewRole','boss');
      await card.waitFor();
      assert.match(await text(),/94,000 元/);
      assert.match(await text(),/0 \/ 12 人 · 0%/);
      assert.match(await text(),/2 \/ 6 人/);
      await card.screenshot({path:`work/rules/exec-${layout}.png`});
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      await go('sample');
      assert.match(await page.locator('#body').innerText(),/79,200 元/);
      await page.locator('#body [data-ex-go=performance]').click();
      await page.waitForSelector('#moduleDetail');
      const leave=async()=>{
        await page.keyboard.press('Escape');
        await page.waitForFunction(()=>!deskModule);
      };
      await leave();
      await go('scope');
      assert.match(await page.locator('#body').innerText(),/至少 3 人/);
      await page.locator('#close').click();
      for(const module of ['training','relations','incentives']){
        await go(module);
        await page.waitForSelector('#moduleDetail');
        assert.equal(await page.evaluate(()=>deskModule),module);
        await leave();
      }
      await page.selectOption('#deskMonth','2027-01');
      await card.getByText('暂无可用样本').waitFor();
      assert.match(await text(),/未登记销售考评/);
      await page.selectOption('#viewRole','hr');
      await card.waitFor({state:'detached'});
      assert.deepEqual(errors,[]);
      console.log('Executive overview, sample drilldown, module links, month & role refresh',layout,w,'passed');
      await page.close();
    }
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

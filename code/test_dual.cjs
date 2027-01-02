'use strict';
const assert=require('node:assert/strict');
const {chromium}=require('playwright-core');
(async()=>{
  const port=process.env.HR_TEST_PORT;
  if(!port||Number(port)===18974)throw Error('Use test_preview.py with a temporary database');
  const browser=await chromium.launch({channel:'chrome',headless:true});
  try{
    const context=await browser.newContext({viewport:{width:1400,height:860},locale:'zh-CN'});
    const page=await context.newPage();
    page.setDefaultTimeout(12000);
    const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    const click=selector=>page.locator(selector).first().click();
    const atDesk=async()=>{await page.waitForSelector('#deskMonth');await page.waitForFunction(()=>!switching&&!busy&&!sending)};
    const assertFusion=async()=>{
      assert.equal(await page.locator('html').getAttribute('data-layout'),'fusion');
      assert.ok(page.url().includes('layout=fusion'));
      assert.equal(await page.locator('#layoutToggle').count(),0);
    };
    const tiles=()=>page.locator('.hubTile').allTextContents();
    const checkMonth=async m=>{
      await page.selectOption('#deskMonth',m);
      await page.waitForFunction(m=>!switching&&roleView.month===m&&!!flowState,m);
      const prev=await tiles();
      assert.equal(prev.length,6);
      await assertFusion();
      assert.deepEqual(await tiles(),prev);
      assert.equal(await page.locator('#deskMonth').inputValue(),m);
    };
    await page.goto('http://127.0.0.1:'+port+'/?layout=fusion#desk');
    await atDesk();
    for(const month of ['2026-11','2026-12','2027-01','2027-02']){
      await checkMonth(month);
      await click('[data-module=hiring]');
      assert.equal(await page.locator('[data-hire-case]').count(),await page.evaluate(()=>Object.values(flowState.recruitment).reduce((a,b)=>a+b,0)));
      await click('#toOverview');
    }
    await checkMonth('2026-12');
    await click('[data-fs-metric="2"]');
    await assertFusion();
    assert.equal(await page.locator('[data-fs-metric="2"]').getAttribute('aria-pressed'),'true');
    await page.evaluate(()=>request('fixed'));
    const batch=await page.evaluate(()=>activeBatch);
    assert.ok(await page.evaluate(()=>keepWork&&!!data));
    await click('[data-module=hiring]');
    await click('[data-hire-phase=screened]');
    assert.equal(await page.locator('[data-hire-case]:visible').count(),await page.evaluate(()=>flowState.recruitment.screened));
    await click('#addModuleEvent');
    const event='联测候选人回访';
    const agenda=page.locator('.faDialog');
    await agenda.locator('input[name=title]').fill(event);
    assert.equal(await agenda.locator('select[name=module]').inputValue(),'2');
    await agenda.locator('button[type=submit]').click();
    await agenda.waitFor({state:'hidden'});
    await page.waitForSelector('#businessCard[open]');
    assert.equal(await page.locator('[data-hire-phase=screened]').getAttribute('aria-pressed'),'true');
    await page.keyboard.press('Escape');
    const row=page.locator('.faEvent').filter({hasText:event});
    await row.locator('.faTick').click();
    await row.locator('.faTick[aria-pressed=true]').waitFor();
    await assertFusion();
    assert.equal(await row.locator('.faTick').getAttribute('aria-pressed'),'true');
    await row.locator('.faOpen').click();
    await click('.faDialog [data-fa^="module:"]');
    await click('[data-hire-case]');
    await page.waitForSelector('#addCandidate');
    const peer=await page.context().newPage();
    peer.setDefaultTimeout(12000);
    await peer.goto('http://127.0.0.1:'+port+'/?layout=classic#desk');
    await peer.waitForSelector('.hubTile');
    assert.equal(new URL(peer.url()).searchParams.get('layout'),'fusion');
    assert.equal(await peer.locator('#layoutToggle').count(),0);
    const peerCount=await peer.evaluate(()=>flowState.recruitment.applied);
    await click('#addCandidate');await click('#fillDemo');
    const name='跨页联测'+Date.now().toString().slice(-6);
    await page.fill('#flowForm [name=name]',name);
    await click('#flowForm button[type=submit]');
    await page.waitForFunction(name=>!sending&&flowState.candidates.some(c=>c.name===name),name);
    await peer.waitForFunction(n=>flowState.recruitment.applied===n+1,peerCount);
    await peer.click('[data-module="hiring"]');
    assert.ok((await peer.locator('.hireCases').textContent()).includes(name));
    await peer.close();
    console.log('PASS legacy-layout URL redirected to fusion and sibling tab refreshed its HR scope');
    await click('#desk');await atDesk();
    assert.equal(await page.evaluate(()=>activeBatch),batch);
    await page.reload();await atDesk();
    assert.equal(await row.locator('.faTick').getAttribute('aria-pressed'),'true');
    await page.keyboard.press('Control+k');await page.fill('#fusionQuery',name);
    await page.locator('#fusionMatches [role=option]').filter({hasText:name}).first().click();
    await page.waitForSelector('#archive');
    assert.ok((await page.locator('#archive').textContent()).includes(name));
    await click('#home');await page.waitForSelector('#monthly');
    await assertFusion();
    assert.equal(await page.evaluate(()=>activeBatch),batch);
    await click('#desk');await atDesk();
    await page.setViewportSize({width:390,height:844});
    for (const layout of ['fusion']){
      await click('#inbox');await page.waitForSelector('#queueTitle');await page.waitForSelector('.faAgenda');
      const top=(await page.locator('#queueTitle').boundingBox()).y;
      assert.ok(top<565,'Task list starts too low: '+top);
      await page.evaluate(()=>openHR('calendar'));await page.waitForSelector('.faCalendar');
      await page.goBack();await page.waitForSelector('#queueTitle');
      await click('#desk');await atDesk();
      for(const tile of ['staffing','hiring','training','performance','incentives','relations']){
        await click(`[data-module="${tile}"]`);
        await page.waitForSelector('#moduleTitle');
        assert.equal(await page.locator('#businessCard[open]').count(),layout==='fusion'?1:0);
        if(tile==='performance'){
          await click('.stageChoices [data-desk=reviewed]');
          assert.ok((await page.locator('#queueTitle').textContent()).includes('已复核'));
        }
        await click('#toOverview');
      }
    }
    assert.deepEqual(errors,[]);
    console.log('PASS fusion only, 4 months, 6 modules, mobile inbox/history, candidate, agenda, refresh, worksheet continuity');
  }finally{await browser.close()}
})()

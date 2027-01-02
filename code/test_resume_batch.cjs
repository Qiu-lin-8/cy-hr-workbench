// Run only against an isolated copy with its own virtual data.
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');
(async()=>{
  const browser=await chromium.launch({channel:'chrome',headless:true});
  try{
    const page=await browser.newPage({viewport:{width:1280,height:800}});
    page.setDefaultTimeout(5000);
    const errors=[];
    page.on('pageerror',error=>{errors.push(error.message);console.error(error.message)});
    await page.goto('http://127.0.0.1:'+(process.env.HR_TEST_PORT||'18976')+'/#hiring');
    await page.waitForSelector('#batchCandidates');
    const start=await page.evaluate(()=>flowState.candidates.length);
    await page.click('[data-stage=hired]');
    assert.ok((await page.locator('.rbCard').textContent()).includes('候选人简历'));
    await page.click('[data-stage=all]');
    const prior=await page.evaluate(()=>flowState.candidates.find(c=>!c.resumeFile)?.id);
    assert.ok(prior);
    await page.evaluate(id=>{chosen.hiring=id;listView()},prior);
    await page.click('#seeResume');
    await page.locator('#rbOriginalPick').setInputFiles({name:'补传原始简历.txt',mimeType:'text/plain',buffer:Buffer.from('历史候选人原始材料\n渠道经验说明')});
    await page.click('#rbOriginalSave');
    await page.getByRole('link',{name:'下载原始文件'}).waitFor();
    assert.match(await page.locator('#rbOriginalContent').innerText(),/渠道经验说明/);
    await page.click('#close');
    assert.match(await page.locator('.rbCard').textContent(),/补传原始简历.txt/);
    await page.click('#batchCandidates');
    await page.click('#rbDemo');
    await page.waitForFunction(()=>document.querySelectorAll('.rbRow').length===3&&!document.querySelector('#rbDemo').disabled);
    for(const i of [0,2]){
      const row=page.locator('.rbRow').nth(i);
      if((await row.locator('.rbFlag').textContent()).startsWith('同名')){
        if(!await row.evaluate(el=>el.open))await row.locator('summary').first().click();
        await row.locator('[data-key=confirmName]').check();
      }
    }
    await page.waitForFunction(()=>document.querySelector('#rbCommit').textContent.includes('（2）'));
    assert.match(await page.locator('.rbFlag').nth(1).textContent(),/邮箱重复/);
    await page.click('#rbCompare>summary');
    const matrix=page.locator('#rbMatrix');
    assert.equal(await matrix.locator('thead th').count(),3);
    assert.deepEqual(await matrix.locator('tbody b').allTextContents(),['75%','25%']);
    assert.match(await matrix.textContent(),/渠道开发/);
    assert.match(await matrix.textContent(),/未提及/);
    assert.match(await matrix.textContent(),/第 3 行/);
    await page.getByLabel('权重 1',{exact:true}).fill('0');
    assert.match(await matrix.textContent(),/正整数/);
    await page.getByLabel('权重 1',{exact:true}).fill('20');
    assert.match(await matrix.textContent(),/合计/);
    await page.getByLabel('权重 2',{exact:true}).fill('55');
    await page.getByLabel('维度 1',{exact:true}).selectOption('回款跟进');
    assert.match(await matrix.textContent(),/维度重复/);
    await page.getByLabel('维度 1',{exact:true}).selectOption('对账结算');
    assert.deepEqual(await matrix.locator('tbody b').allTextContents(),['55%','45%']);
    await page.click('#rbSize');
    assert.equal(await matrix.locator('tbody tr').count(),5);
    await page.click('#rbSize');
    assert.equal(await matrix.locator('tbody tr').count(),4);
    await page.setViewportSize({width:390,height:844});
    assert.ok(await page.evaluate(()=>document.querySelector('dialog').scrollWidth<=document.querySelector('dialog').clientWidth));
    assert.ok(await matrix.evaluate(el=>el.scrollWidth>el.clientWidth));
    assert.ok(await matrix.locator('td').first().isVisible());
    await page.setViewportSize({width:1280,height:800});
    await page.click('#rbCompare>summary');
    await page.click('#rbCommit');
    await page.waitForFunction(()=>document.querySelector('#rbReport').textContent.includes('已登记 2 份'));
    await page.click('#rbDone');
    assert.equal(await page.evaluate(()=>flowState.candidates.length),start+2);
    await page.click('#seeResume');
    assert.match(await page.locator('.rbFull').textContent(),/维护郑州片区/);
    const originalLink=page.getByRole('link',{name:'下载原始文件'});
    await originalLink.waitFor();
    const [download]=await Promise.all([page.waitForEvent('download'),originalLink.click()]);
    assert.match(download.suggestedFilename(),/徐辰.*\.txt$/);
    const bytes=require('node:fs').readFileSync(await download.path()).toString('utf8');
    assert.match(bytes,/姓名：徐辰/);
    assert.match(bytes,/维护郑州片区/);
    await page.click('#close');
    await page.reload();
    await page.waitForSelector('#batchCandidates');
    assert.equal(await page.evaluate(()=>flowState.candidates.length),start+2);
    await page.setViewportSize({width:390,height:844});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    const ref=await page.evaluate(async()=>{
      const month=roleView.month,suffix=Date.now(),ref='REQ-'+suffix;
      flowState=await flowApi({action:'staffing_save',month,reference:'虚构招聘计划',capacity:2,
        department:'区域销售'+suffix,role:'渠道主管',requestRef:ref,requested:1,due:month+'-27'});
      return ref;
    });
    const id=Date.now();
    await page.click('#batchCandidates');
    await page.setInputFiles('#rbFiles',[
      {name:'新候选人.txt',mimeType:'text/plain',buffer:Buffer.from('姓名：李瑜\n邮箱：test.'+id+'@example.org\n'+'虚构经验'.repeat(399)+'文末核对')},
      {name:'无正文.txt',mimeType:'text/plain',buffer:Buffer.from(' ')}]);
    await page.waitForFunction(()=>document.querySelectorAll('.rbRow').length===2&&!document.querySelector('#rbDemo').disabled);
    if(await page.locator('.rbSame').isVisible())await page.locator('[data-key=confirmName]').check();
    await page.waitForFunction(()=>!document.querySelector('#rbCommit').disabled);
    assert.match(await page.locator('.rbFlag').last().textContent(),/正文/);
    assert.ok(await page.evaluate(()=>document.querySelector('dialog').scrollWidth<=document.querySelector('dialog').clientWidth));
    const select=page.locator('.rbRow select');
    await select.selectOption({label:await select.locator('option',{hasText:ref}).textContent()});
    await page.click('#rbCompare>summary');
    assert.match(await matrix.textContent(),/本岗位暂无/);
    await page.selectOption('#rbGroup','渠道主管');
    assert.match(await matrix.textContent(),/李瑜/);
    assert.match(await matrix.textContent(),/目标管理/);
    assert.match(await matrix.textContent(),/0%/);
    assert.ok(await page.locator('#rbCommit').isEnabled());
    await page.click('#rbCompare>summary');
    await page.click('#rbCommit');
    await page.waitForFunction(()=>document.querySelector('#rbReport').textContent.includes('已登记 1 份'));
    await page.click('#rbDone');
    assert.equal(await page.evaluate(()=>flowState.candidates.find(c=>c.id===chosen.hiring).role),'渠道主管');
    await page.click('#seeResume');
    assert.match(await page.locator('.rbFull').textContent(),/文末核对/);
    await page.click('#close');
    await page.click('#batchCandidates');
    await page.setInputFiles('#rbFiles',{name:'重复.txt',mimeType:'text/plain',buffer:Buffer.from('姓名：测试\n邮箱：TEST.'+id+'@example.org')});
    await page.waitForFunction(()=>document.querySelector('.rbFlag')?.textContent.includes('邮箱已登记'));
    assert.ok(await page.locator('#rbCommit').isDisabled());
    await page.click('#rbDone');
    for(const role of ['boss','manager','employee']){
      await page.selectOption('#viewRole',role);
      await page.waitForFunction(r=>roleView.role===r&&viewId==='desk'&&flowState?.candidates?.length===0,role);
      assert.equal(await page.evaluate(async()=> (await demoFetch('/resume-preview',{method:'POST',headers:{'X-HR-Demo':'1'},body:'fake'})).status),403);
      assert.equal(await page.evaluate(async()=>JSON.stringify(await flowApi({action:'read'})).includes('文末核对')),false);
    }
    assert.deepEqual(errors,[]);
    console.log('PASS · desktop, mobile, existing hire, batch dedup, evidence by job, weights, unranked coverage, per-row positions, reload, long text, 3 non-HR views');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

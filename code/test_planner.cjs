// Run via code/test_preview.py planner in a fresh disposable SQLite store.
const assert=require('node:assert/strict');
const {chromium}=require('playwright-core');
(async()=>{
  const port=process.env.HR_TEST_PORT;
  if(!port||port==='18974')throw Error('Use code/test_preview.py planner');
  const base='http://127.0.0.1:'+port,errors=[];
  const browser=await chromium.launch({channel:'chrome',headless:true});
  try{
    const hr='cy.hr.agenda.v1:["hr",""]';
    const tab=async(width,title)=>{
      const p=await browser.newPage({viewport:{width,height:900}});
      p.setDefaultTimeout(14000);
      p.on('pageerror',e=>errors.push(e.message));
      if(title)await p.addInitScript(({title,hr})=>{
        if(sessionStorage.seeded)return;
        sessionStorage.seeded='1';
        const d=new Date();
        const date=[d.getFullYear(),d.getMonth()+1,d.getDate()].map(n=>(''+n).padStart(2,'0')).join('-');
        localStorage.setItem(hr,JSON.stringify([{id:'example',title,date,time:'17:00',m:0,note:'测试',done:false,sample:false}]));
      },{title,hr});
      await p.goto(base+'/?layout='+(width>600?'fusion':'classic')+'#calendar');
      await p.waitForSelector('.faCalendar');
      return p;
    };
    const a=await tab(1320,'原有日程'),b=await tab(390);
    const row=(p,title)=>p.locator('.faEvent').filter({hasText:title});
    await row(a,'原有日程').waitFor();await row(b,'原有日程').waitFor();
    assert.equal(await a.evaluate(k=>localStorage.getItem(k),hr),null);
    const edit=async(p,title,updated)=>{
      await row(p,title).locator('[data-fa^="edit:"]').click();
      await p.locator('.faDialog input[name=title]').fill(updated);
    };
    await edit(a,'原有日程','其他浏览器的新内容');
    await edit(b,'原有日程','冲突草稿');
    const save=p=>p.locator('.faDialog button[type=submit]').click();
    await save(a);await row(a,'其他浏览器的新内容').waitFor();
    await save(b);await b.waitForSelector('.faDialog .faProblem');
    assert.equal(await b.locator('.faDialog input[name=title]').inputValue(),'冲突草稿');
    assert.ok((await b.locator('.faDialog button[type=submit]').textContent()).includes('另存'));
    await save(b);await row(b,'冲突草稿').waitFor();
    await b.reload();await row(b,'冲突草稿').waitFor();await row(b,'其他浏览器的新内容').waitFor();
    await a.evaluate(()=>window.dispatchEvent(new Event('focus')));
    await row(a,'冲突草稿').waitFor();
    const c=await tab(820,'第二份旧日程');
    await c.click('[data-fa=merge]');
    await row(c,'第二份旧日程').waitFor();
    await row(c,'其他浏览器的新内容').waitFor();
    await c.selectOption('#viewRole','manager');
    await c.waitForFunction(()=>!switching&&roleView.role==='manager');
    await c.waitForSelector('.faAgenda');
    assert.equal(await row(c,'第二份旧日程').count(),0);
    await c.selectOption('#viewRole','hr');
    await c.waitForFunction(()=>!switching&&roleView.role==='hr');
    await row(c,'第二份旧日程').waitFor();
    await row(c,'第二份旧日程').locator('.faTick').click();
    await c.waitForSelector('.faChecked');
    await c.reload();await c.waitForSelector('.faChecked');
    assert.deepEqual(errors,[]);
    console.log('PASS planner migration and merge, desktop + mobile, ISO dates, shared SQLite, stale edits, separate roles, refresh');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

'use strict';
// The switcher requests a server-scoped view, not a production sign-in.
function monthEnd(month){
  const [y,m]=month.split('-').map(Number);
  return month+'-'+new Date(Date.UTC(y,m,0)).getUTCDate();
}
const roleView={role:'hr',subject:'',month:'2026-12'};
let keepWork=false,viewToken='',activeBatch='',detailFrom='dashboard',deskFilter='',deskOwner='',switching=false;
const roleNames={hr:'人事工作台',manager:'团队待办',boss:'人力总览',employee:'我的档案'};
const permitted=id=>id==='operations'?roleView.role==='boss':['desk','calendar'].includes(id)||id==='inbox'&&roleView.role!=='employee'||roleView.role==='hr'||(roleView.role!=='employee'&&['dashboard','reviews','employees'].includes(id));
const demoFetch=async(url,opts)=>{
  const response=await fetch(url,{...opts,headers:{...opts.headers,'X-View':viewToken,...window.sessionHeader?.()}});
  if(response.status===401&&window.hrAccount)window.endAccount();
  if(response.ok&&['/sync','/ledger-commit','/bonus-register','/roster-confirm','/period-confirm'].includes(url))signalRecordChange();
  return response;
};
const defaultPeriod=p=>p.visibleMonths&&!p.visibleMonths.includes(roleView.month)?p.visibleMonths.at(-1):
  p.joined.slice(0,7)>roleView.month?p.joined.slice(0,7):roleView.month;
function reviewAt(p,m){
  if(!visibleDuring(p,m))return null;
  if(roleView.role==='employee'){
    const item=p.results?.find(x=>x.month===m);
    return item?.published?{...item.versions.at(-1),stage:'published'}:null;
  }
  if(p.legacy&&m==='2026-11')return p.legacyReview;
  return flowState.reviews.find(x=>x.employee===p.employee&&x.month===m)||null;
}
function publishedList(versions){
  return '<details class="pubLog"><summary>发布记录 · '+versions.length+' 次</summary>'+
    [...versions].reverse().map(v=>'<div class="history">'+pair('第 '+v.version+' 版　'+esc(v.at),v.score+' 分')+
    '<small>'+esc(v.rule)+' · '+esc(v.effective)+' 起生效</small></div>').join('')+'</details>';
}
async function decide(action,p,m,r){
  if(sending)return;
  const close=$('close');
  sending=close.disabled=true;
  try{
    const updated=await flowApi({action,employee:p.employee,month:m,version:r.version,basis:r.basis,summaryKey:r.summaryKey,confirmed:true});
    if($('dialog').open)$('dialog').close();
    flowState=updated;
    listView();
    toast(action==='publish'?'已发布到本人演示视角，未外发通知':'已记录摘要确认');
  }catch(e){
    if($('decisionError'))$('decisionError').textContent=e.message;
    else toast(e.message);
  }finally{sending=close.disabled=false}
}
function confirmSummary(p,m,r){return decide('summary',p,m,r)}
function publishReview(p,m,r){
  dialog('发布给员工本人','<p>仅在本机员工视角显示本版结果。内部意见、其他人的成绩和未发布草稿不会显示。</p>'+
    kv([['员工',p.name+' · '+p.number],['月份',m],['考核人',r.owner],['结果',r.score+' 分 · 第 '+r.version+' 版']])+
    '<p class="explain">发布后更正需重新复核，已发布版本保留。不会提交 OA 或发送钉钉通知。</p>'+
    '<p id="decisionError" role="alert"></p>'+btn('releaseNow','确认发布','primary wide'));
  bind('releaseNow',()=>decide('publish',p,m,r));
}
async function activate(view,dest,key){
  if(switching||busy||sending){$('viewRole').value=roleView.role;return}
  switching=true;
  $('viewRole').disabled=true;
  const changed=view.role!==roleView.role||view.subject!==roleView.subject;
  try{
    const resp=await demoFetch('/view',{method:'POST',headers:{'Content-Type':'application/json','X-HR-Demo':'1'},body:JSON.stringify(view)});
    const info=await resp.json();
    if(!resp.ok)throw Error(info.message);
    viewToken=info.token;
    if(keepWork)rememberBatch(true);
    if(changed||roleView.month!==view.month){
      boardFilter.roster='auto';
      boardFilter.basis=boardFilter.band=deskFilter=deskOwner='';
    }
    Object.assign(roleView,view);
    await window.loadPlanner?.();
    try{sessionStorage.setItem('hr.view',JSON.stringify(view))}catch{}
    boardFilter.month=view.month;
    $('viewRole').title=roleNames[view.role]+(view.subject?' · '+view.subject:'');
    if(changed){
      deskModule='';
      boardFilter.owner=boardFilter.department='';
      chosen={};detailFrom='desk';
      $('body').replaceChildren();
      $('toast').hidden=true;
      $('file').value=$('search').value='';
      data=null;
      $('batchReview').hidden=true;
      $('batchReview').onclick=null;
      $('batchReview').textContent='批量复核';
      $('batchNotice').hidden=true;
      for(const id of ['metrics','tabs','rows','detail','foot','batch'])$(id).replaceChildren();
    }
    flowState=null;monthById={};seq++;
    for(const id of flowPages)$(id).hidden=!permitted(id);
    selectPage(permitted(dest)?dest:'desk');
    const opening=seq;
    live.innerHTML='<div class="panel empty busy">正在读取本机记录…</div>';
    if(view.role==='hr'&&!data){
      let expired=false;
      if(activeBatch){
        const saved=await demoFetch('/resume',{method:'POST',headers:{'X-HR-Demo':'1','X-Batch':activeBatch}});
        if(saved.ok){data=await saved.json();selected=0;filter='all';render()}
        else {activeBatch='';expired=true}
      }
      if(!data)await request('demo');
      if(expired){
        const warning='上一批月报已失效，当前显示虚构样例。'+(standaloneMode?'可在「存档与恢复」找回已保存的进度，或重新导入原表。':'请重新导入原表。');
        batchNotice(warning);toast(warning);
      }
    }
    // A slow worksheet must not undo a newer navigation from the header.
    if(seq===opening)await openHR(dest,key);
  }catch(e){toast(e.message||'切换失败，请重试')}
  finally{switching=false;$('viewRole').value=roleView.role;$('viewRole').disabled=false}
}
function changeMonth(month,id=viewId,key){
  if(month===roleView.month&&id===viewId&&!key)return;
  return activate({...roleView,month},id,key);
}
function startDesk(){
  const dest=location.hash.slice(1);
  const initial=flowPages.includes(dest)?dest:'desk';
  $('viewRole').onchange=ev=>{
    const role=ev.target.value;
    const person=['employees','reviews'].includes(viewId)&&$('whichMonth')?
      flowState?.people.find(p=>p.employee===chosen[viewId]):null;
    const month=person?period(person):viewId==='home'&&analyticsMonths.includes(data?.month)?data.month:roleView.month;
    const subject=role==='manager'?(person?ownerAt(person,month):'周岑'):role==='employee'?(person?.number||'0126'):'';
    activate({role,month,subject},'desk');
  };
  try{
    let saved=JSON.parse(sessionStorage.getItem('hr.view'));
    if(window.hrAccount){
      const {role,subject}=window.hrAccount;
      saved={role,subject,month:saved?.month||'2026-12'};
      Object.assign(roleView,saved);
    }
    if(saved&&Object.hasOwn(roleNames,saved.role)&&analyticsMonths.includes(saved.month)){
      if(performance.getEntriesByType('navigation')[0]?.type==='reload'){
        const work=JSON.parse(sessionStorage.getItem('hr.work')||'null');
        if(work&&[work.viewToken,work.activeBatch].every(t=>typeof t==='string'&&/^[A-Za-z0-9_-]{32}$/.test(t))){
          viewToken=work.viewToken;activeBatch=work.activeBatch;keepWork=true;
        }
      }
      return activate({role:saved.role,subject:saved.subject,month:saved.month},initial);
    }
  }catch{}
  return activate({...roleView,month:['home','dashboard','employees','reviews'].includes(initial)?'2026-11':'2026-12'},initial);
}
function deskHeader(){
  const {role,subject,month}=roleView;
  const custom=!window.hrAccount&&(role==='manager'||role==='employee');
  const label=role==='manager'?'考核人':'工号';
  const controls=(custom?'<form id="subjectForm"><label>'+label+'<input id="subject" '+(role==='manager'?'list="owners"':'')+' value="'+esc(subject)+'" maxlength="32" required></label><button>切换</button>'+(role==='manager'?'<datalist id="owners"><option>周岑</option><option>杨澄</option><option>韩一</option></datalist>':'')+'</form>':'')+
    '<label>工作月份<select id="deskMonth">'+analyticsMonths.map(m=>'<option value="'+m+'" '+(m===month?'selected':'')+'>'+m.slice(0,4)+' 年 '+Number(m.slice(5))+' 月</option>').join('')+'</select></label>'+
    (role==='hr'?btn('manageRoster','应考名单')+ (standaloneMode?btn('activityLog','操作记录'):''):role==='boss'?btn('monthlyBrief','月度简报'):'')+btn('deskReload','刷新');
  return viewId==='inbox'?fusionHeader('待办与日程',controls):fusionHero(controls);
}
function bindDesk(){
  $('deskMonth').onchange=e=>changeMonth(e.target.value);
  bind('manageRoster',()=>openRoster());
  bind('monthlyBrief',()=>showBrief());
  bind('deskReload',()=>openHR(viewId));
  bindFusion();
  if($('subjectForm'))$('subjectForm').onsubmit=e=>{
    e.preventDefault();
    const subject=$('subject').value.trim();
    if(subject)activate({...roleView,subject},'desk');
  };
  bind('timeStudy',()=>efficiencyDialog());
  bind('goBoard',()=>{
    boardFilter.basis=boardFilter.owner=boardFilter.department=boardFilter.band='';
    boardFilter.roster='auto';
    openHR('dashboard');
  });
}
function personalDesk(){
  const p=flowState.people[0],m=roleView.month;
  if(!p)return '<div class="panel empty busy">该工号没有可见档案，请核对演示工号。</div>';
  const item=p.results.find(x=>x.month===m),ver=item?.published&&item.versions.at(-1);
  const status=ver?'已发布':item?'未发布':'本月未入职';
  const metrics=ver?.rates?.length===2?['sales','pay'].map((k,i)=>'<div>'+pair(i?'回款计分进度':'销售计分进度',ver.rates[i]+'%')+
    '<progress class="track" max="100" value="'+Number(ver.rates[i])+'"></progress>'+
    '<small>实际 '+money(ver[k+'Actual'])+' / 目标 '+money(ver[k+'Target'])+' 元</small></div>').join(''):'';
  return '<div class="deskGrid selfGrid"><section class="panel deskBox">'+staff({name:p.name,emp:p.number,key:0})+
    pair('入职日期',p.joined)+
    '<h3>我的培训</h3>'+(p.training.map(t=>pair(esc(t.course),t.day)).join('')||'<p class="dim">暂无记录</p>')+growthPanel(p,m)+'</section>'+
    '<section class="panel deskBox"><div class="row"><h3>'+esc(m)+' 月考</h3>'+(ver?tag('published'):tag(status))+'</div>'+
    (ver?'<div class="score big"><strong>'+esc(ver.score)+'</strong><small> / 100 分</small></div>'+metrics+'<p>'+esc(ver.rule)+'</p>':
    '<p class="explain">'+(item?'本月暂无新发布结果。发布后可在这里查看。':'入职后的考评才会显示在这里。')+'</p>')+
    (ver?window.receiptPanel?.(p,ver)||'':'')+(item?.versions.length?publishedList(item.versions):'')+'</section></div>';
}
const deskStages=[
  ['new','待定目标'],['planned','待录实绩'],['draft','原有草稿'],
  ['scored','待复核'],['reviewed','已复核'],['published','已发布']
];
// A confirmed roster defines who to look for. A missing file or mismatched month is not a missing employee.
function rosterDifferences(rows){
  const mapped=new Map();
  for(const r of data.rows){
    if(!r.emp)continue;
    if(!mapped.has(r.emp))mapped.set(r.emp,[]);
    mapped.get(r.emp).push(r);
  }
  const issues=[];
  for(const {p,owner} of rows){
    const matches=mapped.get(p.number)||[];
    const r=matches[0];
    let desc;
    if(!r)desc='人员映射未找到工号';
    else if(matches.length>1)desc='人员映射中工号重复';
    else{
      const fields=[];
      if(r.name!==p.name)fields.push('姓名');
      if(r.code!==p.code)fields.push('业务员编号');
      if(r.owner!==owner)fields.push('考核人');
      if(!fields.length)continue;
      desc=fields.join('、')+'与当月档案不符';
    }
    issues.push({name:p.name,number:p.number,owner,desc,
      dest:r?'home':'employees',key:r?r.key:p.employee,check:true});
  }
  return {id:'crosscheck',title:'应考人员与月报不符',items:issues};
}
function deskCases(){
  const {role,month}=roleView;
  const rows=boardRows(month,'auto');
  const records=rows.map(({p,owner,stage})=>{
    const r=reviewAt(p,month);
    const next={new:usesOriginalForm(p,month)?'待登记岗位考评':'核定目标',planned:'等待 HR 补录实绩',draft:r?.source?'核实表格来源':'待 HR 同步源表',scored:'核对指标并复核',reviewed:'复核完成，待 HR 发布',published:'本人已可见'};
    return {stage,name:p.name,number:p.number,owner,desc:next[stage]||'核实原始依据',dest:'reviews',key:p.employee};
  });
  const steps=records.some(x=>x.stage==='missing')?[...deskStages,['missing','待核实']]:deskStages;
  const categories=steps.map(([id,title])=>({id,title,items:records.filter(x=>x.stage===id)}));
  if(role==='hr'){
    const open=flowState.candidates.filter(c=>!c.requestClosed&&!['hired','rejected'].includes(c.stage));
    for(const [id,title,stages] of [['screen','初筛与面试',['applied','screened']],['hire','录用与入职',['interviewed','offered']]]){
      categories.push({id,title,items:open.filter(x=>stages.includes(x.stage)).map(c=>({
        name:c.name,number:c.requestRef||c.source,desc:phases[c.stage],owner:'招聘经办',dest:'hiring',key:c.id
      }))});
    }
    if(hasRoster(month)&&data?.month===month)categories.push(rosterDifferences(rows));
    categories.push({id:'issues',title:'月报待核查',items:(data?.rows||[]).filter(r=>r.issues.length).map(r=>({
      name:r.name||r.code,number:r.emp||'未匹配',owner:r.owner||'HR 核查',desc:r.issues.join('、'),dest:'home',key:r.key
    }))});
  }
  return {rows,records,categories,steps};
}
function paintDesk(){
  if(roleView.role==='employee'){live.innerHTML=deskHeader()+'<div class="selfContent">'+personalDesk()+(window.fusionAgenda?.()||'')+'</div>';bindDesk();window.bindReceipt?.();return}
  const {rows,records,categories,steps}=deskCases();
  const hub=hubOverview(rows);

  const hr=roleView.role==='hr',manager=roleView.role==='manager';
  const states=categories.slice(0,steps.length);
  const people=rows.length;
  const owners=[...new Set(rows.map(x=>x.owner))];
  const loaded=hasRoster(roleView.month);
  const all={id:'all',title:loaded?'应考名单':manager?'我负责的员工':'在职样本',items:records};
  const pending={id:'priority',title:'待办清单',items:[
    ...categories.slice(steps.length).flatMap(c=>c.items.map(item=>({...item,group:c.title}))),
    ...records.filter(x=>['planned','scored','reviewed','missing'].includes(x.stage)||loaded&&['new','draft'].includes(x.stage)).map(item=>({...item,group:phases[item.stage]}))
  ]};
  if(!deskFilter)deskFilter=hr||viewId==='inbox'?'priority':'all';
  if(!owners.includes(deskOwner))deskOwner='';
  const current=[all,pending,...categories].find(x=>x.id===deskFilter)||all;
  const isPeople=current===all||states.includes(current);
  const entries=current.items.filter(x=>!isPeople||!deskOwner||x.owner===deskOwner);
  const segment=c=>c.items.length?'<button data-desk="'+c.id+'" aria-label="'+c.title+' '+c.items.length+' 人" title="'+c.title+' '+c.items.length+' 人">'+
    '<svg width="100%" height="14" aria-hidden="true"><rect width="100%" height="14" fill="var(--phase)"/></svg></button>':'';
  const chart='<section class="panel deskBox progressBox"><div class="row"><h3>月考进度</h3>'+btn('goBoard','查看绩效看板 ›','link')+'</div>'+
    '<button class="sampleTotal" data-desk="all" aria-pressed="'+(deskFilter==='all')+'"><b>'+people+'</b> 人<span>'+all.title+' ›</span></button>'+
    '<div class="stageStrip">'+states.map(segment).join('')+'</div><div class="stageChoices">'+
    states.map(c=>'<button data-desk="'+c.id+'" aria-pressed="'+(deskFilter===c.id)+'"><i></i>'+c.title+'<b>'+c.items.length+'</b></button>').join('')+
    '</div><small>'+(loaded?(hr&&data?.month!==roleView.month?'按已确认名单统计。当前月报月份不同，暂不核对人员。':'按已确认名单统计。可在绩效看板切换至全部在职或名单外。'):'仅统计当月在职样本，待补项不代表漏考。')+'</small></section>';
  const secondary=hr?'<section class="panel deskBox"><div class="row"><h3>人事待办</h3>'+btn('timeStudy','对比处理用时','link')+'</div><div class="deskQuick">'+
    categories.slice(steps.length).map(c=>'<button data-desk="'+c.id+'" aria-pressed="'+(deskFilter===c.id)+'"><span>'+c.title+'<small>'+(['issues','crosscheck'].includes(c.id)?esc(data?.month||'未载入')+' · '+esc(data?.origin||'工作簿'):'全部在办申请')+'</small></span><b>'+c.items.length+'</b>'+svg('next',16)+'</button>').join('')+
    '</div></section>':'<section class="panel deskBox"><div class="row"><h3>'+(manager?'办理顺序':'按考核人查看')+'</h3>'+btn('timeStudy','对比处理用时','link')+'</div>'+
    (manager?'<p class="explain">先为当期负责的员工核定目标。待 HR 补齐实绩后，核对来源，填写复核意见。调整实绩后需要重新复核。</p>':
    '<div class="deskQuick">'+owners.map((owner,i)=>'<button data-owner-filter="'+i+'"><span>'+esc(owner)+'</span><b>'+records.filter(x=>x.owner===owner).length+'</b>'+svg('next',16)+'</button>').join('')+'</div>')+'</section>';
  const ownerControl=isPeople&&!manager?'<select id="deskOwner" aria-label="筛选考核人"><option value="">全部考核人</option>'+owners.map(o=>'<option '+(o===deskOwner?'selected':'')+'>'+esc(o)+'</option>').join('')+'</select>':'';
  const reset=(hr||viewId==='inbox')&&current!==pending?btn('allTasks','全部待办','link'):'';
  const queue='<section class="panel taskQueue"><div class="row"><h3 id="queueTitle" tabindex="-1">'+current.title+'<span> '+entries.length+' '+(isPeople?'人':'条')+'</span></h3>'+ownerControl+reset+'</div>'+
    '<div class="taskRows">'+(entries.map((x,i)=>'<button data-task="'+i+'">'+staff({key:i,name:x.name,emp:x.number})+'<span>'+esc(x.owner)+'</span><strong class="'+(x.dest==='home'?'taskFlag':x.dest==='hiring'?'taskHire':'taskReview')+'">'+esc(x.desc)+(current===pending?'<small>'+esc(x.dest==='home'?data.month+' · 月报':x.group)+'</small>':'')+'</strong>'+svg('next',16)+'</button>').join('')||
    '<p class="empty">'+(manager&&!people?(loaded?'本月应考名单中没有你负责的员工，可在看板查看全部在职。':'该考核人本月没有可见的在职员工。请核对姓名或切换月份。'):'当前条件下暂无记录，可切换分类或月份。')+'</p>')+'</div></section>';
  const detailGrid='<div class="deskGrid"><div class="deskStack">'+chart+secondary+'</div>'+queue+'</div>';
  const inReview=hasModules()&&deskModule==='performance';
  const detail=hasModules()&&deskModule?drawModuleDetail()+(inReview?detailGrid:''):'';
  const business=detail?(classicLayout?detail:mountBusiness(detail)):'';
  const showGrid=!inReview&&!(classicLayout&&deskModule);
  const more=classicLayout&&viewId==='desk'&&!deskModule&&hasModules()?fusionHighlights():'';
  const inbox=viewId==='inbox'&&!deskModule;
  live.innerHTML=deskHeader()+(inbox?'<div class="inboxFirst">'+detailGrid+'</div>'+(window.fusionAgenda?.()||''):hub+(showGrid?detailGrid:''))+business+more;
  live.querySelectorAll('.stageStrip button').forEach(b=>b.style.flex=String(states.find(x=>x.id===b.dataset.desk).items.length));
  function select(id,owner=''){
    deskFilter=id;deskOwner=owner;paintDesk();
    $('queueTitle').focus({preventScroll:true});
    if(innerWidth<=810||deskModule==='performance')$('queueTitle').scrollIntoView({block:'start'});
  }
  for(const b of live.querySelectorAll('[data-desk]'))b.onclick=()=>select(b.dataset.desk);
  for(const b of live.querySelectorAll('[data-owner-filter]'))b.onclick=()=>select('all',owners[Number(b.dataset.ownerFilter)]);
  bind('allTasks',()=>select('priority'));
  if($('deskOwner'))$('deskOwner').onchange=e=>select(current.id,e.target.value);
  for(const b of live.querySelectorAll('[data-task]'))b.onclick=async()=>{
    const x=entries[Number(b.dataset.task)];
    if(x.dest==='home'){
      selectPage('home');filter='all';selected=x.key;$('search').value='';render();
      if(x.check){
        const message=document.createElement('p');
        message.className='alert';
        message.textContent=x.desc+'。当月档案为 '+x.name+' · '+x.number+' · '+x.owner+'，请核对月报源行。';
        $('detail').prepend(message);
      }
      $('detail').scrollIntoView({block:'nearest'});return;
    }
    if(x.dest==='reviews'||x.dest==='employees')monthById[x.key]=roleView.month;
    await openHR(x.dest,x.key,true);
    if(x.check)toast('请核对本月人员映射，尚未找到工号 '+x.number);
    if(innerWidth<=910)$('archive')?.scrollIntoView({block:'start'});
  };
  bindDesk();bindHub();bindBusiness();
}

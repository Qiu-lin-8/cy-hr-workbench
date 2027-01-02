'use strict';
// Business totals always use the same scoped response as the records below them.
let deskModule='';
const moduleNames={staffing:'人力资源规划',hiring:'招聘与配置',training:'培训与开发',performance:'绩效管理',incentives:'薪酬福利',relations:'员工关系'};
const moduleIcons=[
'M9 3h6v5H9z M3 16h6v5H3z M15 16h6v5h-6z M12 8v4 M6 16v-4h12v4',
'M14 20v-2a5 5 0 0 0-5-5H7a5 5 0 0 0-5 5v2 M12 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M19 7v8m-4-4h8',
'M2 8l10-5 10 5-10 5z M6 11v6q6 5 12 0v-6 M22 8v7',
'M3 3v18h18 M7 16l5-6 4 3 5-8m-5 0h5v5',
'M3 6l14-3v4 M19 7H3v13h17v-5 M21 10h-5a3 3 0 1 0 0 6h5z',
'M12 20l-8-8a5.4 5.4 0 0 1 8-7 5.4 5.4 0 0 1 8 7z'];
function hasModules(){
  return ['hr','boss'].includes(roleView.role)&&flowState?.staffing&&flowState.development&&flowState.incentives;
}
async function saveModule(payload,successText){
  if(sending||switching)throw Error('正在保存其他记录，请稍后重试');
  const close=$('close');
  try{
    sending=close.disabled=true;
    const next=await flowApi(payload);
    flowState=next;
    if($('dialog').open)$('dialog').close();
    paintDesk();toast(successText||'已保存，本月工作台已更新');
    return next;
  }finally{sending=close.disabled=false}
}
async function startRecruitment(requestRef){
  const plan=(flowState.staffing.requests||flowState.staffing.plans).find(t=>t.requestRef===requestRef);
  if(!plan||roleView.role!=='hr')return;
  await openHR('hiring',null,true);
  edit('apply',{requestRef,role:plan.role,department:plan.department,planId:plan.id});
}
function drawModuleDetail(){
  if(!deskModule||!hasModules())return '';
  const m=deskModule;
  const body=m==='staffing'?staffingPanel():m==='incentives'?(window.auditPanel?.()||'')+incentivePanel():
    m==='hiring'?recruitSummary():m==='performance'?'':developmentPanel(m);
  return '<section id="moduleDetail" tabindex="-1"><div class="modHeading"><h2 id="moduleTitle">'+moduleNames[m]+'</h2>'+
    '<div>'+(m==='incentives'&&roleView.role==='hr'&&window.bonusImportButton?bonusImportButton():'')+(m==='performance'?btn('seeBoard','绩效看板')+(roleView.role==='hr'?btn('manageRules','岗位方案')+btn('ledgerImport','销售实绩联动'):''):'')+(window.scheduleModule?btn('addModuleEvent','＋ 添加日程','link'):'')+btn('toOverview','返回总览　×','link')+'</div>'+'</div>'+(m==='relations'?window.movePanel?.()||'':m==='performance'?window.questionsPanel?.()||'':'')+body+'</section>';
}
function recruitSummary(){
  const h=flowState.recruitment;
  const hr=roleView.role==='hr';
  const byId=new Map(flowState.candidates.map(c=>[c.id,c]));
  const rows=(flowState.recruitmentCases||[]).map(({id,stage})=>{
    const c=byId.get(id);
    if(!c)return '';
    const next=c.stage!==stage?'当前'+phases[c.stage]:({applied:'初筛简历',screened:'面试与评分',interviewed:'确认录用',offered:'办理入职'})[stage];
    return '<button data-hire-case="'+esc(id)+'" data-snapshot="'+stage+'"><span><b>'+esc(c.name)+'</b><small>'+esc(c.requestRef||c.source)+'</small></span><span>'+esc(c.role)+'<small>'+esc(c.department||'部门待核实')+'</small></span>'+tag(stage)+'<strong>'+esc(next)+svg('next',15)+'</strong></button>';
  }).join('');
  const details=hr?'<section class="panel hireCases"><div class="row"><h3 id="hireListTitle">在办名单</h3><small>'+esc(roleView.month)+' 月末状态 · 点开查看最新进度</small></div>'+
    (rows||'<p class="dim">该月没有在办候选人。</p>')+'</section>':recruitPlans();
  const stages=Object.entries(h).map(([k,n])=>{
    const label='<span>'+esc(phases[k])+'</span><b>'+n+' 人</b>';
    return hr&&n&&rows?'<button data-hire-phase="'+k+'" aria-pressed="false">'+label+'</button>':'<div>'+label+'</div>';
  }).join('');
  return '<article class="panel hubRecruit"><div class="row"><h3>月末在办候选人 · 全部申请</h3>'+
    (roleView.role==='hr'?'<div class="hireOptions">'+btn('fromHiring','批量导入简历')+btn('seeApplicants','筛选与面试')+btn('hubHiring','办理招聘入职','primary')+'</div>':btn('hubPlans','查看补员进度','link'))+
    '</div><div class="hubStages">'+stages+
    '</div><small>同一申请可有多名候选人，实际入职后才计入在岗。'+(hr?'早期未标月份的记录沿用可确认的阶段。':'候选人资料仅供 HR 查阅。')+'</small></article>'+details;
}
function recruitPlans(){
  const plans=(flowState.staffing.requests||flowState.staffing.plans).filter(p=>p.requestRef);
  return '<section class="panel hireCases"><div class="row"><h3>补员申请进度</h3><small>按申请单统计</small></div>'+
    (plans.map(p=>'<div class="recruitPlan"><span><b>'+esc(p.role)+'</b><small>'+esc(p.department)+' · '+esc(p.requestRef)+'</small></span><span>计划 '+p.requested+' 人</span><span>待到岗 '+p.waiting+' 人</span><strong>已到岗 '+p.arrived+' 人</strong></div>').join('')||'<p class="dim">本月暂无补员申请。</p>')+'</section>';
}
function hubOverview(rows){
  if(!hasModules())return viewId==='desk'?fusionHighlights():'';
  const {staffing:s,development:d,incentives:i,recruitment:h}=flowState;
  const hr=roleView.role==='hr';
  const done=rows.filter(x=>['reviewed','published'].includes(x.stage)).length;
  const recruitment=Object.values(h).reduce((a,b)=>a+b,0);
  const stats=[
    [s.gap==null?'未录编制':s.gap?'缺 '+s.gap+' 人':'已配齐',s.plans.length?'已登记 '+s.plans.length+' 个岗位':'登记岗位与需求'],
    [recruitment+' 人在办',h.offered+' 人待到岗 · 月末全部申请'],
    [d.trainingPending+' 人待办',d.unplanned+' 人待安排带教'],
    [done+' / '+rows.length+' 人',hasRoster(roleView.month)?'应考已复核（含发布）':'在职样本已复核（含发布）'],
    [i.pending+(flowState.pay?.pending||0)+' 笔待核',flowState.audit?.pending?flowState.audit.pending+' 行营销原表待查':i.confirmed+' 笔激励已核对 · '+(flowState.pay?.openCases||0)+' 件在办'],
    [(d.relationPending??d.visitPending)+(flowState.moves?.pending||0)+' 项待办',[d.visitPending&&'回访 '+d.visitPending,d.followPending&&'复查 '+d.followPending,d.contractPending&&'合同 '+d.contractPending,flowState.moves?.pending&&'交接 '+flowState.moves.pending].filter(Boolean).join(' · ')||'暂无已登记的待办']
  ];
  const rail='<div class="hubRail" role="group" aria-label="六大人力模块">'+Object.entries(moduleNames).map(([key,name],j)=>
    '<button class="hubTile" data-module="'+key+'" aria-pressed="'+(key===deskModule)+'"><span><svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" stroke="currentColor" fill="none" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="'+moduleIcons[j]+'"/></svg>'+name+'</span><strong>'+stats[j][0]+'</strong><small>'+stats[j][1]+'</small></button>').join('')+'</div>';

  const list=boardRows(roleView.month,'all');
  const newCount=list.filter(x=>x.p.joined.slice(0,7)===roleView.month).length;
  const known=list.filter(x=>x.department).length;
  const follow=[];
  function add(module,label,n,tail){if(n)follow.push('<button data-follow="'+module+'"><span>'+label+'</span><small>'+tail+'</small><b>'+n+'</b>'+svg('next',16)+'</button>')}
  const handoff=flowState.handoff;
  if(handoff?.stage==='pending'&&hr)follow.push('<button data-ledger-source="'+roleView.month+'"><span>管理层已交销售表，待核对</span><small>原表行数</small><b>'+handoff.count+'</b>'+svg('next',16)+'</button>');
  if(handoff?.stage==='returned'&&!hr)follow.push('<button data-sales-returned><span>销售表已退回，查看原因</span><small>经营概览</small><b>1</b>'+svg('next',16)+'</button>');
  add('staffing',hr?'待接收的补员交办':'已交办，尚未到齐',hr?s.accepting:s.tracking,'申请');
  add('performance','考评疑问待答复',flowState.work?.options.find(t=>t.topic==='feedback')?.count||flowState.work?.items.find(t=>t.topic==='feedback')?.count,'HR');
  add('relations','异动待交接',flowState.moves?.pending,'HR');
  add('relations','回访后待跟进',d.followPending,'HR');
  add('relations','合同到期或在办',d.contractPending,'HR');
  add('incentives','营销原表有待核实的行',flowState.audit?.pending,'薪酬经办');
  add('incentives','工资台账待核对',flowState.pay?.pending,'薪酬经办');
  add('incentives','福利、社保与调薪原单在办',flowState.pay?.openCases,'HR');
  add('incentives','激励依据变化或待核实',i.stale,'薪酬经办');
  add('incentives','激励分项与合计不符',i.unexplained,'薪酬经办');
  add('relations','带教反馈已录，待回访',d.visitPending,'HR');
  add('staffing','已登记岗位仍有空缺',s.gap,'名额');
  add('hiring','已录用，待实际到岗',h.offered,'人选');
  add('training','新人尚未安排带教',d.unplanned,'HR');
  add('training','已安排，待完成或反馈',d.coachPending??(d.trainingPending-d.unplanned),'带教人');
  add('training','课程与复训待办',d.coursePending,'课程');
  add('performance','成绩待复核',rows.filter(x=>x.stage==='scored').length,'主管');
  add('incentives','激励对平，待确认',i.awaiting,'薪酬经办');
  const parts=[['people',s.actual,'当月在岗'],['joined',newCount,'本月入职'],['unknown',list.length-known,'部门待核实']];
  const head='<section class="panel hubCount"><div class="row"><h3>人员配置</h3><small>'+esc(roleView.month)+' · 本机档案</small></div>'+
    '<div class="hubNumbers">'+parts.map(([id,n,t])=>'<button data-hub-list="'+id+'"><b>'+n+'</b><span>'+t+' ›</span></button>').join('')+'</div>'+
    '<button class="hubCapacity" data-follow="staffing">'+(s.gap==null?'尚无核定编制，暂不推算缺口':'所登记岗位缺 '+s.gap+' 人 · '+(s.tracking?s.tracking+' 单交办跟进中':'查看补员进展'))+svg('next',16)+'</button></section>';
  const right='<section class="panel hubFollow"><div class="row"><h3>'+(hr?'优先跟进':'需要关注')+'</h3><small>按事项分类 · 不合并计人</small></div>'+
    (follow.slice(0,3).join('')||'<p class="dim">当前范围内没有待跟进事项。</p>')+
    (follow.length>3?'<details><summary>另有 '+(follow.length-3)+' 类待跟进</summary>'+follow.slice(3).join('')+'</details>':'')+'</section>';
  const overview='<div class="hubOverview">'+head+right+'</div>';
  if(viewId==='inbox')return overview+(window.workPanel?.()||'');
  const extra=(window.workPanel?.()||'')+(hr?'':departmentPanel(list)+trendPanel(rows));
  if(classicLayout)return deskModule?rail:overview+rail+extra;
  return rail+fusionHighlights()+overview+extra;
}

function compareScores(rows){
  const earlier=analyticsMonths[analyticsMonths.indexOf(roleView.month)-1];
  const bands={up:[],flat:[],down:[],excluded:[]};
  for(const row of rows){
    const now=reviewAt(row.p,row.month),old=earlier&&reviewAt(row.p,earlier);
    const reason=comparisonLimit(old,now),valid=!reason;
    const diff=valid?Math.round((Number(now.score)-Number(old.score))*100):null;
    const bucket=!valid?'excluded':diff===0?'flat':diff>0?'up':'down';
    const line=valid?old.score+' → '+now.score+' 分':reason;
    bands[bucket].push({...row,line});
  }
  return bands;
}
function trendPanel(rows){
  const bands=compareScores(rows),valid=rows.length-bands.excluded.length;
  return '<section class="panel hubTrend"><div><h3>本月考评变化</h3><small>同方案且两月已复核 '+valid+' 人 · '+(hasRoster(roleView.month)?'本月应考':'在职样本')+'</small></div>'+
    [['up','上升'],['flat','持平'],['down','下降'],['excluded','未对比']].map(([id,t])=>'<button data-hub-list="'+id+'" '+(bands[id].length?'':'disabled')+'>'+t+'<b>'+bands[id].length+'</b></button>').join('')+'</section>';
}
function showHubList(id){
  const labels={up:'上升',flat:'持平',down:'下降',excluded:'未对比',people:'当月在岗',joined:'本月入职',unknown:'部门待核实'};
  const rows=compareScores(boardRows(roleView.month,'auto'))[id]||boardRows(roleView.month,'all').filter(r=>
    id==='people'||(id==='joined'?r.p.joined.startsWith(roleView.month):!r.department));
  if(id==='unknown'&&roleView.role==='hr'&&rows.length&&window.fillDepartment){
    openPeopleList(labels[id],rows,btn('fillDepartment','按已核实名单补部门','primary'));
    bind('fillDepartment',()=>fillDepartment(rows));
  }else openPeopleList(labels[id],rows);
}
function openPeopleList(title,rows,intro=''){
  dialog(title+' · '+rows.length+' 人',intro+'<div class="hubList">'+(rows.map(({p,line,department},j)=>
    '<button data-hub-emp="'+j+'"><strong>'+esc(p.name)+' · '+esc(p.number)+'</strong><span>'+esc(line||department||'部门待核实')+'</span>'+svg('next',16)+'</button>').join('')||'<p>当前条件下无人。</p>')+'</div>');
  $('body').querySelectorAll('[data-hub-emp]').forEach(b=>b.onclick=()=>{
    const {p}=rows[Number(b.dataset.hubEmp)];$('dialog').close();monthById[p.employee]=roleView.month;openHR('employees',p.employee,true);
  });
}
function changeModule(key){
  if(key==='performance'){deskFilter='all';deskOwner=''}
  deskModule=key;paintDesk();
  if(key){
    $('moduleDetail').focus({preventScroll:true});
    if(classicLayout)$('moduleDetail').scrollIntoView({block:'start'});
    else $('businessCard').scrollTop=0;
  }
}
function bindHub(){
  if(!hasModules())return;
  for(const b of live.querySelectorAll('[data-module],[data-follow]'))b.onclick=()=>changeModule(b.dataset.module||b.dataset.follow);
  for(const b of live.querySelectorAll('[data-sales-returned]'))b.onclick=()=>window.openSalesView();
  for(const b of live.querySelectorAll('[data-hub-list]'))b.onclick=()=>showHubList(b.dataset.hubList);
  for(const b of live.querySelectorAll('.unitCard'))b.onclick=()=>showUnit(b.dataset.department);
  window.bindOperations?.();
  bind('toOverview',()=>changeModule(''));
  bind('hubHiring',()=>openHR('hiring'));
  bind('hubPlans',()=>changeModule('staffing'));
  if(deskModule==='staffing')bindStaffing();
  if(deskModule==='incentives'){bindIncentives();if(roleView.role==='hr')window.bindBonusImport?.()}
  if(['training','relations'].includes(deskModule))bindDevelopment(deskModule);
}

function usesOriginalForm(p,month){
  const r=reviewAt(p,month);
  const role=positionRecordAt(p,month)?.transferred?positionAt(p,month):p.role;
  return r?r.kind==='external':!!role&&role!=='销售代表（演示）';
}
function personActions(p,m,emp){
  if(!hasModules()||roleView.role!=='hr')return '';
  const phase=flowState.development.items.find(x=>x.employee===p.employee)?.stage;
  const showVisit=phase==='feedback'||phase==='visited';
  const stage=reviewAt(p,m)?.stage;
  const canReconcile=['reviewed','published'].includes(stage);
  const link=emp&&p.joined.slice(0,7)>=analyticsMonths[0]?btn('visitModule',showVisit?'查看试用回访':'跟进岗位带教'):'';
  return '<div id="hubShortcuts">'+link+(canReconcile?btn('toIncentive','核对本月激励'):'')+'</div>'+
    (emp&&roleView.month===m?(window.profileActions?.(p)||'')+developmentHistory(p):'');
}
function bindPersonModules(p,m){
  async function show(part){
    deskModule=part;
    if(roleView.month!==m)await changeMonth(m,'desk');
    else await openHR('desk',null,true);
    return viewId==='desk'&&flowState&&roleView.month===m;
  }
  bind('showPay',async()=>{if(await show('incentives'))openPay(p.employee)});
  bind('newMovement',()=>openMove(p));
  bind('toIncentive',async()=>{if(await show('incentives'))openIncentive(p.employee)});
  bind('visitModule',async()=>{
    const stage=flowState.development.items.find(x=>x.employee===p.employee)?.stage;
    if(!await show(stage==='feedback'||stage==='visited'?'relations':'training'))return;
    const item=[...live.querySelectorAll('[data-dev-number]')].find(n=>n.dataset.devNumber===p.number);
    (item||$('moduleDetail'))?.scrollIntoView({block:'center'});
    if(item&&!matchMedia('(prefers-reduced-motion: reduce)').matches)
      item.animate([{boxShadow:'0 0 0 3px var(--brand)'},{boxShadow:'none'}],{duration:1400});
  });
}

function departmentPanel(list){
  const {staffing,development}=flowState;
  const names=[...new Set([...staffing.plans.map(x=>x.department),...list.map(x=>x.department)].filter(Boolean))];
  if(!names.length)return '';
  const cards=names.map((name,i)=>{
    const target=staffing.plans.filter(x=>x.department===name);
    const members=list.filter(x=>x.department===name);
    const capacity=target.reduce((a,b)=>a+b.capacity,0);
    const covered=target.reduce((a,b)=>a+b.actual,0);
    const gap=target.reduce((a,b)=>a+b.gap,0);
    const offers=target.reduce((a,b)=>a+b.waiting,0);
    const visits=members.filter(x=>development.items.some(t=>t.employee===x.p.employee&&t.stage==='feedback')).length;
    const text=gap?'缺 '+gap+' 人'+(offers?' · 待到岗 '+offers+' 人':''):target.length?'核编岗无缺口':'尚未核编';
    const reviewed=members.filter(x=>['reviewed','published'].includes(x.stage)&&!reviewAt(x.p,x.month)?.disputed).length;
    return '<button class="unitCard" data-department="'+esc(name)+'"><span class="row"><b>'+esc(name)+'</b>'+svg('next',16)+'</span>'+
      '<span class="unitFact">在岗 '+members.length+' 人'+(visits?'　待回访 '+visits+' 人':'')+'</span>'+
      (capacity?'<progress aria-label="已核编岗位在岗占比" value="'+Math.min(covered,capacity)+'" max="'+capacity+'"></progress>':'')+
      '<small>'+(capacity?'核编岗 '+covered+' / '+capacity+'　':'')+text+'</small><small>在岗员工考评已核实 '+reviewed+' / '+members.length+'</small></button>';
  }).join('');
  return '<section class="panel deptPanel"><div class="row"><h3>部门用人情况</h3><small>仅列已核实部门 · 按在岗月份</small></div><div class="unitGrid">'+cards+'</div></section>';
}
function showUnit(name){
  const staff=boardRows(roleView.month,'all').filter(x=>x.department===name);
  const plans=flowState.staffing.plans.filter(x=>x.department===name);
  const summary=plans.map(t=>{
    const receipts=(t.requests||[t]).filter(x=>x.requestRef).map(x=>{
      const status=x.complete?'已到齐':x.settled?'已关闭':x.acceptedAt?'HR 已接收':x.trackedAt?'待 HR 接收':x.waiting?'等待到岗':'核对补员进展';
      return '<br>'+esc(x.requestRef)+' · '+status;
    }).join('');
    return '<p class="unitLine">'+esc(t.role)+'　'+t.actual+' / '+t.capacity+' 人'+receipts+'</p>';
  }).join('');
  const items=staff.map(x=>{
    const dev=flowState.development.items.find(t=>t.employee===x.p.employee);
    const training=({planned:'待培训',finished:'待反馈',feedback:'待回访',visited:'已回访'})[dev?.stage]||'';
    return {...x,line:[training,stageName(x.stage)].filter(Boolean).join(' · ')};
  });
  openPeopleList(name+' · 在岗',items,summary+btn('unitPlan','查看编制与交办记录 ›','link'));
  bind('unitPlan',()=>{$('dialog').close();changeModule('staffing')});
}

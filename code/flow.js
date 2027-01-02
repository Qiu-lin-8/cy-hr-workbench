'use strict';
// Each transition is committed by Frappe before replacing the in-memory view.
const live=$('live'), flowPages=['desk','calendar','inbox','operations','dashboard','hiring','employees','reviews','home'];
const phases={published:'已发布',applied:'待初筛',screened:'待面试',interviewed:'待录用确认',offered:'待入职',hired:'已入职',rejected:'已终止',new:'待定目标',planned:'待录实绩',scored:'待复核',reviewed:'已复核',draft:'考评草稿'};
const actions={position_result:'登记岗位月考',questions:'面试清单',apply:'登记候选人',screen:'初筛通过',interview:'完成面试',offer:'确认录用',onboard:'办理入职',reject:'终止招聘',plan:'设置月度目标',score:'录入实绩',review:'复核考评'};
let flowState, chosen=history.state?.chosen||{}, monthById=history.state?.monthById||{}, viewId='hiring', seq=0, sending=false, query='',tab='all';
const tag=(s)=>'<span class="badge '+(['hired','reviewed','published'].includes(s)?'done':['rejected','draft'].includes(s)?'neutral':['offered','scored'].includes(s)?'flag':'todo')+'">'+esc(phases[s]||s)+'</span>';
const btn=(id,t,cls='')=>'<button type="button" class="'+cls+'" id="'+id+'">'+t+'</button>';
const bind=(id,fn)=>{if($(id))$(id).onclick=fn};
const newStaff=()=>flowState.people.filter(p=>!p.legacy);
const period=p=>p.exitMonth&&(monthById[p.employee]||roleView.month)>=p.exitMonth?analyticsMonths.filter(m=>m<p.exitMonth).at(-1):monthById[p.employee]||defaultPeriod(p);
const currentReview=p=>reviewAt(p,period(p));
const originalPeriod=p=>p.legacy&&period(p)==='2026-11';
const ownerAt=(p,m)=>p.assignments?.reduce((last,x)=>x.month<=m&&(!last||x.month>last.month)?x:last,null)?.owner||p.owner;
const archiveStage=p=>currentReview(p)?.stage||'new';
function scoreOf(p){return currentReview(p)?.score??null}
const getId=x=>x.id||x.employee;
const personRow=(x,i)=>staff({key:i,name:x.name,emp:x.number||x.source});
function kv(rows){return '<dl class="kv">'+rows.map(([label,value])=>'<div><dt>'+esc(label)+'</dt><dd>'+esc(value||'—')+'</dd></div>').join('')+'</dl>'}
function textBox(title,content){return content?'<div class="evidence quote"><h3>'+esc(title)+'</h3><p>'+esc(content)+'</p></div>':''}
async function flowApi(payload){
  const r=await demoFetch('/flow',{method:'POST',headers:{'Content-Type':'application/json','X-HR-Demo':'1'},body:JSON.stringify(payload)});
  const result=await r.json();
  if(!r.ok)throw Error(result.message||'本机服务暂时不可用');
  if(!['read','detail'].includes(payload.action))signalRecordChange();
  return result;
}
function selectPage(id){
  const previous=viewId;
  if(id==='inbox'&&previous!==id){deskFilter='priority';deskOwner=''}
  if(id==='desk'&&previous==='inbox'){deskFilter='';deskOwner=''}
  if(['desk','inbox'].includes(previous)&&previous!==id)deskModule='';
  viewId=id; tab='all';query='';seq++;
  for(const n of flowPages)$(n).classList.toggle('current',id===n);
  const target=$(id),nav=target.parentElement;
  if(nav.scrollWidth>nav.clientWidth)nav.scrollLeft=target.offsetLeft-nav.offsetLeft-(nav.clientWidth-target.offsetWidth)/2;
  $('monthly').inert=$('monthly').hidden=id!=='home';live.hidden=id==='home';
  const different=location.hash&&location.hash!=='#'+id;
  if(different&&!switching)history.pushState({chosen,monthById},'','#'+id);
  else history.replaceState({chosen,monthById},'','#'+id);
  if(previous!==id)window.scrollTo(0,0);
  if(id==='home')live.replaceChildren();
}
async function openHR(id,key,local=false){
  if(sending)return;
  if(!permitted(id)){id='desk';key=null}
  if((viewId==='desk'||viewId==='dashboard')&&key)detailFrom=viewId;
  if(!key && !['dashboard','desk'].includes(id))detailFrom='dashboard';
  selectPage(id);if(id==='home')return;
  const index=seq;
  if(!local||!flowState){
    live.innerHTML='<div class="panel empty busy">正在读取本机人事记录…</div>';
    try{
      const next=await flowApi({action:'read'});
      if(index!==seq)return;
      flowState=next;
      if(id==='desk'||id==='inbox')pendingRefresh=false;
    }catch(e){
      if(index===seq){
        flowState=null;
        live.innerHTML='<div class="panel empty busy"><h2>人事后台暂时无法连接</h2><p class="explain">请检查本机后端，恢复后重新连接。HR 的表格复核仍可独立使用。</p>'+btn('retry','重新连接')+'</div>';
        bind('retry',()=>openHR(id,key));
      }return;
    }
  }
  if(key){
    const byNumber=flowState.people.find(p=>p.number===key);
    if(byNumber?.legacy)monthById[byNumber.employee]=data?.month||'2026-11';
    if(viewId==='employees'&&detailFrom==='dashboard'&&flowState.people.some(p=>p.employee===key&&visibleDuring(p,boardFilter.month)))monthById[key]=boardFilter.month;
    chosen[id]=byNumber?.employee||key;
  }
  if(id==='desk'||id==='inbox')paintDesk();
  else if(id==='calendar')paintFusionCalendar();
  else if(id==='operations')paintFusionOperations();
  else if(id==='dashboard')paintBoard();else paint();
  if(key&&innerWidth<=910)$('archive')?.scrollIntoView({block:'start'});
}
function paint(){
  const hire=viewId==='hiring',emp=viewId==='employees';
  const top=hire?'招聘入职':emp?'员工档案':'绩效考核';
  const description=roleView.role==='manager'?esc(roleView.subject)+' · '+roleView.month+' 分管范围':hire?'按原申请、岗位和面试进度跟踪':emp?'河南省代理 · 虚构员工':'按岗位匹配考评方式 · 本机演示';
  const refreshing=btn('reload','刷新','refresh');
  const op=roleView.role!=='hr'?'':hire?btn('batchCandidates','批量导入简历')+btn('addCandidate','＋ 登记候选人','primary'):emp?btn('hireLink','办理入职','primary'):btn('ledgerImport','销售实绩联动','primary')+btn('sheetLink','表格复核');
  live.innerHTML='<div class="page-head"><div><div class="eyebrow">'+description+'</div><h1>'+top+'</h1></div><div class="actions">'+refreshing+op+'</div></div>'+
    '<div id="liveFilters" class="flowFilters"></div><div class="flowGrid '+(hire?'recruitGrid':'')+'"><section class="panel roster"><div class="toolbar"><h3>'+(hire?'候选人':emp?'员工名册':'考评名单')+'</h3><label class="search">'+svg('glass',16)+'<input id="flowSearch" maxlength="80" placeholder="'+(hire?'姓名、邮箱或申请号':'姓名或编号')+'" aria-label="查找人员" value="'+esc(query)+'"></label></div><div id="peopleList"></div></section><section id="archive" class="panel"></section></div>'+
    '<footer><span>河南省代理 · 本机演示数据</span><span>演示视角 · 本机记录，不会发送通知</span></footer>';
  bind('reload',()=>openHR(viewId));bind('addCandidate',()=>edit('apply'));
  bind('batchCandidates',()=>resumeBatch.open());
  bind('hireLink',()=>{chosen.hiring=flowState.candidates.find(c=>c.stage==='offered')?.id;openHR('hiring',chosen.hiring,true)});
  bind('sheetLink',()=>openHR('home'));
  $('flowSearch').oninput=e=>{query=e.target.value;listView()};
  listView();
}
function listView(){
  const hire=viewId==='hiring',emp=viewId==='employees';
  const rows=hire?flowState.candidates:[...newStaff(),...flowState.people.filter(p=>p.legacy)].filter(p=>emp||!p.exitMonth||p.exitMonth>roleView.month);
  const mode=x=>hire?x.stage:archiveStage(x);
  const tabs=hire?[['all','全部'],['active','筛选与面试'],['offered','待入职'],['hired','已入职'],['rejected','已终止']]:
    emp?[['all','全部员工'],['join','新入职'],['legacy','原有员工']]:[['all','全部'],['new','待定目标'],['planned','待录实绩'],['scored','待复核'],['reviewed','已复核'],['draft','原有草稿'],['published','已发布']];
  const matches=(x,k)=>k==='all'||(k==='active'&&!x.requestClosed&&['applied','screened','interviewed'].includes(mode(x)))||(k==='join'&&!x.legacy)||(k==='legacy'&&x.legacy)||k===mode(x);
  $('liveFilters').innerHTML=tabs.map(([k,t])=>'<button class="'+(k===tab?'on':'')+'" data-stage="'+k+'">'+t+'<b>'+rows.filter(x=>matches(x,k)).length+'</b></button>').join('');
  $('liveFilters').querySelectorAll('button').forEach(el=>el.onclick=()=>{tab=el.dataset.stage;listView()});
  const term=query.trim().toLowerCase();
  const exactRef=hire&&term&&rows.some(x=>x.requestRef===query.trim());
  const visible=rows.filter(x=>matches(x,tab)&&(exactRef?x.requestRef===query.trim():
    [x.name,x.email,x.number,x.code,x.requestRef,x.role,x.department,hire?'':ownerAt(x,period(x))].some(t=>t?.toLowerCase().includes(term))));
  let current=visible.find(x=>getId(x)===chosen[viewId])||visible[0];
  const area=$('peopleList');
  area.innerHTML=visible.map(x=>{
    const i=rows.indexOf(x);
    const extra=hire?'':emp?'<span class="extra">'+esc(x.code)+'</span>':'<span class="extra">'+period(x)+'</span>';
    const state=emp?'<span class="badge '+(x.legacy?'neutral':'done')+'">'+(x.exitMonth&&x.exitMonth<=roleView.month?'已离岗':x.legacy?'在职':'新入职')+'</span>':tag(mode(x));
    return '<button type="button" class="personLine '+(x===current?'selected':'')+'" data-person="'+i+'">'+personRow(x,i)+extra+(hire?'':'<strong>'+esc(scoreOf(x)??'—')+'</strong>')+state+svg('next',15)+'</button>';
  }).join('')||'<p class="empty">没有符合条件的记录</p>';
  area.querySelectorAll('button').forEach(el=>el.onclick=()=>{
    chosen[viewId]=getId(rows[Number(el.dataset.person)]);listView();
    if(innerWidth<=910)$('archive').scrollIntoView({block:'start'});
  });
  if(!current){$('archive').innerHTML='<p class="empty">选择其他筛选条件查看人员</p>';return}
  chosen[viewId]=getId(current);
  history.replaceState({chosen,monthById},'');
  if(hire)candidate(current);else profile(current,emp);
}
function candidate(c){
  const next=!c.requestClosed&&{applied:'screen',screened:'interview',interviewed:'offer',offered:'onboard',hired:'employee'}[c.stage];
  const idx=['applied','screened','interviewed','offered','hired'].indexOf(c.stage);
  const bar=['简历登记','初筛','面试','录用','建档'].map((name,i)=>{
    const done=i<=idx,now=i===idx+1;
    return '<div class="milestone '+(done?'past':now?'now':'')+'"><div>'+(done?svg('tick',15):String(i+1))+'</div><span>'+name+'</span></div>';
  }).join('');
  const dismiss=['applied','screened','interviewed'].includes(c.stage)?btn('reject','终止招聘','plain'):'';
  $('archive').innerHTML='<div class="candidate"><div class="row">'+staff({name:c.name,emp:c.role,key:flowState.candidates.indexOf(c)})+tag(c.stage)+'</div>'+
     resumeBatch.card(c)+
     (idx<0?textBox('终止原因',c.reason):'<div class="milestones">'+bar+'</div>')+
     (c.requestClosed?'<div class="stepAction">原单已关闭或到齐，保留原阶段。'+dismiss+'</div>':'')+
     (next?'<div class="stepAction">'+dismiss+btn('advance',next==='employee'?'查看员工档案':({screen:'填写初筛意见',interview:'记录面试',offer:'确认录用',onboard:'办理入职'})[next],'primary')+'</div>':'')+
     kv([['应聘来源',c.source],['联系邮箱',c.email],['应聘岗位',[c.department,c.role].filter(Boolean).join(' · ')],['招聘单号',c.opening],['录用单',c.offer],...(c.number?[['员工工号',c.number],['入职日期',c.joined]]:[])])+
     textBox('原招聘申请编号',c.requestRef)+(c.requestRef?'<div class="requestActions">'+
       btn('sameRequest','查看同一申请 · '+flowState.candidates.filter(x=>x.requestRef===c.requestRef).length+' 人','link')+
       (c.requestClosed?'':btn('reuseRequest','沿用申请号登记下一人','link'))+'</div>':'')+candidateAssist(c)+
     textBox('初筛引用的简历原文',c.evidence)+textBox('初筛意见',c.screen)+textBox('面试记录 · '+c.interviewer,c.interview)+
     (c.stage==='offered'?'<p class="explain">已接受录用。入职时将带入姓名、邮箱、岗位及录用记录。</p>':'')+
     (c.events.length?'<details><summary>办理记录 · '+c.events.length+' 步</summary>'+c.events.map(ev=>pair(actions[ev.action],ev.at)).join('')+'</details>':'')+'</div>';
  bind('advance',()=>next==='employee'?openHR('employees',c.employee,true):edit(next,c));
  bind('reject',()=>edit('reject',c));
  bind('seeResume',()=>resumeBatch.detail(c));
  bind('sameRequest',()=>{
    query=c.requestRef;tab='all';$('flowSearch').value=query;listView();
    $('flowSearch').focus();
  });
  bind('reuseRequest',()=>edit('apply',{requestRef:c.requestRef,role:c.role,department:c.department}));
}
function profile(p,emp){
  const m=period(p),r=currentReview(p),s=archiveStage(p),res=scoreOf(p);
  const external=usesOriginalForm(p,m);
  const hr=roleView.role==='hr', reviewer=hr||roleView.role==='manager', old=originalPeriod(p);
  const months=[...analyticsMonths].reverse().filter(t=>visibleDuring(p,t));
  const select='<select aria-label="考核月" id="whichMonth">'+months.map(t=>'<option '+(t===m?'selected':'')+'>'+t+'</option>').join('')+'</select>';
  const back=detailFrom==='desk'?'工作台':'绩效看板';
  const header=btn('backBoard','‹ 返回'+back,'link')+'<div class="row">'+staff({name:p.name,emp:p.number+' · '+positionAt(p,m),key:flowState.people.indexOf(p)})+tag(s)+'</div>';
  const source=flowState.candidates.find(c=>c.id===p.candidate);
  const profileInfo=kv([['工号',p.number],['入职日期',p.joined],['业务员编号',p.code],['指定考核人',ownerAt(p,m)],['部门',departmentAt(p,m)||'待核实'],['档案编号',p.employee],...(hr?[['资料来源',source?source.source:'原有花名册']]:[])]);
  let card='<div class="row"><h3>月度绩效</h3>'+select+'</div>';
  if(typeof p.eligibleMonths?.[m]==='boolean'){
    card+='<p class="explain">'+(p.eligibleMonths[m]?'已列入当月应考名单。':'本月名单外，已有记录保留，不计入应考进度。')+'</p>';
  }
  if(hr&&!external&&r?.source?.startsWith('销售实绩单 '))card+='<button class="link" data-ledger-source="'+esc(m)+'">查看本月销售来源与版本 ›</button>';
    if(res!=null)card+='<div class="score big"><strong>'+esc(res)+'</strong><small> / 100 分</small></div>';
  if(!r)card+=external?'<p class="explain">等待 HR 登记岗位原表的百分制总分和凭据。</p>':'<p class="explain">待确认当月目标。缺少实绩时不计分。</p>';
  if(!emp){
    let ops='';
    if(external&&hr)ops+=btn('recordResult',r?'更正岗位结果':'登记岗位月考','primary')+btn('criteriaForm',r?.criteria?.length?'更正分项':'按指标试算');
    if(external&&hr&&!old)ops+=window.roleRuleButtons?.(p,m,r)||'';
    if(!external&&!old&&reviewer&&!r)ops+=btn('doScore','设置月度目标','primary');
    if(!old&&hr&&s==='planned')ops+=btn('doScore','录入实绩','primary');
    if(!external&&!old&&hr&&res!=null)ops+=btn('correct','更正实绩');
    if(reviewer&&(s==='scored'||s==='draft'&&r?.source))ops+=btn('doScore','复核考评','primary');
    if(hr&&s==='reviewed')ops+=btn('publishReview','发布给本人','primary');
    card+='<div class="formActions">'+btn('toProfile','返回档案')+ops+'</div>';
  }else card+=btn('openReview',s==='new'&&reviewer&&!external?'进入绩效考核，设置目标':'查看本月考核','wide primary push');
  if(old){
    if(!r?.source)card+='<p class="explain">仅有原生进度，请 HR 核对并同步源表后再复核。</p>';
    if(hr)card+=btn('goReview','回到这位员工的表格复核','wide push');
  }
  if(r?.criteria?.length)card+=reviewBreakdown(r);
  if(r?.disputed)card+='<p class="opsCaution">员工已提出核实申请，激励暂缓核对。请 HR 处理反馈。</p>';
  if(p.exitMonth)card+='<p class="opsCaution">'+esc(p.exitMonth)+' 起离岗 · 当前显示历史月份</p>';
  if(r?.note)card+=textBox('复核意见 · '+(r.reviewer||'本机人事账号'),r.note);
  if(r?.source)card+=pair('依据',r.source);
  card+=personInsights(p,m)+(external?'<p class="explain">按岗位原表登记。独立总分不拆为销售和回款指标。</p>':summaryPanel(p,m));
  card+=personActions(p,m,emp);
  if(r)card+=kv([['考评单号',r.appraisal||(external?'岗位原表':'待算分')],['处理版本',r.version?'第 '+r.version+' 版':'原有草稿'],['适用方案',r.rule],['计划编号',r.batch||r.cycle]]);
  if(r?.history?.length)card+='<details><summary>历史版本 · '+r.history.length+' 条</summary>'+[...r.history].reverse().map(v=>'<div class="history">'+pair('第 '+v.version+' 版 · '+phases[v.stage],v.score==null?'待录入':v.score+' 分')+'<small>'+esc(v.updated)+(v.salesActual?'　销售 '+money(v.salesActual)+' 元 · 回款 '+money(v.payActual)+' 元':'')+'</small><small>'+esc(v.note||v.source||'设定目标')+'</small></div>').join('')+'</details>';
  if(r?.releases?.length)card+=publishedList(r.releases);
  $('archive').innerHTML=header+(emp?profileInfo+(source?btn('origin','查看招聘与面试记录 ›','link'):'')+growthPanel(p,m):'<div class="hr"></div>'+pair('考核人',ownerAt(p,m))+pair('业务员编号',p.code))+'<div class="hr"></div>'+card+archivePanels(p,emp);
  bind('importPeriod',()=>periodImport(p));
  bind('addTraining',()=>trainingForm(p));
  bind('assignOwner',()=>trainingForm(p,true));
  bind('backBoard',async()=>{await openHR(detailFrom);window.scrollTo(0,0)});
  bind('origin',()=>openHR('hiring',p.candidate,true));
  bind('openReview',()=>openHR('reviews',p.employee,true));
  bind('toProfile',()=>openHR('employees',p.employee,true));
  const item={...p,role:external?positionAt(p,m):p.role,owner:ownerAt(p,m)};
  bindPersonModules(p,m);
  bind('recordResult',()=>edit('position_result',item,r));
  bind('criteriaForm',()=>openCriteria(item,m,r));
  bind('doScore',()=>edit(!r?'plan':s==='planned'?'score':'review',item,r));
  bind('correct',()=>edit('score',item,r));
  bind('publishReview',()=>publishReview(p,m,r));
  bind('goReview',()=>{if(data?.month!==m){toast('当前工作簿与考核月不符，请导入 '+m+' 的月报');selectPage('home');loadDialog();return}selectPage('home');$('search').value=p.number;filter='all';selected=-1;render()});
  $('whichMonth').onchange=e=>changeMonth(e.target.value,viewId,p.employee);
}
async function openFromSheet(row){
  const batch=data.batch, index=seq;
  try{
    const next=await flowApi({action:'read'});
    if(index!==seq||data.batch!==batch||row.key!==selected)return;
    const person=next.people.find(p=>p.number===row.emp);
    if(!person||person.name!==row.name||person.code!==row.code||ownerAt(person,data.month)!==row.owner){
      return toast('未匹配到员工，请核对工号、姓名、业务员编号和考核人');
    }
    if(person.exitMonth&&person.exitMonth<=data.month)return toast('该员工本月已离岗');
    if(person.joined.slice(0,7)>data.month)return toast('该员工本月尚未入职');
    flowState=next;monthById[person.employee]=data.month;
    await changeMonth(data.month,'reviews',person.employee);
    if(innerWidth<=910)$('archive').scrollIntoView({block:'start'});
    toast(originalPeriod(person)?'原有员工 11 月考评请在表格页同步草稿。':'已定位 '+person.name+' 的月考。打开目标或实绩表单可核对并带入月报。');
  }catch(e){toast(e.message)}
}
function monthlyRow(person,record){
  if(!data||data.month!==period(person)||data.weight!==70)return {};
  const row=data.rows.find(x=>x.emp===person.number);
  if(!row)return {reason:'本批月报没有这个工号。'};
  if(row.issues.length||row.salesRows.length!==1||!row.reviewed)return {reason:'请先在表格复核中处理异常并复核对应行。'};
  if(row.name!==person.name||row.code!==person.code||row.owner!==person.owner)return {reason:'月报中的姓名、业务员编号或考核人和档案不符，无法带入。'};
  const [salesTarget,salesActual,payTarget,payActual]=row.values;
  if(record&&(Number(salesTarget)!==Number(record.salesTarget)||Number(payTarget)!==Number(record.payTarget))){
    return {reason:'月报目标与本月已定目标不同，无法带入。'};
  }
  const source=data.month+' 月度经营第 '+row.salesRows[0]+' 行 · 人员映射第 '+row.peopleRow+' 行 · '+person.code;
  return {values:record?{salesActual,payActual,source}:{salesTarget,payTarget}};
}
function edit(action,item={},record){
  const perf=['plan','score','review','position_result'].includes(action), correcting=action==='score'&&record?.stage!=='planned';
  const name=esc(item.name), subject=perf?name+' · '+period(item)+' · 考核人 '+esc(item.owner):name+' · '+esc(item.role||'销售代表');
  const general=!!item.role&&item.role!=='销售代表（演示）';
  const field=(label,key,limit,type='text',wide=false)=>{
    const tag='name="'+key+'" required maxlength="'+limit+'"';
    let input=type==='memo'?'<textarea rows="3" '+tag+'></textarea>':'<input '+tag+' type="'+type+'">';
    if(type==='money')input='<input '+tag+' type="text" inputmode="decimal" placeholder="金额（元）">';
    if(key==='joined'){
      const m=item.planMonth;
      const min=m?m+'-01':'2026-11-01';
      const max=monthEnd(analyticsMonths.at(-1));
      input='<input '+tag+' type="date" min="'+min+'" max="'+max+'" value="'+(m>roleView.month?m:roleView.month)+'-01'+'">';
    }
    return '<label class="'+(wide||type==='memo'?'span':'')+'">'+label+input+'</label>';
  };
  const amountField=(label,key)=>field(label,key,14,'money');
  let fields='',intro=subject,sample={},title=actions[action],submit='保存';
  switch(action){
    case 'apply':
      intro=(item.requestRef?esc([item.department,item.role].filter(Boolean).join(' · ')||'按申请关联岗位'):'关联已登记的招聘申请可沿用岗位，其他申请使用销售代表演示岗')+'。只填虚构资料，邮箱限 @example.org 或 @example.com。';
      fields=field('候选人姓名','name',30)+field('应聘来源','source',35)+field('演示邮箱','email',95,'email',true)+field('简历摘要','resume',1500,'memo')+
        '<label class="span">原招聘申请编号（选填）<input name="requestRef" maxlength="60"></label>'+
        '<label class="span">已有 AI 分析摘要（选填，粘贴虚构内容）<textarea name="aiNote" maxlength="600" rows="2"></textarea></label>';
      sample={name:'林冉',email:'sales.'+Date.now()+'@example.org',source:'内部推荐',resume:'有两年渠道销售经验，负责经销商开发和应收账款跟进。'};
      if(general)sample.resume='有两年相关工作经验，曾独立处理日常业务与异常登记。';
      submit='登记并进入初筛';break;
    case 'questions':submit='保存问题清单';break;
    case 'screen':
      intro+='<br>'+esc(item.resume);
      fields=field('初筛意见','note',600,'memo');sample={note:general?'经历与岗位要求基本相符，请面试时核实实际职责。':'有渠道销售经验，面试时请核实其本人负责的回款工作。'};
      if(item.aiNote){
        intro+='<br><br>原工具分析 · '+esc(item.aiNote)+'<br>请对照简历核实，存疑处写入初筛意见。';
        fields=field('引用已核对的简历原文','evidence',300,'text',true)+fields;
      }
      submit='初筛通过';break;
    case 'interview':
      intro+='<br>初筛意见 · '+esc(item.screen);
      fields=field('面试人','interviewer',40,'text',true)+field('面试意见','note',800,'memo');
      sample={interviewer:'周岑',note:general?'已核实业务办理经验，建议录用。':'能独立跟进经销商对账和逾期回款，建议录用。'};submit='保存面试记录';break;
    case 'offer':
      intro+='<br>'+esc(item.interviewer)+' · '+esc(item.interview)+'<br><br>请确认候选人已接受录用。提交后将生成本机录用单，进入待入职名单，不会发送邮件。';
      submit='确认已接受录用';break;
    case 'reject':
      intro+='<br>终止后将保留记录，无法继续办理入职。';
      fields=field('终止原因','note',600,'memo');sample={note:'候选人主动撤回申请。'};submit='确认终止';break;
    case 'onboard':{
      intro+='<br>'+esc(item.email)+' · '+esc(item.offer)+'<br>姓名、邮箱和岗位将直接带入档案。';
      fields=field('工号','number',15)+ (general?'':field('业务员编号','code',24))+field('考核人','owner',32)+field('入职日期','joined',10,'date')+
        field('出生日期','birthday',10,'date')+'<label>性别<select name="gender" required><option value="Prefer not to say">不透露</option><option value="Female">女</option><option value="Male">男</option><option value="Other">其他</option></select></label>';
      let n=107;
      while(flowState.people.some(p=>p.number===String(n).padStart(4,'0')||p.code==='S-'+(300+n)))n++;
      sample={number:String(n).padStart(4,'0'),code:'S-'+(300+n),owner:'周岑',joined:roleView.month+'-01',birthday:'1998-05-08',gender:'Female'};
      if(general)delete sample.code;
      if(item.planMonth)sample.joined=(item.planMonth>roleView.month?item.planMonth:roleView.month)+'-01';
      submit='确认入职并建档';break;
    }
    case 'position_result':
      intro+='<br>只登记岗位原表已评定的百分制总分。更正后需重审，关联激励同时失效。';
      fields=field('岗位方案和版本','rule',80,'text',true)+field('月度总分（0 至 100）','score',12)+field('考评表及凭据编号','source',120,'text',true);
      sample={rule:item.role+' · 岗位考核 v1',score:'87.25',source:'DEMO-'+period(item)+'-'+item.number};
      submit='保存并交复核';break;
    case 'plan':
      intro+='<br>请核对后保存。本月目标仅可设置一次。';
      fields=amountField('销售目标（元）','salesTarget')+amountField('回款目标（元）','payTarget');
      sample={salesTarget:'100000',payTarget:'80000'};submit='保存月度目标';break;
    case 'score':
      intro+='<br>销售目标 '+money(record.salesTarget)+' 元 · 回款目标 '+money(record.payTarget)+' 元';
      if(correcting){title='更正实绩';intro+='<br>更正后会保留旧版并重新进入待复核。'}
      fields=amountField('销售实绩（元）','salesActual')+amountField('回款实绩（元）','payActual')+field('数据来源或凭据','source',160,'text',true);
      sample={salesActual:'93000',payActual:'72000',source:period(item)+' 销售与回款月报（虚构）'};submit='保存并试算';break;
    case 'review':
      intro+='<br>试算 '+esc(record.score)+' 分 · '+esc(record.source)+'<br>复核结果保存在工作台，考评单仍为草稿。';
      fields=field('复核意见','note',500,'memo');sample={note:general?'已核实岗位、原表凭证及总分。':'已核对业务员编号、销售与回款明细，同意本次试算结果。'};submit='确认复核';break;
  }
  const assist=assistForm(action,item);
  const sheet=['plan','score'].includes(action)?monthlyRow(item,record):{};
  if(sheet.values)intro+='<br>'+btn('fromSheet','带入已复核月报','link');
  if(sheet.reason)intro+='<br>'+esc(sheet.reason);
  dialog(title,'<form id="flowForm"><div class="formIntro">'+intro+'</div><div class="formFields">'+fields+assist+'</div>'+
    '<p id="formError" role="alert" hidden></p><div class="formActions">'+(fields?btn('fillDemo','填入示例','link'):'')+
    btn('cancelEdit','取消')+'<button class="primary" type="submit">'+submit+'</button></div></form>');
  const form=$('flowForm'),modal=$('dialog');
  const fill=values=>{for(const [key,value] of Object.entries(values))form.elements.namedItem(key).value=value};
  if(action==='apply'&&item.requestRef)fill({requestRef:item.requestRef});
  if(action==='apply'&&item.planId)form.elements.requestRef.readOnly=true;
  if(action==='position_result'&&record)fill({rule:record.rule,score:record.score,source:record.source});
  if(correcting)fill({salesActual:record.salesActual,payActual:record.payActual,source:record.source});
  bind('fromSheet',()=>{
    fill(sheet.values);
    $('fromSheet').textContent='已带入，请核对后保存';
    $('formError').hidden=true;
  });
  form.oninput=e=>{
    if(sheet.values)$('fromSheet').textContent='带入已复核月报';
    if(action!=='score'||e.target.name==='source')return;
    const source=form.elements.namedItem('source');
    if(source.value===sheet.values?.source||source.value===record.source)source.value='';
  };
  bind('fillDemo',()=>{
    fill(sample);
    if(sheet.values)$('fromSheet').textContent='带入已复核月报';
  });
  bind('cancelEdit',()=>modal.close());
  modal.oncancel=e=>{if(sending)e.preventDefault()};
  form.onsubmit=async e=>{
    e.preventDefault();
    if(sending)return;
    const payload={action,...Object.fromEntries(new FormData(form))};
    if(perf)Object.assign(payload,{employee:item.employee,month:period(item),owner:item.owner,version:record?.version});
    else if(item.id)payload.id=item.id;
    const save=form.querySelector('[type=submit]'),error=$('formError');
    function pending(flag){
      sending=flag;save.textContent=flag?'保存中…':submit;
      $('close').disabled=flag;for(const el of form.elements)el.disabled=flag;
    }
    if(action==='apply'&&item.planId)payload.planId=item.planId;
    if(action==='position_result'&&!record)payload.version=0;
    if(action==='review')payload.basis=record.basis;
    error.hidden=true;pending(true);
    try{
      assistPayload(action,item,form,payload);
      const updated=await flowApi(payload);
      pending(false);modal.close();flowState=updated;
      const next=action==='onboard'?'employees':perf?'reviews':'hiring';
      if(action==='onboard')monthById[updated.result.employee]=updated.result.joined.slice(0,7);
      await openHR(next,next==='hiring'?updated.result.id:updated.result.employee,true);
      if(innerWidth<=910)$('archive').scrollIntoView({block:'start'});
      toast(title+'已保存');
    }catch(err){
      pending(false);error.textContent=err.message==='Failed to fetch'?'连接中断。请刷新检查是否已保存。':err.message;error.hidden=false;
    }
  };
}

bind('dashboard',()=>openHR('dashboard'));
bind('inbox',()=>{deskFilter='priority';deskOwner='';openHR('inbox')});
bind('calendar',()=>openHR('calendar'));
bind('operations',()=>openHR('operations'));
bind('reviews',()=>openHR('reviews'));
function returnToDesk(){
  if(sending)return;
  deskModule='';
  openHR('desk');
  window.scrollTo(0,0);
}
bind('desk',returnToDesk);
bind('brandHome',e=>{
  if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
  e.preventDefault();
  returnToDesk();
});
window.addEventListener('hashchange',()=>{
  const dest=location.hash.slice(1);
  if(!sending&&!$('dialog').open&&flowPages.includes(dest)&&dest!==viewId)openHR(dest);
});
if(document.documentElement.dataset.accounts)startAccount();else startDesk();

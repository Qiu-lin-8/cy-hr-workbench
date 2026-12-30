'use strict';
// Each transition is committed by Frappe before replacing the in-memory view.
const live=$('live'), flowPages=['dashboard','hiring','employees','reviews','home'];
const phases={applied:'待初筛',screened:'待面试',interviewed:'待录用确认',offered:'待入职',hired:'已入职',rejected:'已终止',new:'待定目标',planned:'待录实绩',scored:'待复核',reviewed:'已复核',draft:'考评草稿'};
const actions={apply:'登记候选人',screen:'初筛通过',interview:'完成面试',offer:'确认录用',onboard:'办理入职',reject:'终止招聘',plan:'设置月度目标',score:'录入实绩',review:'复核考评'};
let flowState, chosen=history.state?.chosen||{}, monthById=history.state?.monthById||{}, viewId='hiring', seq=0, sending=false, query='',tab='all';
const tag=(s)=>'<span class="badge '+(['hired','reviewed'].includes(s)?'done':['rejected','draft'].includes(s)?'neutral':['offered','scored'].includes(s)?'flag':'todo')+'">'+esc(phases[s]||s)+'</span>';
const btn=(id,t,cls='')=>'<button type="button" class="'+cls+'" id="'+id+'">'+t+'</button>';
const bind=(id,fn)=>{if($(id))$(id).onclick=fn};
const newStaff=()=>flowState.people.filter(p=>!p.legacy);
const currentReview=p=>flowState.reviews.find(r=>r.employee===p.employee&&r.month===period(p));
const period=p=>monthById[p.employee]||(p.legacy?'2026-11':'2026-12');
const originalPeriod=p=>p.legacy&&period(p)==='2026-11';
const ownerAt=(p,m)=>p.assignments?.find(a=>a.month===m)?.owner||p.owner;
const archiveStage=p=>originalPeriod(p)?'draft':currentReview(p)?.stage||'new';
function scoreOf(p){return originalPeriod(p)?(p.legacyScores.length?Number(p.legacyScores[0].final_score).toFixed(2):null):currentReview(p)?.score}
const getId=x=>x.id||x.employee;
const personRow=(x,i)=>staff({key:i,name:x.name,emp:x.number||x.source});
function kv(rows){return '<dl class="kv">'+rows.map(([label,value])=>'<div><dt>'+esc(label)+'</dt><dd>'+esc(value||'—')+'</dd></div>').join('')+'</dl>'}
function textBox(title,content){return content?'<div class="evidence quote"><h3>'+esc(title)+'</h3><p>'+esc(content)+'</p></div>':''}
async function flowApi(payload){
  const r=await fetch('/flow',{method:'POST',headers:{'Content-Type':'application/json','X-HR-Demo':'1'},body:JSON.stringify(payload)});
  const result=await r.json();
  if(!r.ok)throw Error(result.message||'本机服务暂时不可用');
  return result;
}
function selectPage(id){
  viewId=id; tab='all';query='';seq++;
  for(const n of flowPages)$(n).classList.toggle('current',id===n);
  $('monthly').hidden=id!=='home';live.hidden=id==='home';
  history.replaceState({chosen,monthById},'','#'+id);
}
async function openHR(id,key,local=false){
  if(sending)return;
  selectPage(id);if(id==='home')return;
  const index=seq;
  if(!local||!flowState){
    live.innerHTML='<div class="panel empty busy">正在读取本机人事记录…</div>';
    try{
      const next=await flowApi({action:'read'});
      if(index!==seq)return;
      flowState=next;
    }catch(e){
      if(index===seq){
        live.innerHTML='<div class="panel empty busy"><h2>人事后台暂时无法连接</h2><p class="explain">请使用「启动词元人力工作台」打开完整服务。表格复核仍可独立使用。</p>'+btn('retry','重新连接')+'</div>';
        bind('retry',()=>openHR(id,key));
      }return;
    }
  }
  if(key){
    const byNumber=flowState.people.find(p=>p.number===key);
    if(byNumber?.legacy)monthById[byNumber.employee]='2026-11';
    chosen[id]=byNumber?.employee||key;
  }
  if(id==='dashboard')paintBoard();else paint();
}
function paint(){
  const hire=viewId==='hiring',emp=viewId==='employees';
  const top=hire?'招聘入职':emp?'员工档案':'绩效考核';
  const description=hire?'销售代表 · 1 个在招岗位':emp?'中原演示商贸 · 在职员工':'销售代表 · 月度考评';
  const refreshing=btn('reload','刷新','refresh');
  const op=hire?btn('addCandidate','＋ 登记候选人','primary'):emp?btn('hireLink','办理入职','primary'):btn('sheetLink','表格复核');
  live.innerHTML='<div class="page-head"><div><div class="eyebrow">'+description+'</div><h1>'+top+'</h1></div><div class="actions">'+refreshing+op+'</div></div>'+
    '<div id="liveFilters" class="flowFilters"></div><div class="flowGrid '+(hire?'recruitGrid':'')+'"><section class="panel roster"><div class="toolbar"><h3>'+(hire?'候选人':emp?'员工名册':'考评名单')+'</h3><label class="search">'+svg('glass',16)+'<input id="flowSearch" maxlength="80" placeholder="'+(hire?'姓名或邮箱':'姓名或编号')+'" aria-label="查找人员" value="'+esc(query)+'"></label></div><div id="peopleList"></div></section><section id="archive" class="panel"></section></div>'+
    '<footer><span>本机演示数据 · 中原演示商贸</span><span>人事测试账号 · 已保存至本机，不会发送通知</span></footer>';
  bind('reload',()=>openHR(viewId));bind('addCandidate',()=>edit('apply'));
  bind('hireLink',()=>{chosen.hiring=flowState.candidates.find(c=>c.stage==='offered')?.id;openHR('hiring',chosen.hiring,true)});
  bind('sheetLink',()=>openHR('home'));
  $('flowSearch').oninput=e=>{query=e.target.value;listView()};
  listView();
}
function listView(){
  const hire=viewId==='hiring',emp=viewId==='employees';
  const rows=hire?flowState.candidates:[...newStaff(),...flowState.people.filter(p=>p.legacy)];
  const mode=x=>hire?x.stage:archiveStage(x);
  const tabs=hire?[['all','全部'],['active','筛选与面试'],['offered','待入职'],['hired','已入职'],['rejected','已终止']]:
    emp?[['all','全部员工'],['join','新入职'],['legacy','原有员工']]:[['all','全部'],['new','待定目标'],['planned','待录实绩'],['scored','待复核'],['reviewed','已复核'],['draft','原有草稿']];
  const matches=(x,k)=>k==='all'||(k==='active'&&['applied','screened','interviewed'].includes(mode(x)))||(k==='join'&&!x.legacy)||(k==='legacy'&&x.legacy)||k===mode(x);
  $('liveFilters').innerHTML=tabs.map(([k,t])=>'<button class="'+(k===tab?'on':'')+'" data-stage="'+k+'">'+t+'<b>'+rows.filter(x=>matches(x,k)).length+'</b></button>').join('');
  $('liveFilters').querySelectorAll('button').forEach(el=>el.onclick=()=>{tab=el.dataset.stage;listView()});
  const visible=rows.filter(x=>matches(x,tab)&&[x.name,x.email,x.number,x.code,hire?'':ownerAt(x,period(x))].some(t=>t?.toLowerCase().includes(query.trim().toLowerCase())));
  let current=visible.find(x=>getId(x)===chosen[viewId])||visible[0];
  const area=$('peopleList');
  area.innerHTML=visible.map(x=>{
    const i=rows.indexOf(x);
    const extra=hire?'':emp?'<span class="extra">'+esc(x.code)+'</span>':'<span class="extra">'+period(x)+'</span>';
    const state=emp?'<span class="badge '+(x.legacy?'neutral':'done')+'">'+(x.legacy?'在职':'新入职')+'</span>':tag(mode(x));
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
  const next={applied:'screen',screened:'interview',interviewed:'offer',offered:'onboard',hired:'employee'}[c.stage];
  const idx=['applied','screened','interviewed','offered','hired'].indexOf(c.stage);
  const bar=['简历登记','初筛','面试','录用','建档'].map((name,i)=>{
    const done=i<=idx,now=i===idx+1;
    return '<div class="milestone '+(done?'past':now?'now':'')+'"><div>'+(done?svg('tick',15):String(i+1))+'</div><span>'+name+'</span></div>';
  }).join('');
  const dismiss=['applied','screened','interviewed'].includes(c.stage)?btn('reject','终止招聘','plain'):'';
  $('archive').innerHTML='<div class="candidate"><div class="row">'+staff({name:c.name,emp:c.role,key:flowState.candidates.indexOf(c)})+tag(c.stage)+'</div>'+
     (idx<0?textBox('终止原因',c.reason):'<div class="milestones">'+bar+'</div>')+
     (next?'<div class="stepAction">'+dismiss+btn('advance',next==='employee'?'查看员工档案':({screen:'填写初筛意见',interview:'记录面试',offer:'确认录用',onboard:'办理入职'})[next],'primary')+'</div>':'')+
     kv([['应聘来源',c.source],['联系邮箱',c.email],['招聘岗位',c.opening],['录用单',c.offer],...(c.number?[['员工工号',c.number],['入职日期',c.joined]]:[])])+
     textBox('原招聘申请编号',c.requestRef)+textBox('简历摘要',c.resume)+textBox('原工具分析 · 人工录入',c.aiNote)+
     textBox('初筛引用的简历原文',c.evidence)+textBox('初筛意见',c.screen)+textBox('面试记录 · '+c.interviewer,c.interview)+
     (c.stage==='offered'?'<p class="explain">已接受录用。入职时将带入姓名、邮箱、岗位及录用记录。</p>':'')+
     (c.events.length?'<details><summary>办理记录 · '+c.events.length+' 步</summary>'+c.events.map(ev=>pair(actions[ev.action],ev.at)).join('')+'</details>':'')+'</div>';
  bind('advance',()=>next==='employee'?openHR('employees',c.employee,true):edit(next,c));
  bind('reject',()=>edit('reject',c));
}
function profile(p,emp){
  const m=period(p),r=currentReview(p),a=m==='2026-11'?p.legacyScores[0]:null,s=archiveStage(p),res=scoreOf(p);
  p={...p,owner:ownerAt(p,m)};
  const months=['2026-12','2026-11'].filter(t=>t>=p.joined.slice(0,7));
  const select='<select aria-label="考核月" id="whichMonth">'+months.map(t=>'<option '+(t===m?'selected':'')+'>'+t+'</option>').join('')+'</select>';
  const header=btn('backBoard','‹ 返回绩效看板','link')+'<div class="row">'+staff({name:p.name,emp:p.number+' · '+p.role,key:p.legacy?newStaff().length+flowState.people.filter(x=>x.legacy).findIndex(x=>x.employee===p.employee):newStaff().findIndex(x=>x.employee===p.employee)})+tag(s)+'</div>';
  const source=flowState.candidates.find(c=>c.id===p.candidate);
  const profileInfo=kv([['工号',p.number],['入职日期',p.joined],['业务员编号',p.code],['指定考核人',p.owner],['档案编号',p.employee],['资料来源',source?source.source:'原有花名册']]);
  let card='<div class="row"><h3>月度绩效</h3>'+select+'</div>';
  if(res!=null)card+='<div class="score big"><strong>'+esc(res)+'</strong><small> / 100 分</small></div>';
  card+=personInsights(p,m);
  if(originalPeriod(p)){
    card+=p.legacyGoals.map(g=>'<div class="lineitem">'+pair(esc(g.kra),Number(g.progress).toFixed(2)+'%')+'<progress class="track" max="100" value="'+Number(g.progress)+'"></progress></div>').join('');
    card+='<p class="explain">原有员工使用 11 月表格复核。</p>'+btn('goReview','回到这位员工的表格复核','wide');
  }else{
    if(!r)card+='<p class="explain">入职资料已沿用。先确认本月销售与回款目标，再录入月末实绩。</p>';
    if(r){
      card+=[['销售',r.salesTarget,r.salesActual,70],['回款',r.payTarget,r.payActual,30]].map(([label,target,actual,w],i)=>
        '<div class="lineitem"><div class="row"><b>'+label+' · '+w+'%</b><b>'+(r.rates?r.rates[i]+'%':'待录入')+'</b></div>'+
        (r.rates?'<progress class="track '+(i?'blue':'')+'" max="100" value="'+Number(r.rates[i])+'"></progress>':'')+
        '<div class="dim">目标 '+money(target)+' 元　'+(actual!==''?'实际 '+money(actual)+' 元':'')+'</div></div>').join('');
      if(r.source)card+=pair('依据',r.source);
      if(r.note)card+=textBox('复核意见 · 本机人事账号',r.note);
    }
    if(emp)card+=btn('openReview',s==='new'?'进入绩效考核，设置目标':'查看本月考核','wide primary push');
    else {
      card+='<div class="formActions">'+(s==='scored'||s==='reviewed'?btn('correct','更正实绩'):'')+
       (s==='reviewed'?btn('toProfile','返回档案','primary'):btn('doScore',actions[!r?'plan':s==='planned'?'score':'review'],'primary'))+'</div>';
      card+='<p class="explain">按销售 70%、回款 30% 试算，单项封顶。仅供本机演示，复核后仍保留为考评草稿。</p>';
    }
  }
  const meta=r||a?kv([['考评单号',r?.appraisal||a?.name||'待算分'],['处理版本',r?'第 '+r.version+' 版':'原有草稿'],...(r?[['适用方案',r.rule||'销售 70% · 回款 30% · v1'],['计划编号',r.batch||r.cycle]]:[])]):'';
  const trail=r?.history.length?'<details><summary>历史版本 · '+r.history.length+' 条</summary>'+[...r.history].reverse().map(v=>'<div class="history">'+pair('第 '+v.version+' 版 · '+phases[v.stage],v.score==null?'待录入':v.score+' 分')+'<small>'+esc(v.updated)+(v.score!=null?'　销售 '+money(v.salesActual)+' 元 · 回款 '+money(v.payActual)+' 元':'')+'</small><small>'+esc(v.note||v.source||'设定目标')+'</small></div>').join('')+'</details>':'';
  $('archive').innerHTML=header+(emp?profileInfo+(source?btn('origin','查看招聘与面试记录 ›','link'):''):'<div class="hr"></div>'+pair('考核人',p.owner)+pair('业务员编号',p.code))+'<div class="hr"></div>'+card+meta+trail;
  $('archive').insertAdjacentHTML('beforeend',archivePanels(p,emp));
  bind('importPeriod',()=>periodImport(p));
  bind('addTraining',()=>trainingForm(p));
  bind('assignOwner',()=>trainingForm(p,true));
  bind('backBoard',()=>{openHR('dashboard',null,true);window.scrollTo(0,0)});
  bind('origin',()=>openHR('hiring',p.candidate,true));
  bind('openReview',()=>openHR('reviews',p.employee,true));
  bind('toProfile',()=>openHR('employees',p.employee,true));
  bind('doScore',()=>edit(!r?'plan':s==='planned'?'score':'review',p,r));
  bind('correct',()=>edit('score',p,r));
  bind('goReview',()=>{selectPage('home');$('search').value=p.number;filter='all';selected=-1;render()});
  if($('whichMonth'))$('whichMonth').onchange=e=>{monthById[p.employee]=e.target.value;tab='all';listView()};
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
    if(person.joined.slice(0,7)>data.month)return toast('该员工本月尚未入职');
    flowState=next;monthById[person.employee]=data.month;
    await openHR('reviews',person.employee,true);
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
  const perf=['plan','score','review'].includes(action), correcting=action==='score'&&record?.stage!=='planned';
  const name=esc(item.name), subject=perf?name+' · '+period(item)+' · 考核人 '+esc(item.owner):name+' · 销售代表';
  const field=(label,key,limit,type='text',wide=false)=>{
    const tag='name="'+key+'" required maxlength="'+limit+'"';
    let input=type==='memo'?'<textarea rows="3" '+tag+'></textarea>':'<input '+tag+' type="'+type+'">';
    if(type==='money')input='<input '+tag+' type="text" inputmode="decimal" placeholder="金额（元）">';
    if(key==='joined')input='<input '+tag+' type="date" min="2026-11-01" max="2026-12-31" value="2026-12-01">';
    return '<label class="'+(wide||type==='memo'?'span':'')+'">'+label+input+'</label>';
  };
  const amountField=(label,key)=>field(label,key,14,'money');
  let fields='',intro=subject,sample={},title=actions[action],submit='保存';
  switch(action){
    case 'apply':
      intro='销售代表 · 只填写虚构信息，邮箱请用 @example.org 或 @example.com。';
      fields=field('候选人姓名','name',30)+field('应聘来源','source',35)+field('演示邮箱','email',95,'email',true)+field('简历摘要','resume',1500,'memo')+
        '<label class="span">原招聘申请编号（选填）<input name="requestRef" maxlength="60"></label>'+
        '<label class="span">已有 AI 分析摘要（选填，粘贴虚构内容）<textarea name="aiNote" maxlength="600" rows="2"></textarea></label>';
      sample={name:'林冉',email:'sales.'+Date.now()+'@example.org',source:'内部推荐',resume:'有两年渠道销售经验，负责经销商开发和应收账款跟进。'};
      submit='登记并进入初筛';break;
    case 'screen':
      intro+='<br>'+esc(item.resume);
      fields=field('初筛意见','note',600,'memo');sample={note:'有渠道销售经验，面试时请核实其本人负责的回款工作。'};
      if(item.aiNote){
        intro+='<br><br>原工具分析 · '+esc(item.aiNote)+'<br>请对照简历核实，存疑处写入初筛意见。';
        fields=field('引用已核对的简历原文','evidence',300,'text',true)+fields;
      }
      submit='初筛通过';break;
    case 'interview':
      intro+='<br>初筛意见 · '+esc(item.screen);
      fields=field('面试人','interviewer',40,'text',true)+field('面试意见','note',800,'memo');
      sample={interviewer:'周岑',note:'能独立跟进经销商对账和逾期回款，建议录用。'};submit='保存面试记录';break;
    case 'offer':
      intro+='<br>'+esc(item.interviewer)+' · '+esc(item.interview)+'<br><br>请确认候选人已接受录用。提交后将生成本机录用单，进入待入职名单，不会发送邮件。';
      submit='确认已接受录用';break;
    case 'reject':
      intro+='<br>终止后将保留记录，无法继续办理入职。';
      fields=field('终止原因','note',600,'memo');sample={note:'候选人主动撤回申请。'};submit='确认终止';break;
    case 'onboard':{
      intro+='<br>'+esc(item.email)+' · '+esc(item.offer)+'<br>姓名、邮箱和岗位将直接带入档案。';
      fields=field('工号','number',15)+field('业务员编号','code',24)+field('考核人','owner',32)+field('入职日期','joined',10,'date')+
        field('出生日期','birthday',10,'date')+'<label>性别<select name="gender" required><option value="Prefer not to say">不透露</option><option value="Female">女</option><option value="Male">男</option><option value="Other">其他</option></select></label>';
      let n=107;
      while(flowState.people.some(p=>p.number===String(n).padStart(4,'0')||p.code==='S-'+(300+n)))n++;
      sample={number:String(n).padStart(4,'0'),code:'S-'+(300+n),owner:'周岑',joined:'2026-12-01',birthday:'1998-05-08',gender:'Female'};
      submit='确认入职并建档';break;
    }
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
      fields=field('复核意见','note',500,'memo');sample={note:'已核对业务员编号、销售与回款明细，同意本次试算结果。'};submit='确认复核';break;
  }
  const sheet=['plan','score'].includes(action)?monthlyRow(item,record):{};
  if(sheet.values)intro+='<br>'+btn('fromSheet','带入已复核月报','link');
  if(sheet.reason)intro+='<br>'+esc(sheet.reason);
  dialog(title,'<form id="flowForm"><div class="formIntro">'+intro+'</div><div class="formFields">'+fields+'</div>'+
    '<p id="formError" role="alert" hidden></p><div class="formActions">'+(fields?btn('fillDemo','填入示例','link'):'')+
    btn('cancelEdit','取消')+'<button class="primary" type="submit">'+submit+'</button></div></form>');
  const form=$('flowForm'),modal=$('dialog');
  const fill=values=>{for(const [key,value] of Object.entries(values))form.elements.namedItem(key).value=value};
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
    error.hidden=true;pending(true);
    try{
      const updated=await flowApi(payload);
      pending(false);modal.close();flowState=updated;
      const next=action==='onboard'?'employees':perf?'reviews':'hiring';
      await openHR(next,next==='hiring'?updated.result.id:updated.result.employee,true);
      if(innerWidth<=910)$('archive').scrollIntoView({block:'start'});
      toast(title+'已保存');
    }catch(err){
      pending(false);error.textContent=err.message==='Failed to fetch'?'连接中断。请刷新检查是否已保存。':err.message;error.hidden=false;
    }
  };
}
// The board reads only saved data. Workbook previews are excluded.
const boardFilter={month:'2026-11',owner:'',metric:'score',band:''};
const metricNames={score:'综合得分',sales:'销售达成率',pay:'回款达成率'};
function boardRows(month){
  const numeric=v=>v==null||v===''||!Number.isFinite(+v)?null:Number(v);
  return flowState.people.filter(p=>p.joined.slice(0,7)<=month).map(p=>{
    if(p.legacy&&month==='2026-11'){
      const record=p.legacyScores[0];
      const rate=prefix=>record?numeric(p.legacyGoals.find(g=>g.kra.startsWith(prefix))?.progress):null;
      const score=numeric(record?.final_score);
      return {p,month,score,sales:rate('销售'),pay:rate('回款'),stage:score==null?'missing':'draft'};
    }
    const r=flowState.reviews.find(x=>x.employee===p.employee&&x.month===month);
    return {p,month,score:numeric(r?.score),sales:numeric(r?.rates?.[0]),pay:numeric(r?.rates?.[1]),stage:r?.stage||'new'};
  });
}
function boardAverage(rows,key){
  const valid=rows.map(r=>r[key]).filter(Number.isFinite);
  return valid.length?valid.reduce((s,n)=>s+n,0)/valid.length:null;
}
function rankBar(value,avg,metric){
  if(value==null)return '<span class="dim">暂无指标</span>';
  const color={score:'#12826e',sales:'#148d78',pay:'#5686cc'}[metric];
  return '<svg class="rankPlot" width="100%" height="26" aria-hidden="true">'+
    '<rect y="6" height="14" width="100%" rx="4" fill="#edf2f4"/>'+
    '<rect y="6" height="14" width="'+Math.min(100,Math.max(0,value))+'%" rx="4" fill="'+color+'"/>'+
    '<line x1="'+avg+'%" x2="'+avg+'%" y1="2" y2="24" stroke="#b9671c" stroke-width="2" stroke-dasharray="3 2"/></svg>';
}
function paintBoard(){
  const {month,metric,band}=boardFilter;
  const all=boardRows(month);
  const owners=[...new Set(all.map(x=>ownerAt(x.p,month)))];
  if(!owners.includes(boardFilter.owner))boardFilter.owner='';
  const owner=boardFilter.owner, rows=all.filter(x=>!owner||ownerAt(x.p,month)===owner);
  const scored=rows.filter(x=>x.score!=null);
  const reviewed=scored.filter(x=>x.stage==='reviewed').length;
  const draft=scored.filter(x=>x.stage==='draft').length;
  const means=Object.fromEntries(Object.keys(metricNames).map(k=>[k,boardAverage(scored,k)]));
  const value=n=>n==null?'—':n.toFixed(2);
  const stat=(label,id,v,unit,hint)=>'<div class="statBox"><span>'+label+'</span><div class="statVal"><b id="'+id+'">'+v+'</b><small>'+unit+'</small></div><small>'+hint+'</small></div>';
  const options=(list,selected)=>list.map(([v,t])=>'<option value="'+esc(v)+'" '+(v===selected?'selected':'')+'>'+esc(t)+'</option>').join('');
  const stats=stat('已出分','boardCount',scored.length,' / '+rows.length+' 人','按入职日期筛选在职员工')+
    stat('平均得分','boardMean',value(means.score),' 分','满分 100 · 未出分不计入')+
    stat('已复核','boardReviewed',reviewed,' 人','原有草稿 '+draft+' 人 · 待复核 '+(scored.length-reviewed-draft)+' 人')+
    stat('未出分','boardMissing',rows.length-scored.length,' 人','待定目标 '+rows.filter(x=>x.stage==='new').length+' 人 · 待录实绩 '+rows.filter(x=>x.stage==='planned').length+' 人');
  const bands=[['high','95 分及以上',x=>x.score>=95],['middle','90 至不足 95',x=>x.score>=90&&x.score<95],['low','低于 90 分',x=>x.score!=null&&x.score<90],['pending','未出分',x=>x.score==null]];
  const bars=bands.map(([id,t,match])=>{
    const n=rows.filter(match).length;
    return '<button class="band '+(band===id?'on':'')+'" data-band="'+id+'" aria-pressed="'+(band===id)+'"><span>'+t+'</span><progress max="'+Math.max(1,rows.length)+'" value="'+n+'"></progress><b>'+n+' 人</b></button>';
  }).join('');
  const active=bands.find(x=>x[0]===band);
  const ranked=[...rows].sort((a,b)=>(b[metric]??-1)-(a[metric]??-1)||a.p.number.localeCompare(b.p.number));
  const rankedHtml=ranked.filter(r=>!active||active[2](r)).map(r=>{
    const n=r[metric],rank=n==null?'—':ranked.findIndex(x=>x[metric]===n)+1;
    const title=['销售','回款'].map((label,i)=>{const v=i?r.pay:r.sales;return label+' '+(v==null?'暂无数据':value(v)+'%')}).join(' · ');
    return '<button class="rankLine '+(n==null?'missing':'')+'" data-number="'+esc(r.p.number)+'" title="'+title+' · 查看档案">'+
      '<i>'+rank+'</i><div class="rankName"><b>'+esc(r.p.name)+'</b><small>'+esc(r.p.number)+'<span class="rankStage"> · '+esc(phases[r.stage]||'暂无考评')+'</span></small></div>'+
      (r.score==null?'<span class="dim">'+esc(phases[r.stage]||'暂无考评')+'</span>':rankBar(n,means[metric],metric))+'<strong>'+value(n)+(metric!=='score'&&n!=null?'%':'')+'</strong></button>';
  }).join('');
  const bench=['sales','pay'].map(k=>'<div class="bench '+k+'"><div class="row"><span>'+metricNames[k]+'</span><b>'+value(means[k])+(means[k]==null?'':'%')+'</b></div>'+
    (means[k]==null?'':'<progress max="100" value="'+means[k]+'"></progress>')+'</div>').join('');
  const head=(title,help,control='')=>'<div class="chartHead"><div><h3>'+title+'</h3><p>'+help+'</p></div>'+control+'</div>';
  live.innerHTML='<div class="board"><div class="page-head"><div><div class="eyebrow">销售代表 · 已保存的月度考评</div><h1>绩效看板</h1></div>'+
    '<div class="actions"><label><span>考核月</span><select id="boardMonth">'+options([['2026-11','2026 年 11 月'],['2026-12','2026 年 12 月']],month)+'</select></label>'+
    '<label><span>考核人</span><select id="boardOwner">'+options([['','全部考核人'],...owners.map(o=>[o,o])],owner)+'</select></label>'+btn('boardReload','刷新')+'</div></div>'+
    '<div class="boardStats">'+stats+'</div><div class="boardGrid"><section class="panel rankPanel">'+
    head('员工表现',active?'筛选中 · '+active[1]+'，保留组内名次':'点击员工，查看个人表现与考评依据','<select aria-label="排序指标" id="boardMetric">'+options(Object.entries(metricNames),metric)+'</select>')+
    '<div class="rankLegend"><span>名次　员工 / 工号</span><span>橙色虚线 · 均值 '+value(means[metric])+(metric==='score'?' 分':'%')+'</span></div>'+
    '<div id="rankChart">'+(rankedHtml||'<p class="empty">这个分段暂无员工</p>')+'</div></section>'+
    '<div class="boardSide"><section class="panel">'+head('得分分布','点选分段筛选员工',band?btn('clearBand','清除筛选','link'):'')+'<div class="bands">'+bars+'</div></section>'+
    '<section class="panel">'+head('平均达成率','按已出分员工计算，单项最高 100%')+'<div class="benchMarks">'+bench+'</div></section></div></div>'+
    '<div class="boardTools"><small>本机演示 · 包含考评草稿，未出分员工不参与排名。</small>'+btn('boardPeriod','导入半年与年度考评','link')+btn('efficiencyOpen','对比处理用时','link')+'</div>'+
    '<p class="boardNote">分段仅用于查看分布。表格试算需保存至考评后才在这里显示。</p></div>';
  bind('boardPeriod',()=>periodImport());
  bind('efficiencyOpen',()=>efficiencyDialog());
  for(const [id,k] of [['boardMonth','month'],['boardOwner','owner'],['boardMetric','metric']]){
    $(id).onchange=e=>{boardFilter[k]=e.target.value;if(k!=='metric')boardFilter.band='';paintBoard()};
  }
  bind('boardReload',()=>openHR('dashboard'));
  bind('clearBand',()=>{boardFilter.band='';paintBoard()});
  for(const el of live.querySelectorAll('[data-band]'))el.onclick=()=>{boardFilter.band=el.dataset.band===band?'':el.dataset.band;paintBoard()};
  for(const el of live.querySelectorAll('.rankLine'))el.onclick=async()=>{
    const {p}=rows.find(x=>x.p.number===el.dataset.number);
    monthById[p.employee]=month;
    await openHR('employees',p.employee,true);
    if(innerWidth<=910)$('archive').scrollIntoView({block:'start'});
  };
}

bind('dashboard',()=>openHR('dashboard'));
bind('reviews',()=>openHR('reviews'));
window.addEventListener('hashchange',()=>{
  const dest=location.hash.slice(1);
  if(!sending&&!$('dialog').open&&flowPages.includes(dest)&&dest!==viewId)openHR(dest);
});
const firstPage=location.hash.slice(1);
openHR(flowPages.includes(firstPage)?firstPage:'dashboard');

'use strict';
// Each transition is committed by Frappe before replacing the in-memory view.
const live=$('live'), flowPages=['hiring','employees','reviews','home'];
const phases={applied:'待初筛',screened:'待面试',interviewed:'待录用确认',offered:'待入职',hired:'已入职',rejected:'已终止',new:'待定目标',planned:'待录实绩',scored:'待复核',reviewed:'已复核',draft:'考评草稿'};
const actions={apply:'登记候选人',screen:'初筛通过',interview:'完成面试',offer:'确认录用',onboard:'办理入职',reject:'终止招聘',plan:'设置月度目标',score:'录入实绩',review:'复核考评'};
let flowState, chosen=history.state?.chosen||{}, monthById=history.state?.monthById||{}, viewId='hiring', seq=0, sending=false, query='',tab='all';
const tag=(s)=>'<span class="badge '+(['hired','reviewed'].includes(s)?'done':['rejected','draft'].includes(s)?'neutral':['offered','scored'].includes(s)?'flag':'todo')+'">'+esc(phases[s]||s)+'</span>';
const btn=(id,t,cls='')=>'<button type="button" class="'+cls+'" id="'+id+'">'+t+'</button>';
const bind=(id,fn)=>{if($(id))$(id).onclick=fn};
const newStaff=()=>flowState.people.filter(p=>!p.legacy);
const currentReview=p=>flowState.reviews.find(r=>r.employee===p.employee&&r.month===period(p));
const period=p=>p.legacy?'2026-11':monthById[p.employee]||'2026-12';
const archiveStage=p=>p.legacy?'draft':currentReview(p)?.stage||'new';
function scoreOf(p){return p.legacy?(p.legacyScores.length?Number(p.legacyScores[0].final_score).toFixed(2):null):currentReview(p)?.score}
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
  if(key)chosen[id]=flowState.people.find(p=>p.number===key)?.employee||key;
  paint();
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
  const visible=rows.filter(x=>matches(x,tab)&&[x.name,x.email,x.number,x.code,x.owner].some(t=>t?.toLowerCase().includes(query.trim().toLowerCase())));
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
     textBox('简历摘要',c.resume)+textBox('初筛意见',c.screen)+textBox('面试记录 · '+c.interviewer,c.interview)+
     (c.stage==='offered'?'<p class="explain">已接受录用。入职时将带入姓名、邮箱、岗位及录用记录。</p>':'')+
     (c.events.length?'<details><summary>办理记录 · '+c.events.length+' 步</summary>'+c.events.map(ev=>pair(actions[ev.action],ev.at)).join('')+'</details>':'')+'</div>';
  bind('advance',()=>next==='employee'?openHR('employees',c.employee,true):edit(next,c));
  bind('reject',()=>edit('reject',c));
}
function profile(p,emp){
  const r=currentReview(p),a=p.legacyScores[0],s=archiveStage(p),res=scoreOf(p),m=period(p);
  const months=['2026-12','2026-11'].filter(t=>t>=p.joined.slice(0,7));
  const select=p.legacy?'<span class="dim">2026 年 11 月</span>':'<select aria-label="考核月" id="whichMonth">'+months.map(t=>'<option '+(t===m?'selected':'')+'>'+t+'</option>').join('')+'</select>';
  const header='<div class="row">'+staff({name:p.name,emp:p.number+' · '+p.role,key:p.legacy?newStaff().length+flowState.people.filter(x=>x.legacy).indexOf(p):newStaff().indexOf(p)})+tag(s)+'</div>';
  const source=flowState.candidates.find(c=>c.id===p.candidate);
  const profileInfo=kv([['工号',p.number],['入职日期',p.joined],['业务员编号',p.code],['指定考核人',p.owner],['档案编号',p.employee],['资料来源',source?source.source:'原有花名册']]);
  let card='<div class="row"><h3>月度绩效</h3>'+select+'</div>';
  if(res!=null)card+='<div class="score big"><strong>'+esc(res)+'</strong><small> / 100 分</small></div>';
  if(p.legacy){
    card+=p.legacyGoals.map(g=>'<div class="lineitem">'+pair(esc(g.kra),Number(g.progress).toFixed(2)+'%')+'<progress class="track" max="100" value="'+Number(g.progress)+'"></progress></div>').join('');
    card+='<p class="explain">原有员工使用 11 月表格复核。半年、年度暂无结果。</p>'+btn('goReview','回到这位员工的表格复核','wide');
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
  const meta=r||a?kv([['考评单号',r?.appraisal||a?.name||'待算分'],['处理版本',r?'第 '+r.version+' 版':'原有草稿']]):'';
  const trail=r?.history.length?'<details><summary>历史版本 · '+r.history.length+' 条</summary>'+[...r.history].reverse().map(v=>'<div class="history">'+pair('第 '+v.version+' 版 · '+phases[v.stage],v.score==null?'待录入':v.score+' 分')+'<small>'+esc(v.updated)+(v.score!=null?'　销售 '+money(v.salesActual)+' 元 · 回款 '+money(v.payActual)+' 元':'')+'</small><small>'+esc(v.note||v.source||'设定目标')+'</small></div>').join('')+'</details>':'';
  $('archive').innerHTML=header+(emp?profileInfo+(source?btn('origin','查看招聘与面试记录 ›','link'):''):'<div class="hr"></div>'+pair('考核人',p.owner)+pair('业务员编号',p.code))+'<div class="hr"></div>'+card+meta+trail;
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
    const person=next.people.find(p=>!p.legacy&&p.number===row.emp);
    if(!person||person.name!==row.name||person.code!==row.code||person.owner!==row.owner){
      return toast('未匹配到新员工，请核对工号、姓名、业务员编号和考核人');
    }
    if(person.joined.slice(0,7)>data.month)return toast('该员工本月尚未入职');
    flowState=next;monthById[person.employee]=data.month;
    await openHR('reviews',person.employee,true);
    if(innerWidth<=910)$('archive').scrollIntoView({block:'start'});
    toast('已定位 '+person.name+' 的月考。打开目标或实绩表单可核对并带入月报。');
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
      fields=field('候选人姓名','name',30)+field('应聘来源','source',35)+field('演示邮箱','email',95,'email',true)+field('简历摘要','resume',1500,'memo');
      sample={name:'林冉',email:'sales.'+Date.now()+'@example.org',source:'内部推荐',resume:'有两年渠道销售经验，负责经销商开发和应收账款跟进。'};
      submit='登记并进入初筛';break;
    case 'screen':
      intro+='<br>'+esc(item.resume);
      fields=field('初筛意见','note',600,'memo');sample={note:'有渠道销售经验，面试时请核实其本人负责的回款工作。'};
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
    if(perf)Object.assign(payload,{employee:item.employee,month:period(item),version:record?.version});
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
bind('reviews',()=>openHR('reviews'));
const firstPage=location.hash.slice(1);
openHR(flowPages.includes(firstPage)?firstPage:'hiring');

'use strict';
// The board reads only saved data. Workbook previews are excluded.
const boardFilter={month:'2026-11',owner:'',department:'',metric:'score',band:'',roster:'auto'};
const rosterNames={auto:'应考名单',all:'全部在职',outside:'名单外'};
const metricNames={score:'综合得分',sales:'销售计分进度',pay:'回款计分进度'};
const analyticsMonths=['2026-11','2026-12','2027-01','2027-02'];
const analyticsStages={new:'待定目标',planned:'待录实绩',scored:'待复核',reviewed:'已复核',published:'已发布',draft:'原有草稿',missing:'待核实'};
const stageName=k=>analyticsStages[k]||'暂无考评';
const measureNumber=v=>{
  if(typeof v!=='number' && (typeof v!=='string'||!/^\d+(?:\.\d+)?$/.test(v.trim())))return null;
  return Number.isFinite(Number(v))&&Number(v)>=0 ? Number(v):null;
};
function evaluationBasis(r){
  if(!r)return '';
  const detail=(r.criteria||[]).map(x=>[x.label,Number(x.weight)]).sort((a,b)=>a[0].localeCompare(b[0]));
  return JSON.stringify([r.kind||'sales',r.rule,r.kind==='external'?'':r.effective,detail]);
}
function comparisonLimit(old,now){
  if(!old)return '无上月结果';
  if(old.disputed||now?.disputed)return '反馈待核实';
  const ready=r=>['reviewed','published'].includes(r?.stage)&&measureNumber(r.score)!=null&&Number(r.score)<=100;
  if(!ready(old)||!ready(now))return '两月复核未齐';
  if([old,now].some(r=>measurement(r,'sales').invalid||measurement(r,'pay').invalid))return '指标待核实';
  if(!now.rule||evaluationBasis(now)!==evaluationBasis(old))return '方案或指标版本不同';
  return '';
}
function visibleDuring(p,m){
  if(!p.joined||p.joined.slice(0,7)>m||(p.exitMonth&&p.exitMonth<=m))return false;
  if(roleView.role==='manager'&&!Array.isArray(p.visibleMonths))return false;
  return !p.visibleMonths||p.visibleMonths.includes(m);
}
const metricFixed=n=>Number.isFinite(n)?(Math.round((n+Number.EPSILON*Math.abs(n))*100)/100).toFixed(2):'—';
const metricPercent=n=>metricFixed(n)+(n==null?'':'%');
const metricAmount=n=>n==null?'—':money(n)+' 元';
const analyticsRole=()=>['hr','boss','manager'].includes(roleView.role);
function measurement(r,key){
  const target=measureNumber(r?.[key+'Target']), actual=measureNumber(r?.[key+'Actual']);
  const reported=measureNumber(r?.rates?.[key==='sales'?0:1]);
  const invalid=[key+'Target',key+'Actual'].some(k=>r?.[k]!=null&&r[k]!==''&&measureNumber(r[k])==null)
    ||target===0||(actual!=null&&target==null);
  const raw=target>0&&actual!=null ? actual/target*100:null;
  const progress=invalid?null:reported==null?null:Math.min(100,reported);
  return {target,actual,invalid,raw,progress};
}
function hasRoster(month){
  return !!flowState?.rosterMonths?.includes(month)||flowState?.people.some(p=>
    visibleDuring(p,month)&&typeof p.eligibleMonths?.[month]==='boolean')||false;
}
function rosterRows(rows,scope,loaded){
  if(!loaded||scope==='all')return rows;
  return rows.filter(r=>r.eligible===(scope==='auto'));
}
function boardRows(month,scope='all'){
  if(!analyticsRole())return [];
  const all=flowState.people.filter(p=>visibleDuring(p,month)).map(p=>{
    const r=reviewAt(p,month), sales=measurement(r,'sales'), pay=measurement(r,'pay');
    const score=measureNumber(r?.score);
    const invalid=sales.invalid||pay.invalid||score>100;
    const value=invalid?null:score;
    return {p,month,eligible:p.eligibleMonths?.[month],score:value,sales:value==null?null:sales.progress,pay:value==null?null:pay.progress,
      stage:invalid?'missing':r?.stage||'new',owner:ownerAt(p,month)||'',department:departmentAt(p,month)||''};
  });
  return scope==='all'?all:rosterRows(all,scope,hasRoster(month));
}
function boardAverage(rows,key){
  const valid=rows.map(r=>r[key]).filter(Number.isFinite);
  return valid.length?valid.reduce((s,n)=>s+n,0)/valid.length:null;
}
function analyticsScope(all){
  return all.filter(x=>(!boardFilter.department||x.department===boardFilter.department)&&
    (boardFilter.owner===''||x.owner===(boardFilter.owner??'')));
}
function rosterBar(rows,loaded){
  if(!loaded)return '';
  const unknown=rows.filter(r=>typeof r.eligible!=='boolean').length;
  return '<div class="rosterBar" id="boardRoster" role="group" aria-label="统计范围">'+
    Object.entries(rosterNames).map(([key,title])=>'<button type="button" data-roster="'+key+'" aria-pressed="'+
      (key===boardFilter.roster)+'">'+title+' <b>'+rosterRows(rows,key,true).length+'</b></button>').join('')+
    '<small>按所选部门和考核人统计。'+(unknown?unknown+' 人名单状态待核实，仅列入全部在职。':'名单外不计入应考进度。')+'</small></div>';
}
function ownerProgress(rows,stageKeys,chips,stageLabel,eligibleOnly){
  const groups=new Map();
  for(const {owner,stage} of rows){
    if(!groups.has(owner))groups.set(owner,{n:0,counts:{}});
    const g=groups.get(owner);
    g.n++;
    g.counts[stage]=(g.counts[stage]||0)+1;
  }
  const selected=boardFilter.owner!=='';
  const matrix=[...groups].map(([owner,{n,counts}])=>{
    const name=esc(owner||'考核人待核实');
    const peak=Math.max(...stageKeys.filter(k=>k!=='published').map(k=>counts[k]||0));
    const cells=stageKeys.map(k=>{
      const count=counts[k]||0;
      if(!count)return '<span class="ownerZero">0</span>';
      const focus=eligibleOnly&&k!=='published'&&count===peak;
      return '<button type="button" class="ownerCell'+(focus?' peak':'')+'" data-step="'+k+'" aria-pressed="'+
        (selected&&boardFilter.band===k)+'" aria-label="'+name+' · '+stageLabel(k)+' '+count+' 人'+(focus?'，当前积压最多':'')+'，查看名单">'+
        '<span>'+stageLabel(k)+'</span><b>'+count+'</b></button>';
    }).join('');
    return '<div class="ownerRow" data-owner="'+esc(owner)+'">'+
      '<button type="button" class="ownerName" data-step="" aria-label="'+name+'，查看全部 '+n+' 人">'+
      '<b>'+name+'</b><small>'+n+' 人</small></button>'+cells+'</div>';
  }).join('');
  return '<section id="ownerProgress" class="panel ownerProgress'+(stageKeys.includes('missing')?' withMissing':'')+'">'+
    '<div class="chartHead"><div><h3>考核人进度</h3><p>点人数查看名单。'+
    (eligibleOnly?'◆ 表示该考核人待处理人数最多的环节。':'按已保存的记录分组，未出分不代表漏考。')+'</p></div>'+
    (selected?btn('allOwners','全部考核人','link'):'')+'</div>'+
    '<div class="analyticsStages" role="group" aria-label="按考评进度筛选"><span>考核人 · 人数</span>'+chips+'</div>'+
    '<div class="ownerRows">'+matrix+'</div></section>';
}
function rankBar(value,avg,metric){
  if(value==null)return '<span class="dim">暂无指标</span>';
  const color=metric==='pay'?'var(--pay)':'var(--brand)';
  return '<svg class="rankPlot" width="100%" height="26" aria-hidden="true">'+
    '<rect y="6" height="14" width="100%" rx="4" fill="#edf2f4"/>'+
    '<rect y="6" height="14" width="'+Math.min(100,value)+'%" rx="4" fill="'+color+'"/>'+
    '<line x1="'+avg+'%" x2="'+avg+'%" y1="2" y2="24" stroke="var(--mean-line)" stroke-width="2" stroke-dasharray="3 2"/></svg>';
}
function reviewPeriods(){
  if(!['hr','boss'].includes(roleView.role))return '';
  const cards=analyticsMonths.map(m=>{
    const rows=boardRows(m,'auto'),n=rows.length;
    const count=stage=>rows.filter(row=>row.stage===stage).length;
    const published=count('published'),reviewed=count('reviewed'),done=published+reviewed;
    const share=k=>n?Math.round(1000*k/n)/10:0;
    const detail=!n?'暂无人员':count('new')===n?'尚无考评':
      '已发布 '+published+' · 复核待发布 '+reviewed;
    return '<button type="button" data-board-period="'+m+'" aria-current="'+(m===boardFilter.month)+'">'+
      '<span class="periodMonth">'+m+'<small>'+(hasRoster(m)?'应考名单':'在职样本')+'</small></span>'+
      '<span class="periodTotal"><b>'+done+' / '+n+'</b> 人</span>'+
      '<span class="periodBar" aria-hidden="true"><svg viewBox="0 0 100 6" preserveAspectRatio="none">'+
      '<rect width="'+share(done)+'" height="6" fill="var(--brand-light)"/><rect width="'+share(published)+'" height="6" fill="var(--brand)"/></svg></span>'+
      '<small>'+detail+'</small></button>';
  });
  return '<section class="panel periodCompare" id="reviewPeriods"><div><h3>各月复核进度</h3>'+
    '<p>已复核（含发布） / 当月人数 · 全部部门。点月份查看当月名单，缺少考评不计零分。</p></div>'+
    '<div class="periodCards">'+cards.join('')+'</div></section>';
}
function paintBoard(){
  if(!analyticsRole()){live.innerHTML='<div class="panel empty">当前视角不可查看团队看板。</div>';return}
  const {month,metric,band}=boardFilter;
  const all=boardRows(month);
  const loaded=hasRoster(month);
  if(!loaded)boardFilter.roster='auto';
  const eligibleOnly=loaded&&boardFilter.roster==='auto';
  const range=loaded?rosterNames[boardFilter.roster]:'在职样本';
  const stageLabel=k=>k==='new'&&!eligibleOnly?'未设目标':stageName(k);
  const unique=(group,k)=>[...new Set(group.map(r=>r[k]).filter(Boolean))];
  const departments=unique(all,'department');
  if(!departments.includes(boardFilter.department))boardFilter.department='';
  const departmentRows=all.filter(x=>!boardFilter.department||x.department===boardFilter.department);
  const owners=unique(departmentRows,'owner');
  const unassigned=departmentRows.some(x=>!x.owner);
  if(boardFilter.owner===null?!unassigned:!owners.includes(boardFilter.owner))boardFilter.owner='';
  const available=analyticsScope(all);
  const cohort=rosterRows(available,boardFilter.roster,loaded);
  const basisFor=x=>evaluationBasis(reviewAt(x.p,month));
  const schemes=new Map();
  for(const x of cohort){
    const r=reviewAt(x.p,month);
    const id=basisFor(x);
    if(!id||schemes.has(id))continue;
    const weights=(r.criteria||[]).map(z=>z.label+' '+Number(z.weight)+'%').join(' / ');
    schemes.set(id,(r.rule||'方案待核实')+(weights?' · '+weights:''));
  }
  if(schemes.size<=1||!schemes.has(boardFilter.basis))boardFilter.basis='';
  const rows=boardFilter.basis?cohort.filter(x=>basisFor(x)===boardFilter.basis):cohort;
  const scored=rows.filter(x=>x.score!=null);
  const count=k=>rows.filter(x=>x.stage===k).length;
  const means=Object.fromEntries(Object.keys(metricNames).map(k=>[k,boardAverage(scored,k)]));
  const valid=k=>scored.filter(x=>x[k]!=null).length;
  const value=metricFixed;
  const stat=(label,id,v,unit,hint,filter)=>'<button type="button" class="statBox" data-scope="'+filter+'" aria-pressed="'+(band===filter)+'"><span>'+label+'</span><div class="statVal"><b id="'+id+'">'+v+'</b><small>'+unit+'</small></div><small>'+hint+'</small></button>';
  const options=(list,selected)=>list.map(([v,t])=>'<option value="'+esc(v)+'" '+(v===selected?'selected':'')+'>'+esc(t)+'</option>').join('');
  const stats=stat('已出分','boardCount',scored.length,' / '+rows.length+' 人',range+' · 含草稿','valid')+
    stat('平均得分','boardMean',value(means.score),' 分',range+' · '+scored.length+' 人有效','mean')+
    stat('复核待发布','boardReviewed',count('reviewed'),' 人','另有 '+count('published')+' 人已发布','reviewed')+
    stat('未出分','boardMissing',rows.length-scored.length,' 人',stageLabel('new')+' '+count('new')+' 人 · 待录实绩 '+count('planned')+' 人','pending');
  const bands=[['high','95 分及以上',x=>x.score>=95],['middle','90 至不足 95',x=>x.score>=90&&x.score<95],['low','低于 90 分',x=>x.score!=null&&x.score<90],['pending','未出分',x=>x.score==null]];
  const stageKeys=['new','planned','scored','draft','reviewed','published',...(count('missing')?['missing']:[])];
  const chips=stageKeys.map(k=>'<button type="button" data-scope="'+k+'" aria-pressed="'+(band===k)+'">'+stageLabel(k)+' <b id="board-'+k+'">'+count(k)+'</b></button>').join('');
  const bars=bands.map(([id,t,match])=>{
    const n=rows.filter(match).length;
    return '<button type="button" class="band '+(band===id?'on':'')+'" data-band="'+id+'" aria-pressed="'+(band===id)+'"><span>'+t+'</span><progress max="'+Math.max(1,rows.length)+'" value="'+n+'"></progress><b>'+n+' 人</b></button>';
  }).join('');
  const groups=[...bands,...stageKeys.map(k=>[k,stageLabel(k),x=>x.stage===k]),
    ['valid','已出分',x=>x.score!=null],['mean','均分样本',x=>x.score!=null],
    ['has-sales','销售进度样本',x=>x.sales!=null],['has-pay','回款进度样本',x=>x.pay!=null]];
  const active=groups.find(x=>x[0]===band);
  const mixed=schemes.size>1&&!boardFilter.basis;
  const ranked=[...rows].sort((a,b)=>(b[metric]??-1)-(a[metric]??-1)||a.p.number.localeCompare(b.p.number));
  const displayed=ranked.filter(r=>!active||active[2](r));
  const rankedHtml=displayed.map(r=>{
    const n=r[metric],rank=mixed||n==null?'—':ranked.findIndex(x=>x[metric]===n)+1;
    const title=reviewAt(r.p,month)?.kind==='external'?'岗位原表总分':'销售计分 '+metricPercent(r.sales)+' · 回款计分 '+metricPercent(r.pay);
    return '<button type="button" class="rankLine '+(n==null?'missing':'')+'" data-number="'+esc(r.p.number)+'" data-employee="'+esc(r.p.employee)+'" title="'+title+' · 查看档案">'+
      '<i>'+rank+'</i><div class="rankName"><b>'+esc(r.p.name)+'</b><small>'+esc(r.p.number)+'<span class="rankStage"> · '+stageLabel(r.stage)+'</span></small></div>'+
      (r.score==null?'<span class="dim">'+stageLabel(r.stage)+'</span>':rankBar(n,means[metric],metric))+'<strong>'+value(n)+(metric!=='score'&&n!=null?'%':'')+'</strong></button>';
  }).join('');
  const bench=['sales','pay'].map(k=>'<button type="button" data-scope="has-'+k+'" class="bench '+k+'" aria-pressed="'+(band==='has-'+k)+'"><span class="row"><span>'+metricNames[k]+' · '+valid(k)+' 人</span><b>'+metricPercent(means[k])+'</b></span>'+
    (means[k]==null?'':'<progress max="100" value="'+means[k]+'"></progress>')+'</button>').join('');
  const head=(title,help,control='')=>'<div class="chartHead"><div><h3>'+title+'</h3><p>'+help+'</p></div>'+control+'</div>';
  const filterOptions=(title,values,selected)=>options([['',title],...values.map(v=>[v,v])],selected);
  const noData=rows.length?'此分段暂无员工，试试其他筛选条件。':
    !all.length?'当前月份与视角没有可见的在职员工。':'当前筛选范围内没有'+range+'人员。';
  const ownerText=boardFilter.owner===null?'考核人待核实':boardFilter.owner;
  const caption=[month,boardFilter.department,ownerText,range,schemes.get(boardFilter.basis),active?.[1]].filter(Boolean).map(esc).join(' · ');
  const withDept=all.filter(x=>x.department).length;
  live.innerHTML='<div class="board analyticsBoard"><div class="page-head"><div><div class="eyebrow">'+range+' · 已保存的月度考评</div><h1>绩效看板</h1></div>'+
    '<div class="actions">'+(roleView.role==='boss'&&window.salesInsights?btn('salesOpen',flowState.ledger?.month===month?'销售经营分析 · 已保存':'销售经营分析 · 模拟','primary'):'')+
    '<label><span>考核月</span><select id="boardMonth">'+options(analyticsMonths.map(m=>[m,m.replace('-',' 年 ')+' 月']),month)+'</select></label>'+
    '<label><span>部门</span><select id="boardDepartment" '+(departments.length?'':'disabled')+'>'+filterOptions(departments.length?'全部部门':'部门待核实',departments,boardFilter.department)+'</select></label>'+
    '<label><span>考核人</span><select id="boardOwner">'+filterOptions('全部考核人',owners,boardFilter.owner)+
    (unassigned?'<option data-unassigned '+(boardFilter.owner===null?'selected':'')+'>考核人待核实</option>':'')+'</select></label>'+btn('boardReload','刷新')+'</div></div>'+
    rosterBar(available,loaded)+(schemes.size>1?'<div class="schemeBar"><label>考评方案<select id="boardBasis">'+options([['','全部方案'],...[...schemes].map(([id,name],i)=>[id,(i+1)+' · '+name])],boardFilter.basis)+'</select></label><small>'+(boardFilter.basis?'仅统计已有该方案记录的员工。':'共 '+schemes.size+' 套口径，综合均值仅供总览。选择同一方案后显示名次。')+'</small></div>':'')+'<div class="boardStats">'+stats+'</div>'+
    reviewPeriods()+(all.length?ownerProgress(rows,stageKeys,chips,stageLabel,eligibleOnly):'')+
    '<div class="boardGrid"><section class="panel rankPanel">'+
    head('员工表现',caption+' · '+displayed.length+' 人'+(active&&!mixed?'，保留组内名次':''),'<select aria-label="排序指标" id="boardMetric">'+options(Object.entries(metricNames),metric)+'</select>')+
    '<div class="rankLegend"><span>'+(active?btn('clearBand','清除筛选 ×','link'):mixed?'员工 / 工号':'名次　员工 / 工号')+'</span><span>均值 '+(metric==='score'?value(means.score)+' 分':metricPercent(means[metric]))+' · '+valid(metric)+' 人</span></div>'+
    '<div id="rankChart">'+(rankedHtml||'<p class="empty">'+noData+'</p>')+'</div></section>'+
    '<div class="boardSide"><section class="panel">'+head('得分分布','按当前筛选范围 · '+rows.length+' 人，点选分段查看名单')+'<div class="bands">'+bars+'</div></section>'+
    '<section class="panel">'+head('平均计分进度','仅统计范围内已出分且有该指标的员工，单项封顶 100%')+'<div class="benchMarks">'+bench+'</div></section></div></div>'+
    '<div class="boardTools"><small>'+(!loaded&&all.length?'未导入应考名单，按在职样本统计。':'')+'未出分不计入排名或均值。</small>'+(roleView.role==='hr'?btn('boardPeriod','导入半年与年度考评','link'):'')+btn('efficiencyOpen','对比处理用时','link')+'</div>'+
    '<p class="boardNote">分段仅筛选名单，均值沿用所选月份、部门和考核人的样本。'+(withDept<all.length?'有 '+(all.length-withDept)+' 人部门待核实，仅列入全部部门。':'')+'</p></div>';
  bind('boardPeriod',()=>periodImport());
  bind('salesOpen',()=>window.salesInsights(month));
  bind('efficiencyOpen',()=>efficiencyDialog());
  if($('boardBasis'))$('boardBasis').onchange=e=>{boardFilter.basis=e.target.value;boardFilter.band='';paintBoard()};
  $('boardMonth').onchange=e=>{boardFilter.basis='';boardFilter.band='';boardFilter.roster='auto';changeMonth(e.target.value)};
  for(const [id,k] of [['boardDepartment','department'],['boardOwner','owner'],['boardMetric','metric']]){
    $(id).onchange=e=>{
      if(k!=='metric')boardFilter.basis='';
      boardFilter[k]=e.target.selectedOptions[0].hasAttribute('data-unassigned')?null:e.target.value;
      if(k!=='metric')boardFilter.band='';
      paintBoard();$(id).focus({preventScroll:true});
    };
  }
  for(const el of live.querySelectorAll('[data-board-period]'))el.onclick=async()=>{
    const m=el.dataset.boardPeriod;
    boardFilter.basis=boardFilter.owner=boardFilter.department=boardFilter.band='';
    boardFilter.roster='auto';
    if(m===boardFilter.month)paintBoard();
    else await changeMonth(m);
    if(boardFilter.month===m)live.querySelector('[data-board-period][aria-current=true]')?.focus({preventScroll:true});
  };
  bind('boardReload',()=>openHR('dashboard'));
  bind('clearBand',()=>{boardFilter.band='';paintBoard();$('boardMetric').focus({preventScroll:true})});
  bind('allOwners',()=>{boardFilter.owner=boardFilter.band='';paintBoard();$('boardOwner').focus({preventScroll:true})});
  for(const el of live.querySelectorAll('[data-roster]'))el.onclick=()=>{
    boardFilter.roster=el.dataset.roster;
    boardFilter.band='';
    paintBoard();
    live.querySelector('[data-roster][aria-pressed=true]').focus({preventScroll:true});
  };
  for(const el of live.querySelectorAll('.boardStats [data-scope],.analyticsStages [data-scope],.bench[data-scope],[data-band],.ownerRow [data-step]'))el.onclick=()=>{
    const cell=el.closest('.ownerRow');
    if(cell){
      boardFilter.owner=cell.dataset.owner||null;
      boardFilter.band=el.dataset.step;
    }else{
      const key=el.dataset.scope||el.dataset.band;
      boardFilter.band=key===band?'':key;
    }
    paintBoard();
    const list=$('rankChart');
    list.tabIndex=-1;
    list.focus({preventScroll:true});
    if(cell||innerWidth<=780)list.closest('.panel').scrollIntoView({block:'start'});
  };
  for(const el of live.querySelectorAll('.rankLine'))el.onclick=async()=>{
    await openHR('employees',el.dataset.employee,true);
    if(innerWidth<=910)$('archive')?.scrollIntoView({block:'start'});
  };
}

// Keep the observed amount and the capped Frappe goal progress separate.
function targetPlot(x,key){
  if(x.invalid)return '<small class="invalidMetric">目标或实绩无效，暂不计分。</small>';
  if(x.raw==null)return '<small>'+(x.progress!=null?'仅有封顶后的计分进度，无法还原实际达成率。':x.target==null?'暂无有效目标。':'实绩尚未录入。')+'</small>';
  const scale=Math.max(120,x.raw*1.06), limit=10000/scale;
  const fill=Math.min(limit,x.raw*100/scale), excess=Math.max(0,x.raw*100/scale-limit);
  const bar=(y,width,cls,start=0)=>'<rect class="'+cls+'" x="'+start+'%" y="'+y+'" width="'+width+'%" height="8" rx="3"/>';
  return '<span class="targetVisual"><svg width="100%" height="40" aria-hidden="true">'+
    bar(7,100,'rail')+bar(25,100,'rail')+bar(7,fill,key)+
    (excess?bar(7,excess,'over',limit):'')+(x.progress==null?'':bar(25,x.progress*100/scale,'credit'))+
    '<line x1="'+limit+'%" x2="'+limit+'%" y1="2" y2="38"/></svg></span>'+
    '<small>上排实绩 · 下排计分 · 竖线为目标 100%'+(excess?' · 超额 '+metricAmount(x.actual-x.target):'')+'</small>';
}
function metricCard(r,key){
  const x=measurement(r,key);
  return '<button type="button" class="metricCard" data-metric="'+key+'">'+
    '<span class="metricHead"><b>'+(key==='sales'?'销售':'回款')+'</b><span>查看依据 ›</span></span>'+
    '<span class="metricCells"><span>目标<b>'+metricAmount(x.target)+'</b></span><span>实绩<b>'+metricAmount(x.actual)+'</b></span>'+
    '<span>实际达成<b>'+metricPercent(x.raw)+'</b></span><span>计分进度<b>'+metricPercent(x.progress)+'</b></span></span>'+
    targetPlot(x,key)+'</button>';
}
function monthComparison(p,m){
  const previous=analyticsMonths[analyticsMonths.indexOf(m)-1];
  if(!previous||!visibleDuring(p,previous)||!visibleDuring(p,m))return {reason:'暂无可比上月'};
  const old=reviewAt(p,previous), now=reviewAt(p,m);
  if(measureNumber(now?.score)==null)return {reason:'本月暂无有效得分'};
  const reason=comparisonLimit(old,now);
  if(reason)return {reason};
  return {previous,old,delta:Number(metricFixed(Number(now.score)-Number(old.score)))};
}
function monthlyTrend(p,m){
  const months=analyticsMonths.filter(t=>t<=m&&visibleDuring(p,t)).map(t=>{
    const r=reviewAt(p,t), score=measureNumber(r?.score);
    const invalid=score>100||measurement(r,'sales').invalid||measurement(r,'pay').invalid;
    return {m:t,score:invalid?null:score,stage:r?.disputed?'反馈待核实':stageName(r?.stage)};
  });
  const {delta,reason}=monthComparison(p,m);
  const text=reason||(delta===0?'与上月持平':(delta>0?'较上月上升 ':'较上月下降 ')+metricFixed(Math.abs(delta))+' 分');
  return '<div class="pvTrend"><span>月度变化</span><b>'+text+'</b></div><div class="trendRows">'+months.map(x=>{
    const label=x.m;
    if(x.score==null)return '<div class="trendRow"><span>'+label+'</span><span class="dim">暂无分数</span><span>—</span></div>';
    return '<button type="button" class="trendRow" title="'+x.stage+'" data-metric="score" data-period="'+x.m+'"><span>'+label+'</span><progress max="100" value="'+x.score+'"></progress><b>'+metricFixed(x.score)+' ›</b></button>';
  }).join('')+'</div>';
}
function personInsights(p,m){
  if(!analyticsRole()||!visibleDuring(p,m))return '';
  const all=boardRows(m), own=all.find(x=>x.p.employee===p.employee);
  if(!own)return '';
  const r=reviewAt(own.p,m);
  const subset=boardFilter.month===m&&analyticsScope([own]).length;
  const loaded=hasRoster(m);
  const mode=!loaded||(subset&&boardFilter.roster==='all')?'all':
    own.eligible===true?'auto':own.eligible===false?'outside':'all';
  const rows=rosterRows(subset?analyticsScope(all):all,mode,loaded).filter(x=>x.score!=null&&
    (!r||evaluationBasis(reviewAt(x.p,m))===evaluationBasis(r)));
  const area=subset?[boardFilter.department,boardFilter.owner??'考核人待核实'].filter(Boolean).join(' · '):'';
  const scope=(area||'当前可见范围')+' · '+(loaded?rosterNames[mode]:'在职样本')+(r?' · 同方案':'');
  const title='<div class="pvTop"><b>个人对比</b><span>'+esc(m)+' · '+stageName(own.stage)+'</span></div>';
  const lines=[['score','得分',''],['sales','销售','%'],['pay','回款','%']].map(([key,label,unit])=>{
    const group=rows.filter(x=>x[key]!=null);
    const mine=own[key], mean=boardAverage(group,key);
    if(mine==null||mean==null)return null;
    const bars='<svg viewBox="0 0 100 14" preserveAspectRatio="none" aria-hidden="true">'+
      '<rect width="100" height="5" rx="1.5"/><rect y="9" width="100" height="5" rx="1.5"/>'+
      '<rect class="pvOwn" width="'+mine+'" height="5" rx="1.5"/>'+
      '<rect class="pvAvg" y="9" width="'+mean+'" height="5" rx="1.5"/></svg>';
    return {key,label,n:group.length,delta:Number(metricFixed(mine-mean)),html:'<button type="button" class="pvItem" data-metric="'+key+'"><span>'+label+'</span>'+bars+
      '<b>'+metricFixed(mine)+unit+'</b><span>'+metricFixed(mean)+unit+'</span></button>'};
  }).filter(Boolean);
  let compare='<p>本月尚无有效个人分数，暂不参与均值计算。</p><small>'+esc(scope)+' · 有效得分 '+rows.length+' 人</small>';
  if(lines.length){
    const counts=lines.map(l=>l.label+' '+l.n+' 人').join(' · ');
    const delta=lines.find(l=>l.key==='score')?.delta;
    const gap=rows.length===1?'仅本人有分，暂无其他员工可比。':!delta?'个人得分与均值持平。':
      '个人得分'+(delta>0?'高于':'低于')+'均值 '+metricFixed(Math.abs(delta))+' 分。';
    compare='<div class="pvItem pvLegend"><span>0–100 · 点击查依据</span><span class="pvMe">本人</span><span class="pvMean">月均</span></div>'+
      lines.map(x=>x.html).join('')+'<p>'+gap+'</p><small>'+esc(scope)+' · 有效人数含本人<br>'+counts+(r?.kind==='external'?'。仅对比同名岗位方案。':'。销售和回款按计分进度对比。')+'</small>';
  }
  return '<section class="analyticsPerson" data-person-id="'+esc(p.employee)+'" data-month="'+esc(m)+'">'+
    '<section class="personalViz" aria-label="个人月度绩效对比">'+title+compare+monthlyTrend(own.p,m)+'</section>'+
    (r?.kind==='external'?'<button type="button" class="link metricAudit" data-metric="score">查看岗位原表依据及复核记录 ›</button>':r?'<div class="metricCards">'+metricCard(r,'sales')+metricCard(r,'pay')+'</div>'+
      '<button type="button" class="link metricAudit" data-metric="score">查看计分规则、版本和复核记录 ›</button>':'')+'</section>';
}
function metricDetail(p,m,metric){
  if(!analyticsRole()||!Object.hasOwn(metricNames,metric)||!analyticsMonths.includes(m))return;
  const current=flowState.people.find(x=>x.employee===p?.employee);
  if(!current||!visibleDuring(current,m))return;
  const r=reviewAt(current,m);
  if(!r)return;
  const ledger=current.sheetHistory?.find(s=>s.appraisal&&s.appraisal===r.appraisal);
  const uploaded=(ledger?.versions||[]).filter(v=>v.month===m);
  const last=r.batch && uploaded.at(-1)?.batch===r.batch ? uploaded.at(-1) : null;
  // A previous sign-off or import is evidence of a past decision only.
  const pastSheet=uploaded.filter(v=>v!==last);
  const history=(r.history||[]).filter(v=>!v.month||v.month===m);
  const timeline=[...pastSheet,...history].sort((a,b)=>String(a.updated||a.at||'').localeCompare(String(b.updated||b.at||'')));
  timeline.push(r);
  const sourceFor=v=>v.source||(v.salesRow?'月度经营第 '+v.salesRow+' 行 · 人员映射第 '+v.peopleRow+' 行':'');
  const details=r.kind==='external'?'':(metric==='score'?['sales','pay']:[metric]).map(k=>{
    const x=measurement(r,k),w=k==='sales'?70:30;
    return '<div class="metricProof"><h3>'+(k==='sales'?'销售':'回款')+' · '+w+'%</h3>'+
      pair('目标 / 实绩',metricAmount(x.target)+' / '+metricAmount(x.actual))+
      pair('实际达成 / 计分',metricPercent(x.raw)+' / '+metricPercent(x.progress))+
      targetPlot(x,k)+pair('加权参考分',x.progress==null?'—':metricFixed(x.progress*w/100)+' 分')+'</div>';
  }).join('');
  const vText=v=>v!=null&&v>0?'第 '+v+' 版':'版本未记录';
  const records=timeline.slice().reverse().map((v,index)=>{
    const status=v.stage?stageName(v.stage):'表格同步';
    const score=measureNumber(v.score);
    const a=measureNumber(v.salesActual??v.values?.[1]), b=measureNumber(v.payActual??v.values?.[3]);
    return '<article class="metricVersion">'+pair(esc(vText(v.version))+' · '+status,score==null?'尚未出分':metricFixed(score)+' 分')+
      '<small>'+esc([v.updated||v.at,v.actor,index>0?'历史记录':'本期记录'].filter(Boolean).join(' · '))+'</small>'+
      (a==null&&b==null?'':pair('销售 / 回款实绩',metricAmount(a)+' / '+metricAmount(b)))+
      (sourceFor(v)?pair('依据',sourceFor(v)):'')+
      (v.reviewer||v.by?pair('复核人',[v.reviewer||v.by,v.reviewedAt||v.at].filter(Boolean).join(' · ')):'')+
      (v.note?pair('复核意见',v.note):'')+'</article>';
  }).join('');
  const publications=(r.releases||[]).filter(v=>v.month===m).slice().reverse().map(v=>
    '<article class="metricVersion">'+pair(esc(vText(v.version))+' · 已发布',metricFixed(measureNumber(v.score))+' 分')+
    '<small>'+esc([v.at,v.by,v.rule].filter(Boolean).join(' · '))+'</small></article>').join('');
  const warning=['draft','scored'].includes(r.stage)&&timeline.some(v=>v.stage==='reviewed')?'<p class="metricWarn">实绩已更正，原复核只供追溯，本版须重新复核。</p>':'';
  dialog(metricNames[metric]+'依据','<section id="metricEvidence"><p class="metricWho">'+esc(current.name)+' · '+esc(current.number)+' · '+m+'</p>'+
    '<div class="metricFacts">'+pair('状态 / 得分',stageName(r.stage)+' · '+metricFixed(measureNumber(r.score)))+
    (last?.referenceScore!=null?pair('原表得分 · G'+last.salesRow,last.referenceScore+' 分 · 差额 '+last.scoreDelta+' 分'):'')+
    pair('当期考核人',r.owner||ownerAt(current,m)||'待核实')+pair('考评单号',r.appraisal||'暂无考评单')+
    pair('数据来源',sourceFor(r)||sourceFor(last||{})||'未附原始记录')+
    pair('批次 / 版本',[r.batch||last?.batch,vText(r.version??last?.version)].filter(Boolean).join(' · '))+
    pair('演示方案',r.rule||last?.rule||'销售 70% · 回款 30% · 原版本未记录')+
    pair('方案生效',r.effective||'生效日未记录')+
    (r.publishedAt?pair('本版发布时间',r.publishedAt):'')+'</div>'+
    (r.kind==='external'?'<p class="metricRule">按原岗位百分制考评表登记，不推算销售或回款进度。</p>':'<p class="metricRule">实绩 ÷ 目标为实际达成率，计分进度最高 100%。按销售 70%、回款 30% 加权，最终分取已保存的考评结果。</p>')+
    details+warning+'<h3>版本与复核记录</h3>'+records+(publications?'<h3>历史发布记录</h3>'+publications:'')+'</section>');
}
document.addEventListener('click',event=>{
  const button=event.target.closest('.analyticsPerson button[data-metric]');
  if(!button)return;
  const base=button.closest('.analyticsPerson').dataset;
  const p=flowState.people.find(x=>x.employee===base.personId);
  if(p)metricDetail(p,button.dataset.period||base.month,button.dataset.metric);
});

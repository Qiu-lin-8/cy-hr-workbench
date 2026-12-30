'use strict';
const $=id=>document.getElementById(id);
const paths={
  people:'M15 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2 M12 7a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0 M16 4a3.5 3.5 0 0 1 0 6.5 M18 15q4 1 4 5',
  flag:'M10 4a2.3 2.3 0 0 1 4 0l8 14a2 2 0 0 1-2 3H4a2 2 0 0 1-2-3z M12 9v4m0 3v.3',
  todo:'M22 12a10 10 0 1 0-20 0 10 10 0 0 0 20 0 M12 6v6l4 2',
  done:'M22 12a10 10 0 1 0-20 0 10 10 0 0 0 20 0 M7.5 12l3 3 6-6',
  save:'M12 3v12m-5-5 5 5 5-5 M4 15v5h16v-5',
  load:'M12 15V3M7 8l5-5 5 5M4 15v5h16v-5',
  glass:'M18 10a7.5 7.5 0 1 0-15 0 7.5 7.5 0 0 0 15 0m-2 6 5 5',
  next:'M9 6l6 6-6 6',tick:'M5 12l4 4L19 6',date:'M4 5h16v16H4z M4 10h16M8 3v4M16 3v4'
};
const svg=(id,size=18)=>'<svg width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+paths[id]+'"/></svg>';
for(const id of ['load','save','glass'])$(id).insertAdjacentHTML('afterbegin',svg(id));
const esc=t=>String(t??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&#39;");
const labels={all:'全部',flag:'待核查',todo:'待复核',done:'已复核'};
const type=r=>r.issues.length?'flag':r.reviewed?'done':'todo';
const badge=r=>'<span class="badge '+type(r)+'">'+labels[type(r)]+'</span>';
const pair=(a,b)=>'<div class="row"><span class="dim">'+a+'</span><b>'+esc(b)+'</b></div>';
const staff=r=>'<div class="staff"><span class="avatar a'+r.key%4+'">'+esc(r.name.slice(0,1)||'?')+'</span><div><b>'+esc(r.name||'未匹配')+'</b><small>'+esc(r.emp||r.code||'无工号')+'</small></div></div>';
const money=v=>v===''?'缺失':Number.isFinite(Number(v))?Number(v).toLocaleString('zh-CN',{maximumFractionDigits:2}):esc(v);
let data,selected=0,filter='all',busy=false,timeout;
function toast(s){
  $('toast').hidden=false;$('toast').textContent=s;
  clearTimeout(timeout);timeout=setTimeout(()=>$('toast').hidden=true,3600);
}
async function request(path,body='',message=''){
  if(busy)return;
  busy=true;
  try{
    const result=await fetch('/'+path,{method:'POST',headers:{'X-HR-Demo':'1','X-Batch':data?.batch||''},body});
    if(!result.ok)throw Error((await result.json()).message);
    if(path==='export'){
      const url=URL.createObjectURL(await result.blob());
      const a=document.createElement('a');a.href=url;a.download='销售绩效复核_'+data.month+'.xlsx';a.click();
      setTimeout(()=>URL.revokeObjectURL(url),3000);
    }else{
      data=await result.json();
      if(['demo','import','fixed'].includes(path)){filter='all';$('search').value='';selected=0}
      if(path==='weight'&&filter==='done')filter='all';
      render();
    }
    if(path==='sync'){
      const rec=data.rows[Number(body)].receipt;
      toast(rec.changed?'草稿已更新，后台回读 '+rec.score+' 分':'与后台草稿一致，未重复写入');
    } else if(message)toast(message);
  }catch(e){toast(e.message==='Failed to fetch'?'本地服务未启动，请重新打开启动文件。':e.message)}
  finally{busy=false}
}
function setFilter(id){filter=id;selected=-1;$('search').value='';render()}
function render(){
  if(!data)return;
  $('batch').innerHTML=svg('date',16)+' '+esc(data.month.split('-').join(' 年 '))+' 月　/　'+esc(data.origin);
  $('metrics').innerHTML=['all','flag','todo','done'].map(id=>{
    const n=id==='all'?data.people:data.rows.filter(r=>type(r)===id).length;
    return '<button class="tile" data-filter="'+id+'"><span><small>'+(id==='all'?'考核员工 · 人':labels[id]+' · 条')+'</small><b>'+n+'</b></span><span class="icon '+id+'">'+svg(id==='all'?'people':id,22)+'</span></button>';
  }).join('');
  $('tabs').innerHTML=Object.entries(labels).map(([id,v])=>'<button data-filter="'+id+'" class="'+(filter===id?'on':'')+'">'+v+'</button>').join('');
  document.querySelectorAll('[data-filter]').forEach(b=>b.onclick=()=>setFilter(b.dataset.filter));
  const term=$('search').value.trim().toLowerCase();
  const rows=data.rows.filter(r=>(filter==='all'||type(r)===filter)&&[r.name,r.code,r.emp,r.owner].some(x=>x.toLowerCase().includes(term)));
  if(!rows.some(r=>r.key===selected))selected=rows[0]?.key??-1;
  $('rows').innerHTML=rows.map(r=>'<tr tabindex="0" data-key="'+r.key+'" class="'+(selected===r.key?'chosen':'')+'"><td>'+staff(r)+'</td><td>'+esc(r.code||'—')+'</td><td>'+esc(r.owner||'—')+'</td><td>'+(r.score??'—')+'</td><td>'+badge(r)+'</td><td>'+svg('next',16)+'</td></tr>').join('')||'<tr><td colspan="6" class="empty">没有符合条件的记录</td></tr>';
  document.querySelectorAll('tr[data-key]').forEach(tr=>{
    tr.onclick=()=>{selected=Number(tr.dataset.key);render();if(innerWidth<991)$('detail').scrollIntoView({block:'start'})};
    tr.onkeydown=e=>{if(e.key==='Enter')tr.click()};
  });
  $('foot').textContent='显示 '+rows.length+' / '+data.rows.length+' 条　·　'+data.people+' 人，'+data.sales+' 条经营记录。未匹配的编号单独列出。';
  detail(data.rows[selected]);
}
function metric(r,i){
  const [a,b]=r.values.slice(i*2,i*2+2);
  const rate=r.rates[i];
  return '<div class="lineitem"><div class="row"><b>'+(i?'回款':'销售')+'达成</b><b>'+(rate?rate+'%':'—')+'</b></div>'+
  (rate?'<progress class="track '+(i?'blue':'')+'" max="100" value="'+Math.min(100,+rate)+'"></progress>':'')+
  '<div class="row dim"><span>实际 '+money(b)+' / 目标 '+money(a)+'</span><span>'+(rate?r.points[i]+' 分':'暂不计分')+'</span></div></div>';
}
function detail(r){
  if(!r){$('detail').innerHTML='<p class="empty">请选择一条记录查看明细</p>';return}
  const issue=!!r.issues.length;
  const formula='<button class="link" id="adjust">销售 '+data.weight+'% · 回款 '+(100-data.weight)+'%　›</button>';
  const hint=r.issues.includes('编号未匹配人员')?'在人员映射中核对该业务员编号。即便姓名相同也不会自动合并。':
    r.issues.includes('缺经营记录')?'核对当月导出的业务员编号，确认是否漏行或录错编号。':
    r.issues.includes('经营记录重复')?'请确认哪些是汇总行，依据业务口径保留一行月度数据。':'请按下方源行核对原表，补齐或修正后重新导入。';
  $('detail').innerHTML='<div class="row">'+staff(r)+badge(r)+'</div><div class="hr"></div>'+
    (issue?'<div class="alert"><b>'+esc(r.issues.join('、'))+'</b></div><p class="explain">'+hint+'</p>':
    '<div class="row"><div><small>月度试算分</small><div class="score"><strong>'+r.score+'</strong><small>/ 100</small></div></div>'+formula+'</div>')+
    (r.salesRows.length===1?metric(r,0)+metric(r,1):'')+
    '<div class="evidence">'+pair('业务员编号',r.code||'缺失')+pair('考核人',r.owner||'未确定')+pair('人员映射',r.peopleRow?'第 '+r.peopleRow+' 行':'无匹配')+
    pair('月度经营',r.salesRows.length?'第 '+r.salesRows.join('、')+' 行':'无匹配')+'</div>'+
    (issue?'<button class="wide" id="fix">重新导入核对</button>':(r.reviewed?'<div class="info done">'+svg('done')+'本地已复核</div>':'<button class="primary wide" id="confirm">'+svg('tick')+'标记已复核</button>'));
  if($('confirm'))$('confirm').onclick=()=>request('review',JSON.stringify(r.key),'已记录本次复核，可导出留存');
  if(!issue&&r.reviewed){
    const info=$('detail').querySelector('.info');
    if(r.receipt){
      info.innerHTML=svg('done')+'已核对后台草稿 · '+esc(r.receipt.score)+' 分';
      $('detail').insertAdjacentHTML('beforeend','<button id="readSaved" class="wide primary push">查看员工档案</button>');
      $('readSaved').onclick=()=>openHR('employees',r.emp);
    }else if(data.weight===70&&['2026-11','2026-12'].includes(data.month)){
      if(data.month==='2026-11'){
        $('detail').insertAdjacentHTML('beforeend','<button id="sendDraft" class="wide primary push">同步考评草稿</button>');
        $('sendDraft').onclick=()=>confirmSync(r);
      }
      if(data.origin==='本地导入'){
        $('detail').insertAdjacentHTML('beforeend','<button id="openMonthly" class="wide push">按工号打开月考</button>');
        $('openMonthly').onclick=()=>openFromSheet(r);
      }
    }else $('detail').insertAdjacentHTML('beforeend','<p class="explain">本月或权重与演示方案不符，仅供本地试算。</p>');
  }
  if($('adjust'))$('adjust').onclick=rules;
  if($('fix'))$('fix').onclick=loadDialog;
}
function dialog(title,html){
  $('dtitle').textContent=title;$('body').innerHTML=html;
  if(!$('dialog').open)$('dialog').showModal();
}
function loadDialog(){
  dialog('导入月度数据','<p class="explain">使用一份 Excel，包含「人员映射」和「月度经营」两张表。每人每月一行，编号保留文本格式。仅限虚构或经授权脱敏的数据。</p>'+
    '<div class="evidence"><div class="row"><a href="/sample.xlsx" download="销售月考_虚构样例.xlsx">下载含异常样例</a><a href="/fixed.xlsx" download="销售月考_修正样例.xlsx">下载修正样例</a></div></div>'+
    '<button id="pick" class="wide primary">选择本地 .xlsx 文件</button><p class="explain">每表最多 1,000 行，文件上限 2 MB。成功导入会重置权重和复核状态。刷新前请导出。</p>'+
    '<div class="hr"></div><h3>快速体验</h3><p class="explain">修正样例已补齐回款，并将误填的 S-360 更正为 S-306。两份数据均为虚构。</p>'+
    '<div class="actions"><button id="reset">恢复初始样例</button><button id="fixed">载入修正样例</button></div>');
  $('pick').onclick=()=>$('file').click();
  $('reset').onclick=()=>{$('dialog').close();request('demo','','已恢复虚构样例')};
  $('fixed').onclick=()=>{$('dialog').close();request('fixed','','已载入修正样例，请重新复核')};
}
function rules(){
  if(!data)return;
  dialog('试算规则 · 示例 v1','<p class="explain">仅用于验证计算与复核流程，实际考核方案待确认。</p><div class="evidence"><div class="row"><b id="salesW"></b><b id="payW"></b></div>'+
    '<input aria-label="销售权重" type="range" min="1" max="99" id="range" value="'+data.weight+'"><div class="dim">单项得分 = min（实际 ÷ 目标，100%）× 权重分<br>两项相加后四舍五入至 2 位，展示值可能有尾差。</div></div>'+
    '<p class="explain">不匹配、缺数、重复、负数和零目标均暂停计分。修改权重会重置本批次已复核状态。</p><button id="apply" class="primary wide">按新权重重新试算</button>');
  const v=$('range');v.oninput=()=>{$('salesW').textContent='销售 '+v.value+'%';$('payW').textContent='回款 '+(100-v.value)+'%'};
  v.oninput();
  $('apply').onclick=()=>{$('dialog').close();if(+v.value!==data.weight)request('weight',v.value,'已按新权重重算，原复核状态已重置')};
}
$('home').onclick=()=>{openHR('home');setFilter('all')};
$('employees').onclick=()=>openHR('employees');
$('hiring').onclick=()=>openHR('hiring');
$('close').onclick=()=>$('dialog').close();
$('search').oninput=render;
$('rules').onclick=rules;
$('load').onclick=loadDialog;
$('save').onclick=()=>request('export');
$('file').onchange=e=>{
  const f=e.target.files[0];e.target.value='';if(!f)return;
  $('dialog').close();
  if(!f.name.toLowerCase().endsWith('.xlsx')||f.size>2097152)return toast('请选择不超过 2 MB 的 xlsx 文件');
  request('import',f,'已导入。请检查匹配与试算结果。');
};
$('sources').onclick=()=>dialog('数据来源','<h3>本地 Excel · '+esc(data?.origin||'等待载入')+'</h3><p class="explain">按业务员编号与工号关联。本批数据仅在本机服务内存中处理，重启服务后清空。</p>'+
  '<h3>本机人事后台 · Frappe HR</h3><p class="explain">候选人、员工档案、考评和复核记录保存在本机。在月考表单中可带入已复核的月报，确认后保存。直接同步仅限原六人的 2026 年 11 月草稿。单机共用一个人事测试账号。</p><h3>钉钉 · 页面未接入</h3><p class="explain">可通过独立只读工具验证测试部门的人员标识。此页没有免登、通讯录同步或审批权限。</p>'+
  '<h3>T+ · 未接入</h3><p class="explain">暂以标准表格导入。实际导出粒度、回款口径和接口授权待核实。</p><h3>异常提示 · 本地规则</h3><p class="explain">无外部 AI 调用。表格复核状态仅在本批次内有效。同步后会保存目标和考评草稿，不触发正式审批。</p>');
function confirmSync(r){
  if(busy)return;
  const current=data.batch;
  dialog('同步考评草稿','<p class="explain">将这位员工的销售和回款进度及来源说明更新至本机人事后台，并按销售 70%、回款 30% 重算。只更新演示草稿。</p><div class="evidence">'+
    pair('员工',r.name+' · '+r.emp)+pair('月份',data.month)+pair('销售进度',Math.min(100,+r.rates[0])+'%')+
    pair('回款进度',Math.min(100,+r.rates[1])+'%')+pair('应得分数',r.score)+'</div>'+
    '<p class="explain">会覆盖该员工本月两项目标的旧值及说明，不发布结果，不发送消息。</p><button id="acceptSync" class="wide primary">确认同步并核对</button>');
  $('acceptSync').onclick=async()=>{
    $('dialog').close();
    if(current!==data.batch||busy)return toast('批次已变更，请重新复核');
    const b=$('sendDraft');b.disabled=true;b.textContent='核对后台结果…';
    await request('sync',JSON.stringify(r.key));
    if(b.isConnected){b.disabled=false;b.textContent='同步考评草稿'}
  };
}

request('demo');

function personInsights(p,m){
  const rows=boardRows(m).filter(r=>Number.isFinite(r.score));
  const own=rows.find(r=>r.p.employee===p.employee);
  const title='<div class="pvTop"><b>个人对比</b><span>'+esc(m)+' · 考评草稿</span></div>';
  const wrap=html=>'<section class="personalViz" aria-label="个人月度绩效对比">'+title+html+'</section>';
  if(!own)return wrap('<p>本月尚无个人分数，暂不参与均值计算。</p>');

  const fixed=v=>v.toFixed(2);
  const capped=v=>Math.min(100,Math.max(0,v));
  const lines=[['score','得分',''],['sales','销售','%'],['pay','回款','%']].map(([key,label,unit])=>{
    const group=rows.map(r=>r[key]).filter(Number.isFinite).map(capped);
    if(!group.length||!Number.isFinite(own[key]))return null;
    const mine=capped(own[key]), mean=group.reduce((a,b)=>a+b,0)/group.length;
    const delta=Number(fixed(mine-mean));
    const bars='<svg viewBox="0 0 100 14" preserveAspectRatio="none" aria-hidden="true">'+
      '<rect width="100" height="5" rx="1.5"/><rect y="9" width="100" height="5" rx="1.5"/>'+
      '<rect class="pvOwn" width="'+mine+'" height="5" rx="1.5"/>'+
      '<rect class="pvAvg" y="9" width="'+mean+'" height="5" rx="1.5"/></svg>';
    return {key,label,delta,n:group.length,html:'<div class="pvItem"><span>'+label+'</span>'+bars+
      '<b>'+fixed(mine)+unit+'</b><span>'+fixed(mean)+unit+'</span></div>'};
  }).filter(Boolean);
  const metrics=lines.filter(item=>item.key!=='score').sort((a,b)=>Math.abs(b.delta)-Math.abs(a.delta));
  let hint='';
  if(rows.length===1)hint='本月仅本人有分，暂无其他员工可对比。';
  else if(metrics.length===2&&metrics.every(x=>x.n===rows.length)){
    const [a,b]=metrics;
    if(!a.delta)hint='销售与回款均达到当月平均水平。';
    else if(Math.abs(a.delta)===Math.abs(b.delta))hint='两项与均值的差距均为 '+fixed(Math.abs(a.delta))+' 个百分点。';
    else hint=a.label+'差距较大，'+(a.delta>0?'高于':'低于')+'均值 '+fixed(Math.abs(a.delta))+' 个百分点。';
  }else hint='部分进度缺失，各项仅统计有记录的员工。';

  // Use the current score for each calendar month. Corrections in a month are never separate observations.
  const months=['2026-11','2026-12'].map(t=>t===m?own:boardRows(t).find(r=>r.p.employee===p.employee));
  let trend='';
  if(months.every(r=>Number.isFinite(r?.score))){
    const [nov,dec]=months.map(r=>r.score), change=Number(fixed(dec-nov));
    trend='<div class="pvTrend">11 月 '+fixed(nov)+' → 12 月 '+fixed(dec)+
      '<b>'+(change===0?'持平':(change>0?'上升 ':'下降 ')+fixed(Math.abs(change))+' 分')+'</b></div>';
  }
  return wrap('<div class="pvItem pvLegend"><span>0–100</span><span class="pvMe">本人</span><span class="pvMean">月均</span></div>'+
    lines.map(x=>x.html).join('')+'<p>'+hint+'</p>'+trend+
    '<small>全员月均含本人，共 '+rows.length+' 人有分。销售、回款计分进度各封顶 100%。</small>');
}

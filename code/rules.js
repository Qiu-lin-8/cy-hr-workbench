'use strict';
// Plan selection, trial scoring and manual entry all feed the same reviewed employee record.
(()=>{
  const sales='销售代表（演示）';
  const perRole=role=>(flowState.roleRules||[]).filter(r=>r.role===role);
  const active=(role,m)=>perRole(role).find(r=>r.month<=m);
  const job=(p,m)=>positionRecordAt(p,m)?.transferred?positionAt(p,m):p.role;
  const jobs=()=>[...new Set([...flowState.people.map(p=>job(p,roleView.month)),
    ...flowState.people.flatMap(p=>p.positions.map(x=>x.role)),
    ...(flowState.staffing?.plans||[]).map(s=>s.role),
    ...(flowState.roleRules||[]).map(x=>x.role)])].filter(r=>r&&r!==sales);
  const eligible=(p,m)=>visibleDuring(p,m)&&!(p.legacy&&m==='2026-11')&&usesOriginalForm(p,m);
  const selector=(id,label,options,value)=>`<label>${label}<select id="${id}" name="${id}">${options.map(t=>
    `<option value="${esc(t)}"${t===value?' selected':''}>${esc(t)}</option>`).join('')}</select></label>`;
  const percent=n=>Number(n)+'%';
  const cents=x=>/^\d{1,3}(?:\.\d{1,2})?$/.test(x)?Math.round(Number(x)*100):NaN;
  const summary=r=>`<b>${esc(r.title)} · v${r.version}</b><small>${r.month} 起 · ${esc(r.reference)}</small>`+
    `<div class="rrWeights">${r.criteria.map(x=>`<span>${esc(x.label)}　<b>${percent(x.weight)}</b></span>`).join('')}</div>`;
  function open(title,markup){
    dialog(title,`<div class="rrPane opForm">${markup}</div>`);
    $('dialog').scrollTop=0;
    $('dialog').oncancel=e=>{if(sending)e.preventDefault()};
  }
  function save(payload,label,done){
    const form=$('rrForm');
    form.onsubmit=async e=>{
      e.preventDefault();
      if(sending||switching||roleView.role!=='hr')return;
      const error=$('rrError'),fieldset=$('rrFields');
      try{
        const body=payload(Object.fromEntries(new FormData(form)));
        error.textContent='';
        sending=fieldset.disabled=$('close').disabled=true;
        const updated=await flowApi(body);
        flowState=updated;
        $('dialog').close();
        if(viewId==='desk'||viewId==='inbox')paintDesk();
        else listView();
        if(done)done();
        else toast(label);
      }catch(ex){error.textContent=ex.message==='Failed to fetch'?'保存未确认，请刷新核对后再试。':ex.message}
      finally{sending=fieldset.disabled=$('close').disabled=false}
    };
  }
  const submit=label=>`<p role="alert" id="rrError"></p><button class="primary wide" id="rrSave" type="submit">${label}</button>`;
  function library(role=jobs()[0],month=roleView.month,person){
    if(!role)return open('岗位方案','<p>目前没有可配置的非销售岗位，请先核实岗位编制。</p>');
    const plan=active(role,month),versions=perRole(role);
    const people=flowState.people.filter(p=>job(p,month)===role&&eligible(p,month));
    if(person)people.sort((a,b)=>Number(b===person)-Number(a===person));
    open('岗位方案',`<div class="rrPair">${selector('rrRole','适用岗位',jobs(),role)}${selector('rrMonth','考核月',analyticsMonths,month)}</div>
      ${plan?`<div class="rrBanner">${summary(plan)}</div>`:'<p class="rrBanner">当月暂无适用方案，可新建或切换月份查看。</p>'}
      <div class="rrTools">${btn('rrCreate',plan?'新建版本':'新建方案','primary')}<small>按岗位名匹配，同名岗位跨部门共用。</small></div>
      <h3>当月在岗 · ${people.length} 人</h3>
      ${people.map((p,i)=>{
        const r=reviewAt(p,month);
        const status=r?`${esc(r.score)} 分 · ${esc(phases[r.stage]||r.stage)}`:'暂未录入';
        return `<div class="rrPerson"><div><b>${esc(p.name)} · ${esc(p.number)}</b><small>${status}${r&&plan&&r.ruleId!==plan.id?' · 沿用原记录':''}</small></div>
          ${plan?`<button data-rr-person="${i}">${r?'更正试算':'录入试算'}</button>`:''}</div>`;
      }).join('')||'<small>该月无匹配的在岗员工。</small>'}
      ${versions.length?`<details class="rrHistory"><summary>全部版本 · ${versions.length}</summary>${versions.map(r=>`<section>${summary(r)}<small>${r.at} 登记${plan===r?' · 本月适用':''}</small></section>`).join('')}</details>`:''}
      <small>当月选用生效月最近的方案，同月按最新版本。新版本不自动改写已保存的分数和发布记录。</small>`);
    $('rrRole').onchange=e=>library(e.target.value,month);
    $('rrMonth').onchange=e=>library(role,e.target.value);
    bind('rrCreate',()=>editor(role,month,plan));
    $('body').querySelectorAll('[data-rr-person]').forEach(b=>b.onclick=()=>trial(people[Number(b.dataset.rrPerson)],month,true));
  }
  function editor(role,month,plan){
    const version=perRole(role).length;
    open('新建岗位方案',`<form id="rrForm"><fieldset id="rrFields">
      <div class="rrTools">${btn('rrBack','‹ 返回方案库','link')}<b>${esc(role)} · v${version+1}</b></div>
      ${selector('rrMonth','生效月',analyticsMonths,month)}
      ${opField('方案名称','title',plan?.title||'','text','maxlength="32"')}
      ${opField('方案依据','reference','','text','maxlength="100" placeholder="填写制度名称或审批单号"')}
      <div id="rrRows"></div><div class="rrTools">${btn('rrAdd','＋ 添加指标')}${btn('rrSample','填入虚构示例','link')}</div>
      <output class="rrBanner" id="rrTotal"></output>
      <small>权重合计应为 100%。保存后新增一个版本，仅供后续试算。原考评需手动更正并重新复核。</small>
      ${submit('保存新版本')}</fieldset></form>`);
    const rows=$('rrRows');
    const values=()=>[...rows.children].map(row=>({label:row.querySelector('[name=label]').value.trim(),weight:row.querySelector('[name=weight]').value}));
    function refresh(){
      const list=values(),sum=list.reduce((n,r)=>n+cents(r.weight),0);
      const unique=new Set(list.map(r=>r.label)).size===list.length;
      const ok=sum===10000&&unique&&list.every(r=>r.label&&cents(r.weight)>0);
      $('rrTotal').textContent=(Number.isFinite(sum)?`权重合计 ${(sum/100).toFixed(2)}%`:'请填完整权重')+
        (ok?' · 可用于试算':!unique&&list.every(r=>r.label)?' · 指标名称重复':' · 请核对分项');
      $('rrSave').disabled=!ok;
      $('rrAdd').disabled=list.length>=12;
      rows.querySelectorAll('button').forEach(b=>b.disabled=list.length===1);
    }
    function add(x={}){
      const row=document.createElement('div');
      row.className='rrRow';
      row.innerHTML=opField('指标名称','label',x.label,'text','maxlength="40"')+
        opField('权重 %','weight',x.weight,'number','min="0.01" max="100" step="0.01" inputmode="decimal"')+
        '<button type="button" aria-label="移除指标">×</button>';
      row.querySelector('button').onclick=()=>{row.remove();refresh()};
      rows.append(row);refresh();
    }
    (plan?.criteria||[{},{}]).forEach(add);
    rows.oninput=refresh;
    bind('rrAdd',()=>add());
    bind('rrSample',()=>{
      $('rrForm').elements.title.value='月度服务质量（演示）';
      $('rrForm').elements.reference.value='DEMO-RULE-'+$('rrMonth').value;
      rows.replaceChildren();add({label:'处理准确率',weight:'65'});add({label:'处理及时率',weight:'35'});
    });
    bind('rrBack',()=>library(role,month));
    save(v=>({action:'rule_save',month:v.rrMonth,role,version,title:v.title,reference:v.reference,criteria:values()}),
      '',()=>library(role,$('rrMonth').value));
  }
  function trial(p,m,fromLibrary=false){
    const role=job(p,m),plan=active(role,m),r=reviewAt(p,m);
    if(!plan||!eligible(p,m))return library(role,m,p);
    const same=r?.ruleId===plan.id;
    open('按方案试算',`<form id="rrForm"><fieldset id="rrFields">
      <div class="rrTools">${btn('rrBack','‹ 岗位方案','link')}<b>${esc(p.name)} · ${m}</b></div>
      <div class="rrBanner"><b>${esc(role)} · ${esc(plan.title)} v${plan.version}</b><small>${plan.month} 起 · ${esc(plan.reference)}</small></div>
      ${plan.criteria.map((x,i)=>`<div class="rrScore"><div><b>${esc(x.label)}</b><small>权重 ${percent(x.weight)} <span data-rr-points="${i}"></span></small></div>`+
        opField('百分制得分','points'+i,same?r.criteria[i].score:'','number','min="0" max="100" step="0.01" inputmode="decimal"')+'</div>').join('')}
      <output id="rrTotal" class="rrBanner"></output><small>各项得分乘以权重后相加，最终结果四舍五入至两位小数。分项显示可能有尾差，缺项暂不计分。</small>
      ${r?`<p class="rrCaution">原记录 ${esc(r.rule)} · ${esc(r.score)} 分。更正后保留历史，须重新复核和发布。</p>`:''}
      ${opField('考评表及凭据编号','source','','text','maxlength="120"')}
      ${submit('保存并交复核')}</fieldset></form>`);
    const form=$('rrForm');
    const read=()=>plan.criteria.map((x,i)=>({...x,score:form.elements['points'+i].value}));
    function total(){
      const items=read(),ok=items.every(x=>cents(x.score)<=10000);
      items.forEach((x,i)=>{
        const points=cents(x.score)*cents(x.weight);
        form.querySelector('[data-rr-points="'+i+'"]').textContent=cents(x.score)<=10000?' · 计入 '+(Math.round(points/10000)/100).toFixed(2)+' 分':'';
      });
      const sum=items.reduce((n,row)=>n+cents(row.score)*cents(row.weight),0);
      $('rrTotal').textContent=ok?'加权总分 '+(Math.round(sum/10000)/100).toFixed(2)+' 分':'请逐项填写 0 至 100 分';
      $('rrSave').disabled=!ok;
    }
    total();form.oninput=total;
    bind('rrBack',()=>library(role,m,p));
    save(v=>({action:'weighted_result',month:m,employee:p.employee,ruleId:plan.id,version:r?.version||0,
      source:v.source,criteria:read()}),'已保存岗位试算，等待复核',fromLibrary?()=>library(role,m):null);
  }
  window.roleRuleButtons=(p,m,r)=>{
    const plan=active(job(p,m),m);
    return btn('rrLibrary','岗位方案')+(plan?btn('rrTrial',r?'按方案重算':'按方案录分','primary'):'');
  };
  document.addEventListener('click',e=>{
    const id=e.target.closest('button')?.id;
    if(!['manageRules','rrLibrary','rrTrial','recordResult','criteriaForm'].includes(id)||roleView.role!=='hr'||sending||switching)return;
    if(id==='manageRules')return library();
    const p=flowState.people.find(x=>x.employee===chosen.reviews);
    if(!p||viewId!=='reviews'||!eligible(p,period(p)))return;
    const m=period(p);
    if(id==='rrLibrary')library(job(p,m),m,p);
    else if(id==='rrTrial')trial(p,m);
    else{
      const field=$('body').querySelector('[name=rule]');
      if(field?.value.startsWith('方案库 · ')){
        field.value='';field.placeholder='手工登记请填写原表方案名称与版本';
      }
    }
  });
})();

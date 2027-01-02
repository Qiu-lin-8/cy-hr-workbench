'use strict';

(()=>{
  const phases={unexplained:'差额待核实',stale:'绩效依据待重核',awaiting:'待复核确认',confirmed:'已确认'};
  const moduleData=()=>flowState?.incentives;
  const hr=()=>roleView.role==='hr';
  $('dialog').addEventListener('close',()=>{
    if(!$('dialog').open)$('body').querySelector('#incentiveForm,#incDetail,#payForm')?.remove();
  });
  const fmt=n=>Number(n).toLocaleString('zh-CN',{minimumFractionDigits:2,maximumFractionDigits:2});
  const tag=r=>'<span class="incStatus '+r.stage+'">'+phases[r.stage]+'</span>';
  const unused=d=>d.eligible.filter(x=>!d.rows.some(r=>r.employee===x.employee));
  const basis=r=>'<div class="incBasis">考评第 '+r.reviewVersion+' 版 · '+esc(r.score)+' 分 · '+esc(r.rule)+
    '<small>'+(r.appraisal?esc(r.appraisal)+' · ':'')+esc(r.reviewSource)+(r.reviewedBy?' · '+esc(r.reviewedBy)+' 复核':'')+'</small></div>';

  function proof(r){
    return '<div class="incProof">'+basis(r)+'<p>原表依据　'+esc(r.source)+'</p>'+
      '<dl>'+r.parts.map(x=>'<div><dt>'+esc(x.label)+'</dt><dd>'+fmt(x.amount)+'</dd></div>').join('')+
      [['分项小计',r.subtotal],['原表合计',r.total],['原差额（合计减小计）',r.difference],
       ...(r.adjustment?[['凭证补差',r.adjustment]]:[]),['仍待解释',r.remaining]].map(([label,value])=>
        '<div><dt>'+label+'</dt><dd>'+fmt(value)+'</dd></div>').join('')+'</dl>'+
      (r.voucher?'<p>补充凭证　'+esc(r.voucher)+' · '+esc(r.reason)+'</p>':'')+
      '<small>登记于 '+esc(r.savedAt)+(r.confirmedAt?' · '+esc(r.reviewer)+' 于 '+esc(r.confirmedAt)+' 复核确认':' · 本版未确认')+'</small></div>';
  }
  function rowCard(r,i,d){
    const live=d.eligible.find(x=>x.employee===r.employee&&x.number===r.number);
    return '<article class="incRecord"><div class="incHead"><b>'+esc(r.name)+' · '+esc(r.number)+'</b>'+tag(r)+'</div>'+
      '<p>'+esc(r.source)+' · 考评第 '+r.reviewVersion+' 版</p>'+
      (r.stage==='stale'?'<p class="incWarn">'+esc(r.staleReason||'原考评依据失效，请重新核对。')+'</p>':'')+
      '<p>原表合计 '+fmt(r.total)+' 元　·　仍待解释 '+fmt(r.remaining)+' 元</p>'+
      '<details><summary>核对明细与原凭据 · 元</summary>'+proof(r)+
      [...r.history].reverse().map(old=>'<details><summary>历史记录 · '+esc(old.savedAt)+' · 考评第 '+old.reviewVersion+
          ' 版</summary>'+proof(old)+'</details>').join('')+'</details>'+
      '<div class="incActions">'+(live?'<button type="button" data-inc-edit="'+i+'">'+
        (r.stage==='stale'?'按新版重核':r.stage==='unexplained'?'核实差额':'更正明细')+'</button>':'')+
      (r.stage==='awaiting'?'<button type="button" class="primary" data-inc-check="'+i+'">复核确认</button>':'')+
      (r.stage==='confirmed'&&payroll()?.people?.some(p=>p.employee===r.employee)?
        '<button type="button" data-pay-open="'+esc(r.employee)+'">'+(payById(payroll(),r.employee)?'查看工资核对':'带入工资核对')+'</button>':'')+'</div></article>';
  }

  window.incentivePanel=()=>{
    if(!hr()&&roleView.role!=='boss')return '';
    const d=moduleData();
    if(!d||d.month!==roleView.month)return '<p class="explain">本月激励核对记录尚未载入。</p>';
    const fresh=hr()&&unused(d).length>0;
    const header='<div class="incHead"><div><h3>激励核对</h3><small>'+esc(d.month)+' · 只统计已登记记录，不发薪、不调薪</small></div>'+
      (fresh?'<button type="button" class="primary" id="incentiveNew">登记激励</button>':'')+'</div>';
    const progress='<div class="incCounts"><div><small>待处理</small><b>'+d.pending+'</b></div><div><small>已确认</small><b>'+d.confirmed+'</b></div></div>'+
      (d.pending?'<p class="incTodo">HR 跟进　差额待核实 '+d.unexplained+' 条 · 绩效待重核 '+d.stale+' 条 · 待确认 '+d.awaiting+' 条</p>':
      '<p class="incTodo">'+(d.confirmed?'已登记记录均已核对。':'本月暂无登记，无法判断激励是否齐备。')+'</p>');
    // Keep the management branch independent of every personal field.
    let body='<p class="incNote">管理层仅查看处理进度。凭证和个人明细由 HR 核对。</p>';
    if(hr()){
      body='<p class="incNote">'+(fresh?'可引用已复核或已发布的月考试算奖励，原表合计与凭据仍由经办人填写。':
        d.eligible.length?'当前可关联的月考均已有记录。':'需要本月已复核的个人考评和唯一工号才能登记。')+'</p>'+
        '<div class="incRecords">'+d.rows.map((r,i)=>rowCard(r,i,d)).join('')+'</div>';
    }
    const pay=payroll();
    const download=hr()&&pay?.month===d.month&&(d.rows.length||pay.rows.length||pay.cases.length)?
      '<div class="payExport"><small>含个人金额，仅供授权经办人保存。导出当前页面当月各项最新记录，不含历史版本。</small>'+
      '<button id="payCsv" type="button">下载核对台账 · CSV</button></div>':'';
    return '<section class="incPanel panel">'+header+download+progress+body+payPanel()+'</section>';
  };

  function field(title,name,value='',size=50,required=true,placeholder=''){
    return '<label>'+title+'<input name="'+name+'" maxlength="'+size+'" value="'+esc(value)+'" '+
      (required?'required ':'')+'placeholder="'+esc(placeholder)+'"></label>';
  }
  function part(x={}){
    return '<div class="incPart">'+field('分项名称','label',x.label)+field('金额（元）','amount',x.amount,14)+
      '<button type="button" data-inc-remove aria-label="移除此分项">移除</button></div>';
  }
  const estimatePrefix='奖励试算（演示）·';
  const estimateField='<details id="incEstimate"><summary>按本月考评试算奖励 · 演示</summary>'+
    '<small>演示算法，非客户制度。奖金基数 × 本版得分 ÷ 100，四舍五入至分。仅用于核对，不发薪。</small>'+
    '<label>奖金基数（元）<input id="incBase" inputmode="decimal" maxlength="13" placeholder="请填写正数，最多两位小数"></label>'+
    '<output id="incPreview" aria-live="polite"></output><button type="button" id="incAdopt" disabled>确认带入试算分项</button>'+
    '<small>原表合计和来源须另填。修改试算后再次带入，只更新该项。</small></details>';
  function estimate(base,review){
    const cents=s=>/^\d{1,10}(\.\d{1,2})?$/.test(s)?Math.round(Number(s)*100):null;
    const b=cents(base),pct=cents(String(review.score));
    if(!b||pct===null||pct>10000)return null;
    const amount=Number((BigInt(b)*BigInt(pct)+5000n)/10000n)/100;
    return {label:estimatePrefix+'v'+review.reviewVersion+'·'+(b/100).toFixed(2)+'×'+(pct/100).toFixed(2)+'÷100',amount:amount.toFixed(2)};
  }
  function estimateRow(x){
    if(!x.label.startsWith(estimatePrefix))return part(x);
    return '<div class="incPart incEstimateRow"><b>'+esc(x.label)+'</b><span>'+esc(x.amount)+' 元</span>'+
      '<input type="hidden" name="label" value="'+esc(x.label)+'"><input type="hidden" name="amount" value="'+esc(x.amount)+'">'+
      '<button type="button" data-inc-remove aria-label="移除奖励试算">移除</button></div>';
  }
  function bindSubmit(form,payload,success){
    form.onsubmit=async event=>{
      event.preventDefault();
      const submit=form.querySelector('[type=submit]'),error=form.querySelector('[role=alert]');
      if(submit.disabled||!hr())return;
      submit.disabled=true;error.textContent='';
      try{await saveModule(payload(),success)}
      catch(e){error.textContent=e.message||'保存失败，请重新核对';submit.disabled=false}
    };
  }
  const key=(x,r)=>({employee:x.employee,number:x.number,month:x.month,reviewVersion:x.reviewVersion,
    basis:x.basis,revision:r?.revision||0});
  function editRow(r,employee){
    const d=moduleData();
    const choices=r?d.eligible.filter(x=>x.employee===r.employee&&x.number===r.number):unused(d);
    if(!choices.length)return;
    const option=x=>'<option value="'+esc(x.employee)+'">'+esc(x.number+' · '+x.name)+' · 考评第 '+x.reviewVersion+' 版</option>';
    dialog(r?'核对激励明细':'登记激励','<form id="incentiveForm" autocomplete="off">'+
      '<label>员工 · '+esc(d.month)+'<select id="incentiveEmployee" '+(r||employee?'disabled':'')+'>'+choices.map(option).join('')+'</select></label>'+
      '<div id="incentiveBasis"></div>'+
      (r?'<p class="incWarn">更正后须重新复核，原记录保留。'+(r.stage==='stale'?'原考评第 '+r.reviewVersion+' 版已失效，请按新版核对。':'')+'</p>':
        '<button type="button" id="incentiveDemo">填入虚构分项样例</button>')+
      estimateField+field('原表名称及行号或凭据编号','source',r?.source,120)+
      '<div id="incentiveParts">'+(r?.parts||[{label:''}]).map(estimateRow).join('')+'</div>'+
      '<button id="incentiveAdd" type="button">＋ 增加分项</button>'+
      field('原表合计（元）','total',r?.total,14)+
      '<div id="incentiveBalance" aria-live="polite"></div>'+
      '<details id="incentiveProof" '+(r?.difference&&Number(r.difference)!==0?'open':'')+'><summary>有补充凭证时登记差额</summary>'+
      '<small>保留原表合计。没有凭证时三项留空，先登记待核。</small>'+
      field('凭证补差金额（元，可为负）','adjustment',r?.adjustment,14,false)+
      field('补充凭证编号','voucher',r?.voucher,100,false)+field('差异核实说明','reason',r?.reason,300,false)+'</details>'+
      '<p role="alert"></p><button type="submit" class="primary wide" id="incentiveSave">保存核对记录</button></form>');
    const form=$('incentiveForm'),list=$('incentiveParts'),choice=$('incentiveEmployee');
    const val=name=>form.elements.namedItem(name).value.trim();
    const source=()=>choices[choice.selectedIndex];
    const lines=()=>[...list.children].map(el=>({label:el.querySelector('[name=label]').value.trim(),amount:el.querySelector('[name=amount]').value.trim()}));
    const cents=s=>/^-?[0-9]{1,10}(\.[0-9]{1,2})?$/.test(s)?Math.round(Number(s)*100):null;
    const base=$('incBase'),preview=$('incPreview'),adopt=$('incAdopt');
    function updatePreview(){
      const calc=estimate(base.value.trim(),source());
      const existing=list.querySelector('.incEstimateRow');
      const full=!existing&&list.children.length>=12&&lines().every(x=>x.label||x.amount);
      const unchanged=existing&&calc&&existing.querySelector('[name=label]').value===calc.label&&
        existing.querySelector('[name=amount]').value===calc.amount;
      adopt.disabled=!calc||full||unchanged;
      adopt.textContent=unchanged?'当前分项已带入':existing?'确认更新试算分项':'确认带入试算分项';
      preview.textContent=(calc?calc.label.slice(estimatePrefix.length)+' = '+fmt(calc.amount)+' 元':
        base.value?'请核实奖金基数，最多十位整数、两位小数。':'引用考评第 '+source().reviewVersion+' 版 · '+source().score+' 分')+
        (full?' · 已有 12 项，请先移除一项。':'');
    }
    function clearEstimate(){
      base.value='';$('incEstimate').open=false;
    }
    base.onkeydown=e=>{if(e.key==='Enter')e.preventDefault()};
    adopt.onclick=()=>{
      const calc=estimate(base.value.trim(),source());
      if(!calc||adopt.disabled)return;
      const existing=list.querySelector('.incEstimateRow')||list.children[lines().findIndex(x=>!x.label&&!x.amount)];
      if(existing)existing.outerHTML=estimateRow(calc);
      else if(list.children.length<12)list.insertAdjacentHTML('beforeend',estimateRow(calc));
      balance();
      list.querySelector('.incEstimateRow').scrollIntoView({block:'nearest'});
    };
    function balance(){
      const amounts=lines().map(x=>cents(x.amount)),total=cents(val('total'));
      const subtotal=amounts.reduce((a,b)=>a+b,0);
      $('incentiveBalance').textContent=total===null||total<0||amounts.includes(null)?'请填齐分项金额和原表合计，空白不计作零。':
        '分项小计 '+fmt(subtotal/100)+' 元　·　原表合计减小计 '+fmt((total-subtotal)/100)+' 元';
      for(const button of list.querySelectorAll('button'))button.disabled=amounts.length===1&&!button.closest('.incEstimateRow');
      $('incentiveAdd').disabled=amounts.length>=12;
      updatePreview();
    }
    if(employee)choice.value=employee;
    $('incentiveBasis').innerHTML=basis(source());balance();
    choice.onchange=()=>{
      clearEstimate();
      $('incentiveBasis').innerHTML=basis(source());
      list.innerHTML=part();
      for(const name of ['source','total','adjustment','voucher','reason'])form.elements[name].value='';
      form.querySelector('[role=alert]').textContent='';
      balance();
    };
    form.oninput=balance;
    $('incentiveAdd').onclick=()=>{
      list.insertAdjacentHTML('beforeend',part());balance();list.lastElementChild.querySelector('input').focus();
    };
    list.onclick=e=>{
      if(!e.target.closest('[data-inc-remove]'))return;
      if(list.children.length===1)list.innerHTML=part();
      else e.target.closest('.incPart').remove();
      balance();
    };
    if(!r)$('incentiveDemo').onclick=()=>{
      clearEstimate();
      form.elements.source.value='虚构激励表 J-08 第 2 行';
      list.innerHTML=['360','180','120'].map((amount,i)=>part({label:'虚构分项 '+(i+1),amount})).join('');
      form.elements.total.value='860';
      for(const name of ['adjustment','voucher','reason'])form.elements[name].value='';
      balance();
    };
    bindSubmit(form,()=>{
      const parts=lines();
      for(const [i,row] of parts.entries()){
        if(!row.label.startsWith(estimatePrefix))continue;
        const calc=estimate(row.label.split('·').at(-1).split('×')[0],source());
        if(!list.children[i].classList.contains('incEstimateRow')||!calc||row.label!==calc.label||row.amount!==calc.amount)
          throw Error('原试算与当前考评版本不符，请更新奖励试算或移除该项。');
      }
      return {action:'incentive_save',...key(source(),r),source:val('source'),total:val('total'),
        parts,adjustment:val('adjustment'),voucher:val('voucher'),reason:val('reason')};
    },'已保存激励核对记录，未执行发放');
  }
  function confirmRow(r){
    dialog('确认激励核对','<form id="incentiveForm" autocomplete="off"><b>'+esc(r.name+' · '+r.number+' · '+r.month)+'</b>'+
      proof(r)+field('实际复核人','reviewer','',32)+'<small>只确认核对结果，保留原表及补充依据，不发放工资。</small>'+
      '<p role="alert"></p><button id="incentiveConfirm" type="submit" class="primary wide">确认核对结果</button></form>');
    const form=$('incentiveForm');
    bindSubmit(form,()=>({action:'incentive_confirm',...key(r,r),reviewer:form.elements.reviewer.value.trim()}),'已确认核对结果，未执行发放');
  }
  window.openIncentive=employee=>{
    if(!hr())return;
    const d=moduleData();
    if(!d||d.month!==roleView.month)return toast('本月激励核对记录尚未载入');
    const r=d.rows.find(item=>item.employee===employee);
    if(!r){
      if(!d.eligible.some(x=>x.employee===employee))return toast('请先核实该员工工号和本月绩效复核状态');
      return editRow(null,employee);
    }
    dialog('本月激励核对','<div id="incDetail">'+rowCard(r,d.rows.indexOf(r),d)+'</div>');
    $('incDetail').querySelector('details').open=true;
    bind($('incDetail'));
  };

  const amounts={basic:'基本工资',other:'其他应发（不含福利、激励）',benefit:'现金福利',insurance:'个人社保',
    fund:'个人公积金',tax:'原表个税',deduction:'其他个人扣款',employer:'单位福利及社保（不入实发）',actual:'原表实发'};
  const payStage={confirmed:'已核对归档',mismatch:'实发有差额',stale:'依据待重审',awaiting:'待复核归档'};
  const payroll=()=>flowState?.pay;
  const payChoice=p=>'<option value="'+esc(p.employee)+'">'+esc(p.number+' · '+p.name)+'</option>';
  const payKey=(p,revision=0)=>({month:roleView.month,employee:p.employee,number:p.number,revision});
  const signed=n=>(Number(n)>0?'+':'')+fmt(n);
  const canPay=p=>['confirmed','none'].includes(p.incentiveState);
  const linkedBonus=p=>moduleData().rows.find(b=>b.employee===p.employee&&b.number===p.number&&b.stage==='confirmed');
  const payById=(d,id)=>d.rows.find(r=>r.employee===id);
  function payVersion(r){
    const bonus=r.noIncentive?null:moduleData().rows.find(b=>b.employee===r.employee&&b.number===r.number&&b.month===r.month);
    return bonus&&[bonus,...bonus.history].find(v=>v.revision===r.incentiveRevision&&v.basis===r.basis);
  }
  function payrollProof(r){
    const reference=r.noIncentive?'原单已核实本月无激励':
      '激励第 '+r.incentiveRevision+' 版 · 考评第 '+r.reviewVersion+' 版 · '+esc(r.incentiveSource);
    const version=payVersion(r);
    return '<div class="incProof"><p>原表　'+esc(r.source)+'</p><p>'+reference+'</p>'+
      (version?'<details class="payLinked"><summary>查看所引激励版本及凭证</summary>'+proof(version)+'</details>':'')+'<dl>'+
      Object.entries({...amounts,incentiveAmount:'已核激励',gross:'应发合计',deductions:'扣款合计',net:'复算实发',
        difference:'差额（复算减原表）'}).map(([key,title])=>'<div><dt>'+title+'</dt><dd>'+
        (key==='difference'?signed(r[key]):fmt(r[key]))+'</dd></div>').join('')+
      '</dl><small>登记于 '+esc(r.savedAt)+(r.confirmedAt?' · '+esc(r.reviewer)+' 于 '+esc(r.confirmedAt)+' 确认':' · 本版待核')+'</small></div>';
  }
  function payrollCard(r,i,d){
    const p=d.people.find(x=>x.employee===r.employee&&r.number===x.number);
    return '<article class="payRecord"><div class="incHead"><b>'+esc(r.number+' · '+r.name)+'</b><span data-pay-stage="'+r.stage+'">'+payStage[r.stage]+'</span></div>'+
      '<p>原表实发 '+fmt(r.actual)+' 元　·　差额 '+signed(r.difference)+' 元</p>'+
      (r.stage==='stale'?'<p class="incWarn">'+esc(r.staleReason||'请重核当月激励或员工身份。')+' 本次归档不可沿用。</p>':'')+
      '<details><summary>来源与核对过程 · 元</summary>'+payrollProof(r)+
        [...r.history].reverse().map(v=>'<details><summary>历史第 '+v.revision+' 版 · '+esc(v.savedAt)+'</summary>'+payrollProof(v)+'</details>').join('')+'</details>'+
      '<div class="incActions">'+(p&&canPay(p)?'<button type="button" data-pay-edit="'+i+'">'+(r.stage==='stale'?'重新核对':'更正原值')+'</button>':'')+
      (r.stage==='awaiting'?'<button type="button" class="primary" data-pay-check="'+i+'">复核归档</button>':'')+'</div></article>';
  }
  function caseCard(r,i,d){
    const live=d.people.some(x=>x.employee===r.employee&&x.number===r.number);
    const log=x=>'<p>'+esc(x.status+' · '+x.handler+' · '+x.savedAt)+'</p><p>'+esc(x.note)+'</p>';
    return '<article class="payRecord"><div class="incHead"><b>'+esc(r.number+' · '+r.name+' · '+r.kind)+'</b><span>'+esc(r.status)+'</span></div>'+
      '<p>原单 '+esc(r.reference)+' · '+esc(r.handler)+'</p><p>'+esc(r.note)+'</p><small>更新于 '+esc(r.savedAt)+'</small>'+
      (r.history.length?'<details><summary>历次跟进</summary>'+[...r.history].reverse().map(log).join('')+'</details>':'')+
      (live?'<div class="incActions"><button type="button" data-pay-case="'+i+'">更新进度</button></div>':'')+'</article>';
  }
  function payPanel(){
    const d=payroll();
    if(!d||d.month!==roleView.month)return '';
    const count=(title,n)=>'<div><small>'+title+'</small><b>'+n+'</b></div>';
    const create=hr()&&d.people.some(p=>canPay(p)&&!payById(d,p.employee));
    const head='<div class="incHead"><div><h3>月度工资核对</h3><small>'+esc(d.month)+' · 按已登记记录统计，归档不发薪</small></div>'+
      (create?'<button type="button" class="primary" id="payNew">登记工资</button>':'')+'</div>'+
      '<div class="incCounts">'+count('待处理',d.pending)+count('核对归档',d.confirmed)+'</div>'+
      '<p class="incTodo">实发有差额 '+d.mismatch+' 条 · 依据待重审 '+d.stale+' 条 · 待复核 '+d.awaiting+' 条</p>';
    const body=hr()?'<p class="incNote">按原凭证登记，激励只取当月确认版。有未核激励的员工请先完成上方核对。金额仅 HR 可见。</p>'+
      '<div class="incRecords">'+d.rows.map((r,i)=>payrollCard(r,i,d)).join('')+'</div>':'';
    const cases='<div class="incHead"><div><h3>福利、社保与调薪原单</h3><small>跟进中 '+d.openCases+' 条 · 已办结或撤回 '+d.closedCases+' 条</small></div>'+
      (hr()&&d.people.length?'<button type="button" id="payCaseNew">跟踪原单</button>':'')+'</div>'+
      '<p class="incNote">按所选月份跟进原单。办理仍在原系统完成，登记进度不会修改工资。</p>'+
      (hr()?'<div class="incRecords">'+d.cases.map((r,i)=>caseCard(r,i,d)).join('')+'</div>':'');
    return '<section class="paySection">'+head+body+'</section><section class="paySection">'+cases+'</section>';
  }

  function payForm(r,employee){
    const d=payroll();
    const choices=d.people.filter(p=>canPay(p)&&(r?r.employee===p.employee&&r.number===p.number:!payById(d,p.employee)));
    if(!choices.length)return toast('请先复核当月在岗和激励记录');
    dialog(r?'更正月度工资核对':'登记月度工资核对','<form id="payForm" autocomplete="off">'+
      '<label>'+esc(d.month)+' · 员工<select id="payEmployee" '+(r||employee?'disabled':'')+'>'+choices.map(payChoice).join('')+'</select></label>'+
      '<div id="paySource"></div>'+field('工资表名称及行号或原凭证编号','source',r?.source,120)+
      '<small>单位为元。没有发生的项目请按原表明确填 0。现金福利计入应发，单位承担部分仅登记，税款照抄原表。</small>'+
      '<div class="payInputs">'+Object.entries(amounts).map(([key,title])=>field(title,key,r?.[key],13)).join('')+'</div>'+
      '<div class="incBasis" id="payBalance" aria-live="polite"></div>'+
      '<label class="payAck"><input name="exclusive" type="checkbox" required> 已核实其他应发和扣款不重复包含单列项目，激励只计入一次。</label>'+
      (r?'<small>更正或替换激励依据后，原版留存并重新复核。</small>':'')+
      '<p role="alert"></p><button type="submit" id="paySave" class="primary wide">保存待核记录</button></form>');
    const form=$('payForm'),choice=$('payEmployee');
    const current=()=>choices[choice.selectedIndex];
    if(employee)choice.value=employee;
    const read=()=>Object.fromEntries(Object.keys(amounts).map(k=>[k,form.elements.namedItem(k).value.trim()]));
    function balance(){
      const b=linkedBonus(current()),raw=read(),box=$('payBalance');
      if(!b&&!form.elements.noIncentive?.checked){
        box.textContent='请先确认原单是否有激励。';return;
      }
      if(!Object.values(raw).every(v=>/^[0-9]{1,10}(\.[0-9]{1,2})?$/.test(v))){
        box.textContent='请补齐每一项原值，最多两位小数。';return;
      }
      const val=k=>Math.round(Number(raw[k])*100);
      const gross=val('basic')+val('other')+val('benefit')+(b?Math.round(Number(b.total)*100):0);
      const deduct=val('insurance')+val('fund')+val('tax')+val('deduction');
      box.textContent='应发 '+fmt(gross/100)+' 元 · 扣款 '+fmt(deduct/100)+' 元 · 复算实发 '+fmt((gross-deduct)/100)+
        ' 元 · 复算减原表 '+signed((gross-deduct-val('actual'))/100)+' 元';
    }
    function update(){
      const b=linkedBonus(current());
      $('paySource').innerHTML=b?'<div class="incBasis">已确认激励 '+fmt(b.total)+' 元 · 第 '+b.revision+' 版 · '+esc(b.source)+
        '<small>来自考评第 '+b.reviewVersion+' 版，已自动计入应发。</small></div>':
        '<label class="payAck"><input type="checkbox" name="noIncentive" required> 已核实本月原表无激励。若有激励，请先登记并确认。</label>';
      balance();
    }
    choice.onchange=()=>{
      for(const k of [...Object.keys(amounts),'source'])form.elements.namedItem(k).value='';
      form.elements.exclusive.checked=false;
      form.querySelector('[role=alert]').textContent='';
      update();
    };
    form.oninput=balance;update();
    bindSubmit(form,()=>{
      const p=current(),b=linkedBonus(p);
      return {action:'pay_save',...payKey(p,r?.revision),source:form.elements.source.value.trim(),...read(),
        exclusive:form.elements.exclusive.checked,noIncentive:!!form.elements.noIncentive?.checked,incentiveRevision:b?.revision||0};
    },'已保存工资核对记录，未执行发薪');
  }
  function payConfirm(r){
    dialog('复核并归档','<form id="payForm" autocomplete="off"><b>'+esc(r.name+' · '+r.number+' · '+r.month)+'</b>'+
      payrollProof(r)+field('复核人','reviewer','',32)+'<small>仅归档本机核对结果，不触发付款或审批。</small>'+
      '<p role="alert"></p><button id="payConfirm" type="submit" class="primary wide">确认归档</button></form>');
    const form=$('payForm');
    bindSubmit(form,()=>({action:'pay_confirm',...payKey(r,r.revision),reviewer:form.elements.reviewer.value.trim()}),'已核对归档，未执行发薪');
  }
  function caseForm(r){
    const people=payroll().people.filter(p=>!r||r.employee===p.employee&&r.number===p.number);
    if(!people.length)return;
    const options=(list,key)=>list.map(v=>'<option '+(v===r?.[key]?'selected':'')+'>'+v+'</option>').join('');
    dialog('跟进福利或调薪原单','<form id="payForm" autocomplete="off"><small>仅记录原系统的办理结果。无需填写身份证、银行卡号或薪酬金额。</small>'+
      '<label>'+esc(roleView.month)+' · 员工<select name="employee" '+(r?'disabled':'')+'>'+people.map(payChoice).join('')+'</select></label>'+
      '<label>事项<select name="kind" '+(r?'disabled':'')+'>'+options(['福利办理','社保办理','调薪原单'],'kind')+'</select></label>'+
      field('原单编号','reference',r?.reference,64)+field('经办人','handler',r?.handler,32)+
      '<label>办理状态<select name="status">'+options(['跟进中','已办结','已撤回'],'status')+'</select></label>'+
      field('跟进说明或办结回执','note','',250,true,r?'填写本次核实的最新进度':'请按原单登记')+
      '<p role="alert"></p><button id="payCaseSave" type="submit" class="primary wide">保存进度</button></form>');
    const form=$('payForm'),at=k=>form.elements.namedItem(k);
    if(r)at('reference').readOnly=true;
    else at('employee').onchange=()=>{
      for(const key of ['reference','handler','note'])at(key).value='';
      at('status').selectedIndex=0;
    };
    bindSubmit(form,()=>({action:'pay_case',...payKey(people[at('employee').selectedIndex],r?.revision),
      ...Object.fromEntries(['kind','reference','handler','status','note'].map(k=>[k,at(k).value.trim()]))}),'原单进度已更新，未改动工资');
  }
  window.openPay=employee=>{
    if(!hr())return;
    const d=payroll();
    if(!d||d.month!==roleView.month)return toast('请先载入当月工资记录');
    const r=payById(d,employee);
    if(!r){
      if(!d.people.some(p=>p.employee===employee&&canPay(p)))return toast('请先核实员工当月在岗与激励状态');
      return payForm(null,employee);
    }
    dialog('本月工资核对','<div id="incDetail">'+payrollCard(r,d.rows.indexOf(r),d)+'</div>');
    $('incDetail').querySelector('details').open=true;
    bind($('incDetail'));
  };

  // A current-month snapshot only. Do not aggregate historical revisions with current amounts.
  function downloadLedger(){
    const d=moduleData(),pay=payroll();
    if(!hr()||!d||!pay||d.month!==roleView.month||pay.month!==d.month)return;
    const columns={
      month:'核对月份',type:'记录类型',number:'工号',name:'姓名',status:'本版状态',revision:'记录版本',
      source:'原表或原单',savedAt:'登记时间',reviewer:'原复核人',confirmedAt:'原确认时间',staleReason:'待核及重审原因',
      reviewVersion:'引自考评版本',reviewSource:'考评凭据',rule:'考评方案',score:'所引考评分',
      incentiveRevision:'激励版本',incentiveSource:'所引激励凭据',lines:'激励分项（元）',subtotal:'激励分项小计',
      total:'激励原表合计',difference:'激励差额（原表减小计）',adjustment:'补差金额',voucher:'补差凭证',
      reason:'补差说明',remaining:'未解释金额',...amounts,incentiveAmount:'工资所含激励（仅计一次）',
      gross:'应发合计',deductions:'扣款合计',net:'复算实发',payDelta:'实发差额（复算减原表）',
      handler:'原单经办人',note:'原单进度说明',purpose:'用途'
    };
    function quote(value){
      let s=String(value??'').replace(/[\u0000-\u001f\u007f]/gu,' ');
      // Escape spreadsheet triggers, even after whitespace, a BOM or invisible direction marks.
      if(/^[\s\p{C}]*[=+\-@＝＋－＠]/u.test(s)&&!/^-\d+\.\d{2}$/.test(s))s="'"+s;
      return '"'+s.replaceAll('"','""')+'"';
    }
    const lines=[Object.values(columns).map(quote).join(',')];
    function line(r,fields){
      const item={...r,...fields,month:d.month,number:'工号 '+r.number,purpose:'HR 核对快照 · 元 · 不用于发薪'};
      lines.push(Object.keys(columns).map(k=>quote(item[k])).join(','));
    }
    for(const r of d.rows){
      line(r,{type:'激励',status:phases[r.stage],incentiveRevision:r.revision,
        lines:r.parts.map(x=>x.label+' '+x.amount).join(' / '),
        staleReason:r.staleReason||(r.stage==='unexplained'?'尚有未解释差额，请核实分项和凭证':'')});
    }
    for(const r of pay.rows){
      const origin=payVersion(r);
      line(r,{type:'工资核对',status:payStage[r.stage],incentiveSource:r.noIncentive?'原单已核实无激励':r.incentiveSource,
        reviewSource:origin?.reviewSource,rule:origin?.rule,score:origin?.score,payDelta:r.difference,difference:'',
        staleReason:r.staleReason||(r.stage==='mismatch'?'复算实发与原表不符，不能归档':'')});
    }
    for(const r of pay.cases)line(r,{type:r.kind,source:r.reference});
    if(lines.length===1)return;
    const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob(['\ufeff'+lines.join('\r\n')+'\r\n'],{type:'text/csv;charset=utf-8'}));
    a.download='HR工资福利核对_'+d.month+'.csv';
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),3000);
  }
  function bind(panel){
    panel.onclick=e=>{
      const btn=e.target.closest('button');
      if(!btn||!hr())return;
      if(btn.id==='incentiveNew')editRow();
      if(btn.dataset.incEdit!=null)editRow(moduleData().rows[btn.dataset.incEdit]);
      if(btn.dataset.incCheck!=null)confirmRow(moduleData().rows[btn.dataset.incCheck]);
      if(btn.id==='payNew')payForm();
      if(btn.id==='payCaseNew')caseForm();
      if(btn.id==='payCsv')downloadLedger();
      if(btn.dataset.payOpen!=null)openPay(btn.dataset.payOpen);
      if(btn.dataset.payEdit!=null)payForm(payroll().rows[btn.dataset.payEdit]);
      if(btn.dataset.payCheck!=null)payConfirm(payroll().rows[btn.dataset.payCheck]);
      if(btn.dataset.payCase!=null)caseForm(payroll().cases[btn.dataset.payCase]);
    };
  }
  window.bindIncentives=()=>{
    const panel=document.querySelector('.incPanel');
    if(panel&&hr())bind(panel);
  };
})();

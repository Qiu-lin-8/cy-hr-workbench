'use strict';
// Forms use the server's role-filtered state and only repaint after a successful response.
const opField=(label,name,value='',type='text',more='')=>'<label>'+esc(label)+'<input name="'+name+'" type="'+type+'" value="'+esc(value)+'" required '+more+'></label>';
const opOptions=items=>items.map(([key,title])=>'<option value="'+esc(key)+'">'+esc(title)+'</option>').join('');
const opSelect=(label,name,items)=>'<label>'+label+'<select name="'+name+'" required>'+opOptions(items)+'</select></label>';
function showOp(title,markup,save,payload,message){
  dialog(title,'<form class="opForm" id="opForm">'+markup+'<p role="alert" id="opError"></p><button type="submit" class="primary wide" id="opSave">'+save+'</button></form>');
  const form=$('opForm');
  $('dialog').oncancel=e=>{if(sending)e.preventDefault()};
  form.onsubmit=async e=>{
    e.preventDefault();
    if(sending||switching)return;
    const button=$('opSave'),error=$('opError');
    try{
      const d=payload(Object.fromEntries(new FormData(form)));
      $('close').disabled=button.disabled=sending=true;
      button.textContent='保存中…';error.textContent='';
      const updated=await flowApi({month:roleView.month,...d});
      flowState=updated;
      $('dialog').close();
      if(viewId==='desk')paintDesk();
      else listView();
      toast(message);
    }catch(err){
      error.textContent=err.message==='Failed to fetch'?'网络中断，请先刷新检查结果。':err.message;
    }finally{
      sending=button.disabled=$('close').disabled=false;
      button.textContent=save;
    }
  };
  return form;
}
function bindAuditRegister(out,data,request,active){
  if(!flowState?.audit?.batchesDetail||roleView.role!=='hr')return;
  const form=document.createElement('form');
  form.id='auditRegister'; form.className='opForm';
  form.innerHTML='<details><summary>将 '+data.flagged+' 条核查项加入工作台</summary>'+
    '<p>仅保存批号、期间、行号、异常类别与文件摘要。没有工号时不推定个人。选用已有批号将保留旧版记录，重新核实新版。</p>'+
    opField('脱敏批号（字母、数字、横线或下划线）','ref','','text','maxlength="32"')+
    '<label class="opCheck"><input type="checkbox" name="confirmed" required>已在原系统确认所属期间为 '+roleView.month+'</label>'+
    '<label class="opCheck" id="auditReplace" hidden><input type="checkbox" name="replace">已有同批号，确认换版并重核</label>'+
    '<p role="alert"></p><button type="submit" class="primary" id="saveAudit">保存核查任务</button></details>';
  out.querySelector('.bsStats').after(form);
  const el=form.elements;
  const prior=()=>flowState.audit.batchesDetail.find(t=>t.ref===el.ref.value.trim().toUpperCase());
  el.ref.oninput=()=>{
    $('auditReplace').hidden=!prior();el.replace.checked=false;el.replace.required=!!prior();
  };
  form.onsubmit=async e=>{
    e.preventDefault();
    if(sending||!active())return;
    const message=form.querySelector('[role=alert]');
    const controls=[$('saveAudit'),$('bonusPick'),$('close')];
    try{
      sending=true;controls.forEach(x=>x.disabled=true);
      $('dialog').oncancel=e=>{if(sending)e.preventDefault()};
      const response=await request('register',JSON.stringify({ticket:data.ticket,ref:el.ref.value.trim(),version:prior()?.version||0,
        month:roleView.month,confirmed:el.confirmed.checked,replace:el.replace.checked}));
      if(!active())return;
      flowState=response;$('dialog').close();paintDesk();toast('已保存营销原表核查任务，未写入个人金额');
    }catch(e){message.textContent=e.message}
    finally{sending=false;controls.forEach(x=>x.disabled=false)}
  };
}
function auditPanel(){
  const a=flowState.audit;
  if(!a?.batches)return '';
  const detail=b=>'<details class="auditBatch"><summary>'+esc(b.ref)+'　v'+b.version+' · '+b.total+' 行原表 · 已核实 '+Object.keys(b.proofs).length+' / '+b.rows.length+'</summary>'+
    b.rows.slice().sort((x,y)=>y.diff-x.diff||x.row-y.row).map(r=>{
      const proof=b.proofs[r.row];
      const flags=[r.diff?'差额 '+r.diff+' 项':'',r.above?'超百分':'',r.missing?'缺项':'',r.note?'有批注':'',r.formula?'含公式':'',r.other?'待核格式':''].filter(Boolean).join(' / ');
      return '<div class="auditLine"><b>'+(r.row===1?'表头':'原表第 '+r.row+' 行')+'</b><span>'+flags+'</span>'+
        (proof?'<small>'+esc(proof.outcome)+' · '+esc(proof.handler)+' · '+esc(proof.proof)+'</small>':b.history?'<button data-audit-ref="'+esc(b.ref)+'" data-line="'+r.row+'">登记凭据</button>':'<small>旧版未核</small>')+'</div>';
    }).join('')+(b.history?.length?'<h4>旧版记录</h4>'+b.history.map(detail).join(''):'')+'</details>';
  return '<section id="marketingAudit" class="opBlock panel"><h3>营销原表核查 <span>'+a.batches+' 批 · '+a.pending+' 行待核 · '+a.differences+' 行有差额</span></h3>'+
    '<small>按原表行核对，不能直接认定为错发。与个人激励分开统计。</small>'+(a.batchesDetail||[]).map(detail).join('')+'</section>';
}
const workStates={assigned:'待接收',active:'跟进中',reported:'待验收',closed:'已验收'};
function showBrief(){
  if(roleView.role!=='boss'||!flowState.work)return;
  const m=roleView.month;
  const {staffing:s,development:d,pay,incentives:inc,work}=flowState;
  const people=boardRows(m,'all'),rows=boardRows(m,'auto'),moves=compareScores(rows);
  const req=(s.requests||[]).filter(r=>!r.settled), count=k=>rows.filter(x=>x.stage===k).length;
  const end=monthEnd(m);
  const due=req.filter(r=>r.due<end);
  const over=work.items.filter(r=>['assigned','active'].includes(r.stage)&&r.due<end);
  const byStage=['new','planned','draft','scored','reviewed','published','missing'].filter(stage=>stage!=='missing'||count(stage)).map(stage=>[stage==='new'&&!hasRoster(m)?'未设目标':stageName(stage),count(stage)]);
  const actions=work.options.concat(work.items.filter(t=>t.stage!=='closed')).filter(t=>t.count>0);
  const shortages=(s.plans||[]).filter(p=>p.gap>0).map(p=>
    p.department+' · '+p.role+' 缺 '+p.gap+' 人，已录用待到岗 '+p.waiting+' 人');
  const earlier=work.previous||[];
  const figures=[
    ['人力资源规划',s.gap==null?'当月尚无核编记录':'已核编岗位缺 '+s.gap+' 人，未核编的岗位不推算。'],
    ['招聘与配置','补员计划内有 '+req.length+' 张未结申请，'+due.length+' 张已过希望到岗日。计划内待到岗 '+req.reduce((a,t)=>a+t.waiting,0)+' 人。'],
    ['培训与开发',d.trainingPending+' 人有培训待办，其中 '+d.unplanned+' 人尚未安排首次带教。'],
    ['绩效管理',(hasRoster(m)?'应考名单':'在职样本')+' '+rows.length+' 人，已复核未发布 '+count('reviewed')+' 人，已发布 '+count('published')+' 人。'],
    ['薪酬福利',(flowState.audit?.batches?'营销原表待核 '+flowState.audit.pending+' 行，其中 '+flowState.audit.differences+' 行有差额。':'本月未登记营销原表。')+inc.pending+' 笔激励、'+pay.pending+' 笔工资待核对。福利与调薪原单在办 '+pay.openCases+' 件。'],
    ['员工关系',d.visitPending+' 人待首次回访，'+d.followPending+' 人待复查，'+d.contractPending+' 份合同待跟进，'+flowState.moves.pending+' 项人事异动待交接。']
  ];
  const notes=[
    '在岗 '+people.length+' 人，'+people.filter(x=>!x.department).length+' 人部门待核实。已交办未验收 '+work.items.filter(t=>t.stage!=='closed').length+' 项，月末逾期未提交 '+over.length+' 项。'+(earlier.length?'另有往月交办 '+earlier.length+' 项未验收。':''),
    '同一方案、相同指标权重且两月已复核的员工中，上升 '+moves.up.length+' 人，持平 '+moves.flat.length+' 人，下降 '+moves.down.length+' 人。另有 '+moves.excluded.length+' 人不具备比较条件。',
    '只统计本机已登记的原单和业务记录。激励与工资按记录分别计数，不能相加当作人数。未核实名单不作漏考认定。'
  ];
  const active=actions.map(x=>x.label+' · '+x.count+' '+x.unit+(x.stage?' · 已交办，期限 '+x.due:' · 未交办'));
  const mdText=x=>x.replace(/[\r\n]+/g,' ').replace(/[\\<>\[\]()*_~|#\x60]/g,c=>'\\'+c);
  const md=['# HR 工作台 · '+m+' 月度简报','本机虚构数据 · 月末口径 · 不含员工姓名、金额或办理批注',notes[0],
    '## 六模块进展',figures.map(([k,v])=>'- **'+k+'**　'+v).join('\n'),...(shortages.length?['## 岗位缺口',shortages.map(t=>'- '+mdText(t)).join('\n')]:[]),'## 月考分布',byStage.map(([k,v])=>k+' '+v+' 人').join(' / '),notes[1],
    '## 当前待办',active.length?active.map(v=>'- '+v).join('\n'):'当前无未清待办。',...(earlier.length?['## 往月未验收交办',earlier.map(t=>'- '+t.month+' · '+t.label+' · '+workStates[t.stage]+' · 原期限 '+t.due).join('\n')]:[]),notes[2]].join('\n\n');
  dialog(m+' 月度简报','<section id="brief"><p>'+esc(notes[0])+'</p>'+
    figures.map(([k,v],idx)=>'<button data-brief="'+Object.keys(moduleNames)[idx]+'"><b>'+k+'</b><span>'+esc(v)+(idx===0&&shortages.length?'<small>'+esc(shortages[0])+(shortages.length>1?'，另有 '+(shortages.length-1)+' 个岗位':'')+'</small>':'')+'</span>'+svg('next',16)+'</button>').join('')+
    '<p>'+esc(notes[1])+'</p><small>'+esc(notes[2])+'</small>'+btn('briefExport','下载可编辑简报 · MD','primary wide')+'</section>');
  $('brief').querySelectorAll('[data-brief]').forEach(b=>b.onclick=()=>{$('dialog').close();changeModule(b.dataset.brief)});
  bind('briefExport',()=>{
    if(roleView.role!=='boss'||roleView.month!==m)return;
    const link=document.createElement('a');
    link.href=URL.createObjectURL(new Blob([md+'\n'],{type:'text/markdown;charset=utf-8'}));
    link.download='HR工作台_月度简报_'+m+'.md';link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),3000);
  });
}
function workPanel(){
  const work=flowState.work;
  if(!work)return '';
  const boss=roleView.role==='boss', {items,options}=work;
  const open=items.filter(t=>t.stage!=='closed');
  const previous=work.previous||[];
  const carry=previous.length?'<details class="opEarlier"><summary>往月未验收 '+previous.length+' 项 · 回原月办理</summary>'+
    previous.map(t=>'<button type="button" data-prior-month="'+esc(t.month)+'" data-prior-topic="'+esc(t.topic)+'"><span>'+esc(t.month)+' · '+esc(t.label)+
      '<small>原期限 '+esc(t.due)+' · '+workStates[t.stage]+'</small></span>'+svg('next',16)+'</button>').join('')+'</details>':'';
  const title=boss?'交办与回执':'管理层交办';
  const card=t=>{
    const action=t.stage==='assigned'&&!boss?'接收':t.stage==='active'&&!boss&&!t.count?'提交回执':
      t.stage==='reported'&&boss?'验收':'';
    const now=new Date(),today=[now.getFullYear(),String(now.getMonth()+1).padStart(2,'0'),String(now.getDate()).padStart(2,'0')].join('-');
    const late=t.due<today&&['assigned','active'].includes(t.stage);
    return '<div class="opTask" data-topic="'+esc(t.topic)+'" tabindex="-1"><div><strong>'+t.label+'</strong><small>'+esc(t.handler||'待 HR 接收')+' · '+esc(t.due)+' 前'+(late?' · 已过期':'')+'</small></div>'+
      '<div><b>'+workStates[t.stage]+'</b><small>交办时 '+t.initial+' '+t.unit+' · 当前 '+t.count+' '+t.unit+'</small></div>'+
      '<div class="opActions"><button data-walk="'+t.topic+'">查看来源</button>'+(action?'<button class="primary" data-work="'+t.topic+'">'+action+'</button>':'')+'</div>'+
      (t.note?'<small class="opReceipt">回执 · '+esc(t.note)+'　'+esc(t.reportedAt)+'</small>':'')+
      (t.previousReports?.length?'<details class="opReceipt"><summary>事项重新出现 · 以往提交 '+t.previousReports.length+' 次</summary>'+t.previousReports.map(x=>'<p>'+esc(x.at)+' · '+esc(x.note)+'</p>').join('')+'</details>':'')+
      (t.history?.length?'<details class="opReceipt"><summary>以往回执 · '+t.history.length+'</summary>'+t.history.map(v=>'<p>'+esc(v.closedAt)+' · '+esc(v.handler)+' · '+esc(v.note)+'</p>').join('')+'</details>':'')+'</div>';
  };
  const closed=items.filter(t=>t.stage==='closed');
  if(!boss&&!items.length&&!previous.length)return '';
  return '<section class="panel opBlock"><div class="row"><div><h3>'+title+' <span>'+open.length+' 项进行中</span></h3>'+
    '<small>'+(items.length?'按本月业务记录更新，来源事项办结后可提交回执。':'从本月待办中选一项交给 HR，随时查看处理进展。')+'</small></div>'+
    (boss&&options.length?btn('assignWork','交办事项','primary'):'')+'</div>'+open.map(card).join('')+
    carry+(closed.length?'<details><summary>已验收 '+closed.length+' 项</summary>'+closed.map(card).join('')+'</details>':'')+'</section>';
}
function workDialog(t){
  const m=roleView.month;
  if(!t){
    const end=monthEnd(m);
    const options=flowState.work.options.map(x=>[x.topic,x.label+' · '+x.count+' '+x.unit]);
    showOp('交给 HR 跟进','<p>仅交办本月实际存在的事项。HR 接收后，系统会根据原始记录更新待办数。</p>'+
      opSelect('待办事项','topic',options)+opField('最晚回执日','due',end,'date','min="'+m+'-01" max="'+end+'"'),
      '确认交办',v=>({...v,action:'work_assign'}),'已交办，可切到 HR 视角接收');
    return;
  }
  const stage=t.stage;
  const desc='<p>'+esc(t.label)+' · 交办时 '+t.initial+' '+t.unit+' · 当前 '+t.count+' '+t.unit+'</p>';
  const op=stage==='assigned'?['接收交办','work_claim',opField('经办人','handler','','text','maxlength="32"')]:
    stage==='active'?['提交处理回执','work_report',opField('办理说明（管理层可见）','note','','text','maxlength="200"')+
      '<small>请概述处理结果，不填个人金额或敏感资料。</small>']:
      ['验收回执','work_close','<p>'+esc(t.handler)+' · '+esc(t.note)+'</p>'];
  showOp(op[0],desc+op[2],op[0],v=>({...v,action:op[1],topic:t.topic}),op[0]+'已保存');
}
function fillDepartment(rows){
  const pending=flowState.moves.rows.filter(t=>t.stage==='open').map(t=>t.employee);
  const controls=rows.map(({p},i)=>'<label class="opCheck"><input type="checkbox" name="member" value="'+i+'" '+(pending.includes(p.employee)?'disabled':'')+'>'+
    esc(p.number+' · '+p.name+' · '+p.role)+(pending.includes(p.employee)?' · 待交接':'')+'</label>').join('');
  const form=showOp('批量核实部门','<p>仅勾选已核实属于同一部门的人员。按 '+roleView.month+' 生效，保留原岗位和考核人。</p>'+
    opField('部门','department','','text','maxlength="48"')+opField('核实依据（原单号或花名册版本）','reference','','text','maxlength="100"')+
    '<div class="opMembers">'+controls+'</div><p id="orgSelected" aria-live="polite"></p><label class="opCheck"><input required type="checkbox" name="checked">已逐项核对工号、姓名与生效月</label>',
    '保存部门归属',v=>{
      const members=[...form.querySelectorAll('[name=member]:checked')].map(x=>{
        const {employee,name,number}=rows[Number(x.value)].p;return {employee,name,number};
      });
      if(!members.length||members.length>100)throw Error('每次请选择 1 至 100 人。');
      return {action:'org_fill',members,reference:v.reference,department:v.department};
    },'部门归属与人员配置已同步');
  form.oninput=e=>{
    if(e.target.name!=='checked')form.elements.checked.checked=false;
    $('orgSelected').textContent='已选择 '+form.querySelectorAll('[name=member]:checked').length+' 人';
  };
}
function movePanel(){
  const group=flowState.moves;
  if(!group)return '';
  const hr=roleView.role==='hr';
  return '<section class="panel opBlock"><div class="row"><div><h3>岗位调动与离岗 <span>'+group.pending+' 待交接 · '+group.completed+' 已办结</span></h3>'+
    '<small>按生效月核对原单和交接。历史月份保留原归属。</small></div>'+
    (hr&&group.available.length?btn('openMovement','登记异动'):'')+'</div>'+
    (hr&&!group.available.length?'<small>本月没有符合条件的员工。异动需在产生当月考评和确定应考名单前办理，上月已在岗。</small>':'')+
    (group.rows||[]).map(r=>'<div class="opTask"><div><strong>'+esc(r.name)+' · '+esc(r.number)+'</strong><small>'+esc(r.reference)+'</small></div>'+
      '<div>'+(r.kind==='exit'?'离岗':esc(r.department)+' · '+esc(r.role))+'<small>'+({open:'待交接',cancelled:'已撤回',done:'已办结'})[r.stage]+'</small></div>'+
      (r.stage==='open'?'<div class="opActions"><button data-move="cancel" data-id="'+r.id+'">撤回</button><button data-move="confirm" data-id="'+r.id+'" class="primary">确认交接</button></div>':'<small>'+esc(r.proof)+'</small>')+'</div>').join('')+'</section>';
}
function openMove(p){
  const people=flowState.people.filter(x=>flowState.moves.available.includes(x.employee));
  const form=showOp('登记异动','<p>仅登记已经核实的原单。确认交接后按 '+roleView.month+' 月初生效，离岗员工从当月在岗统计中移出。不会停用钉钉或更改原生账号。</p>'+
    opSelect('员工（上月在岗且当月尚未建考评）','employee',people.map(x=>[x.employee,x.name+' · '+x.number]))+
    opSelect('异动类型','kind',[['transfer','调岗'],['exit','离岗']])+
    '<fieldset>'+opField('新部门','department','','text','maxlength="48"')+opField('新岗位','role','','text','maxlength="48"')+opField('生效后考核人','owner','','text','maxlength="32"')+'</fieldset>'+
    opField('已核实的原单编号','reference','','text','maxlength="100"'),'登记，等待交接',v=>({...v,action:'move_open'}),'已登记，请到员工关系核实交接');
  const el=form.elements;
  if(p)el.employee.value=p.employee;
  function fill(){
    const person=people.find(v=>v.employee===el.employee.value);
    el.namedItem('owner').value=ownerAt(person,roleView.month);
    el.namedItem('department').value=departmentAt(person,roleView.month);
    el.namedItem('role').value=positionAt(person,roleView.month);
  }
  fill();el.employee.onchange=fill;
  el.kind.onchange=()=>{const f=form.querySelector('fieldset');f.hidden=f.disabled=el.kind.value==='exit'};
}
function finishMove(row,action){
  const done=action==='confirm';
  const details=kv([['员工',row.name+' · '+row.number],['生效月',row.month],['原单',row.reference],['变动后',row.kind==='exit'?'不再计入在岗':row.department+' · '+row.role+' · '+row.owner]]);
  showOp(done?'核实交接':'撤回登记',details+opField(done?'交接凭据':'撤回原因','proof','','text','maxlength="160"')+
    (done?'<label class="opCheck"><input type="checkbox" required>已核对原审批及交接，确认本机生效</label>':''),
    done?'确认交接并生效':'撤回登记',v=>({...v,id:row.id,action:'move_'+action,confirmed:done}),done?'人员归属和岗位人数已更新':'异动已撤回');
}
function profileActions(p){
  const moves=flowState.moves,canMove=moves?.available.includes(p.employee),canPay=flowState.pay?.people?.some(x=>x.employee===p.employee);
  const history=(moves?.rows||[]).filter(x=>x.employee===p.employee);
  return '<div class="opActions">'+(canMove?btn('newMovement','登记异动'):'')+(canPay?btn('showPay','核对工资'):'')+'</div>'+
    history.map(x=>'<p class="explain">'+esc(x.month)+' · '+esc(x.reference)+' · '+({open:'待交接',cancelled:'已撤回',done:'已交接'})[x.stage]+'</p>').join('');
}
function receiptPanel(p,r){
  const row=flowState.feedback?.find(x=>x.version===r.version&&x.month===roleView.month);
  return '<div class="resultReceipt"><h3>结果回执</h3>'+
    (row?textBox('我的问题',row.question)+textBox('人事答复',row.answer):'')+
    (row?.status==='ack'?'<p>已签收本版结果</p>':row?.status==='open'?'<p>HR 核实中</p>':
      '<div class="opActions">'+btn('ackReview','确认收到','primary')+(!row?btn('askReview','申请核实'):'')+'</div>')+'</div>';
}
function bindReceipt(){
  const p=flowState.people[0];
  if(!p)return;
  function open(ask){
    const r=reviewAt(p,roleView.month);
    if(!r)return;
    showOp(ask?'申请核实':'确认收到','<p>'+esc(p.name)+' · '+roleView.month+' · 第 '+r.version+' 版 · '+esc(r.score)+' 分</p>'+
      (ask?opField('需要 HR 核实的内容','question','','text','maxlength="400"'):'<p>仅确认已收到本版发布结果，记录保存在本机。</p>'),
      ask?'提交核实申请':'确认收到',v=>({...v,employee:p.employee,version:r.version,action:ask?'result_question':'result_ack'}),
      ask?'已提交给本机 HR，关联激励核对将暂停':'已记录本版签收');
  }
  bind('ackReview',()=>open(false));
  bind('askReview',()=>open(true));
}
function questionsPanel(){
  const msgs=flowState.feedback||[];
  const hr=roleView.role==='hr';
  const active=msgs.filter(x=>x.valid);
  const count=hr?active.filter(x=>x.status==='open').length:flowState.work?.options.concat(flowState.work.items).find(t=>t.topic==='feedback')?.count||0;
  if(!count&&!msgs.length)return '';
  return '<section class="panel opBlock"><h3>员工回执 <span>'+count+' 项待核实'+(hr?' · '+active.filter(x=>x.status==='ack').length+' 已签收':'')+'</span></h3>'+
    (hr?msgs.map((x,j)=>'<div class="opTask"><div><b>'+esc(x.name)+' · '+esc(x.number)+'</b><small>第 '+x.version+' 版 · '+(!x.valid?'原版已失效':({open:'待核实',answered:'已答复',ack:'已签收'})[x.status])+'</small></div><div>'+
      esc(x.question||'已收到结果')+'<small>'+esc(x.answer||'')+'</small></div><div class="opActions"><button data-check-review="'+j+'">核对依据</button>'+
      (x.valid&&x.status==='open'?'<button data-answer="'+j+'" class="primary">回复本人</button>':'')+'</div></div>').join(''):'<small>由 HR 核实原始凭据并答复，管理层不展示反馈文本。</small>')+'</section>';
}
function reviewBreakdown(r){
  return '<details class="opWeight" open><summary>指标与权重 · '+esc(r.rule)+'</summary>'+r.criteria.map(t=>'<div><span>'+esc(t.label)+'</span><span>'+esc(t.weight)+'%</span><b>'+esc(t.score)+' 分</b></div>').join('')+'</details>';
}
function openCriteria(p,m,r){
  const initial=r?.criteria?.length?r.criteria:[{},{}];
  const form=showOp('按岗位指标试算','<p>'+esc(p.name)+' · '+m+' · 按已核准方案录入百分制指标。合计权重须为 100%，末位按总分四舍五入。保存后须人工复核。</p>'+
    opField('岗位方案及版本','rule',r?.rule||'','text','maxlength="80"')+
    '<div id="criteriaList"></div><div class="row">'+btn('addCriterion','＋ 添加指标')+btn('exampleCriterion','填入虚构示例','link')+'</div><output id="criteriaSum"></output>'+
    opField('原表及凭据编号','source','','text','maxlength="120"')+(r?'<p>更正将保留旧版，原发布和激励依据需重新核实。</p>':''),
    '保存并交复核',v=>({action:'weighted_result',month:m,employee:p.employee,source:v.source,rule:v.rule,criteria:read(),version:r?.version||0}),'分项和得分已入库，等待复核');
  const list=$('criteriaList');
  function read(){
    return [...list.children].map(row=>Object.fromEntries([...row.querySelectorAll('input')].map(i=>[i.name,i.value])));
  }
  function total(){
    const items=read();
    const number=s=>/^\d{1,3}(?:\.\d{1,2})?$/.test(s)?Math.round(Number(s)*100):NaN;
    const weight=items.reduce((a,x)=>a+number(x.weight),0);
    const sum=items.reduce((a,x)=>a+number(x.weight)*number(x.score),0);
    const valid=weight===10000&&items.every(x=>x.label.trim()&&number(x.weight)>0&&number(x.score)<=10000);
    $('criteriaSum').textContent='权重合计 '+(Number.isFinite(weight)?(weight/100).toFixed(2)+'%':'待补')+'　'+(valid?'试算 '+(Math.round(sum/10000)/100).toFixed(2)+' 分':'请核对指标和分值');
    $('addCriterion').disabled=items.length>=12;
    for(const b of list.querySelectorAll('button'))b.disabled=items.length<2;
  }
  function add(x={}){
    const row=document.createElement('div');
    row.className='opCriterion';
    const decimal='min="0" step="0.01" max="100" inputmode="decimal"';
    row.innerHTML=opField('指标','label',x.label,'text','maxlength="40"')+opField('权重 %','weight',x.weight,'number',decimal)+opField('得分','score',x.score,'number',decimal)+'<button type="button" aria-label="移除本项">×</button>';
    row.querySelector('button').onclick=()=>{row.remove();total()};
    list.append(row);total();
  }
  initial.forEach(add);
  list.oninput=total;
  bind('addCriterion',()=>add());
  bind('exampleCriterion',()=>{
    form.elements.rule.value='岗位考评 · 演示 v1';form.elements.source.value='DEMO-'+p.number+'-'+m;
    list.replaceChildren();
    add({label:'核对准确率',weight:'75',score:'80'});add({label:'及时处理',weight:'25',score:'100'});
  });
}
function bindOperations(){
  const click=(key,fn)=>live.querySelectorAll('[data-'+key+']').forEach(b=>b.onclick=()=>fn(b.getAttribute('data-'+key),b));
  click('audit-ref',(ref,button)=>{
    const current=flowState.audit.batchesDetail.find(x=>x.ref===ref), row=Number(button.dataset.line);
    showOp('登记原表核查凭据','<p>'+esc(ref)+' · 第 '+current.version+' 版 · '+(row===1?'表头':'第 '+row+' 行')+'。请回到原表复查所有标记项，核对后填写脱敏凭据。</p>'+
      opSelect('办理结果','outcome',['原表已核实','已补凭证','已更正原单'].map(s=>[s,s]))+
      opField('凭据编号（不要填金额或个人资料）','proof','','text','maxlength="72"')+opField('经办人','handler','','text','maxlength="30"'),
      '已核实本行全部问题',v=>({...v,ref,row,version:current.version,action:'audit_answer'}),'核查凭据已保存');
  });
  click('prior-month',async (month,button)=>{
    const topic=button.dataset.priorTopic;
    await changeMonth(month,'desk');
    if(roleView.month!==month)return;
    const task=[...live.querySelectorAll('[data-topic]')].find(x=>x.dataset.topic===topic);
    if(task){
      const closed=task.closest('details');
      if(closed)closed.open=true;
      task.focus({preventScroll:true});task.scrollIntoView({block:'center'});
    }
  });
  bind('assignWork',()=>workDialog());
  click('work',topic=>workDialog(flowState.work.items.find(t=>t.topic===topic)));
  click('walk',topic=>{
    const t=flowState.work.items.find(t=>t.topic===topic);
    if(t.module==='employees')showHubList('unknown');
    else {
      changeModule(t.module);
      if(topic==='reviews'||topic==='release'){
        const step=topic==='reviews'?'scored':'reviewed';
        live.querySelector('.stageChoices [data-desk="'+step+'"]')?.click();
        $('queueTitle')?.scrollIntoView({block:'center'});
      }
    }
  });
  bind('openMovement',()=>openMove());
  click('move',(action,b)=>finishMove(flowState.moves.rows.find(t=>t.id===b.dataset.id),action));
  click('check-review',j=>{
    const x=flowState.feedback[j];monthById[x.employee]=roleView.month;openHR('reviews',x.employee,true);
  });
  click('answer',j=>{
    const x=flowState.feedback[j];
    showOp('回复考评核实申请',textBox(x.name+' · '+x.number,x.question)+
      '<p>答复本人后，本版可恢复激励核对。若成绩有误，请返回原考评办理更正和重审。</p>'+
      opField('核实说明（员工本人可见）','answer','','text','maxlength="400"'),'保存答复',
      v=>({...v,action:'result_answer',employee:x.employee,version:x.version}),'答复已保存到员工本人视角');
  });
}

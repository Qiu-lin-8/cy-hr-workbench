'use strict';
// Planning uses the server's month-specific counts. Candidate details are HR-only.
(() => {
  const isHR=()=>roleView.role==='hr';
  const stepNames={applied:'待初筛',screened:'待面试',interviewed:'待录用',offered:'待到岗'};
  const action=(key,i,title,style='')=>'<button type="button" class="'+style+'" data-plan-action="'+key+'" data-index="'+i+'">'+title+'</button>';
  const metric=(title,n,suffix='人')=>'<div><small>'+title+'</small><strong>'+(n==null?'未登记':n)+'</strong>'+(n==null?'':suffix)+'</div>';
  const job=p=>esc(p.department||'部门待核实')+' · '+esc(p.role||'岗位待核实');

  function request(p){
    const i=flowState.staffing.requests.findIndex(r=>r.id===p.id);
    const pending=p.trackedAt&&!p.settled;
    const status=p.complete?'已到齐':p.settled?'余量已关闭':pending?(p.acceptedAt?'HR 跟进中':'待 HR 接收'):p.waiting?'等待到岗':'已关联';
    const heading='<div class="spHead"><b>原申请 '+esc(p.requestRef)+'</b><span class="spTag'+(pending?' waiting':'')+'">'+status+'</span></div>';
    const history=[
      p.trackedAt?'管理层交办 · '+esc(p.trackedAt):'',
      p.acceptedAt?'HR 接收 · '+esc(p.acceptedAt):'',
      ...(p.followups||[]).map(e=>'跟进 · '+esc(e.when.replace('T',' '))+' · '+esc(e.owner)+' · '+esc(e.note)),
      p.closedAt?'关闭 '+p.closedSeats+' 个未录用名额 · '+esc(p.closedAt)+' · '+esc(p.closedReason):'',
      ...p.receipts.map(r=>'到岗回执 · '+esc(r.joined)+'　'+esc(r.name)+' · '+esc(r.number))
    ].filter(Boolean);
    const actions=[];
    if(!isHR()&&!p.trackedAt&&p.remaining&&p.gap!==0)actions.push(action('track',i,'交给 HR 跟进','primary'));
    if(isHR()){
      if(pending&&!p.acceptedAt)actions.push(action('accept',i,'接收交办','primary'));
      if(p.canRecruit)actions.push(action('recruit',i,'登记候选人'));
      if(!p.settled)actions.push(action('follow',i,'安排跟进'));
      if(!p.closedAt&&p.remaining>p.waiting)actions.push(action('close',i,'关闭余量','link'));
    }
    const names=isHR()?(p.candidates||[]).map(c=>
      '<button type="button" data-applicant="'+esc(c.id)+'">'+esc(c.name)+' · '+(c.requestClosed?'选拔已结束':esc(stepNames[c.stage]))+' ›</button>').join(''):'';
    return '<div class="spRequest" data-request="'+esc(p.requestRef)+'">'+heading+
      '<p>'+(p.carried?'<b>跨月续跟 · '+esc(p.month)+'</b>　':'')+'申请 '+p.requested+' 人 · 希望 '+esc(p.due)+' 到岗</p>'+
      '<div class="spCounts">'+metric('选拔中',p.active)+metric('已录用待到岗',p.waiting)+metric('本单已到岗',p.arrived)+'</div>'+
      (names?'<div class="spApplicants">'+names+'</div>':'')+
      (history.length?'<ol class="spHistory">'+history.map(v=>'<li>'+v+'</li>').join('')+'</ol>':'')+
      (!p.settled&&p.gap===0?'<p class="spWarn">岗位已满，原申请尚未到齐。请核对调岗和在岗记录。</p>':'')+
      (p.gap==null?'<p class="spWarn">请先核实本月编制，再办理录用或到岗。</p>':'')+
      (actions.length?'<div class="spButtons">'+actions.join('')+'</div>':'')+'</div>';
  }

  function card(p,i){
    const extra=p.actual-p.capacity;
    const label=extra>0?'超编 '+extra+' 人':p.gap?'缺 '+p.gap+' 人':'已配齐';
    return '<article class="panel spCard"><div class="spJob"><div class="spHead"><h3>'+job(p)+'</h3>'+
      '<span class="spTag'+(extra?' waiting':'')+'">'+label+'</span></div>'+
      '<div class="spBar"><b>'+p.actual+'</b> / '+p.capacity+' 人 · 在岗 / 核定编制</div>'+
      (p.capacity?'<progress max="'+p.capacity+'" value="'+Math.min(p.capacity,p.actual)+'" aria-label="在岗占核编人数"></progress>':'')+
      '<p>核编依据 · '+esc(p.reference)+'</p>'+
      '<p>在办名额 '+p.reserved+' 人 · 可补申请 '+p.available+' 人</p>'+
      (p.reserved>p.gap?'<p class="spWarn">在办需求超过当月缺口，请核对剩余名额。</p>':'')+
      (isHR()&&p.available?action('link',i,p.requests.length?'关联另一张申请':'关联原申请'):'')+
      '</div><div class="spOrders">'+(p.requests.map(request).join('')||'<p>暂无关联申请。请先核对已有用人申请，避免重复提报。</p>')+'</div></article>';
  }

  window.staffingPanel=()=>{
    const s=flowState.staffing;
    if(!s||!['hr','boss'].includes(roleView.role)||s.month!==roleView.month)return '';
    const other=s.unplanned.map((p,i)=>'<div class="spOther"><b>'+job(p)+'</b><span>在岗 '+p.actual+' 人</span>'+
      (isHR()?action('prefill',i,'登记编制','link'):'')+'</div>'+p.requests.map(request).join('')).join('');
    return '<section id="staffingPanel"><div class="panel spOverview"><div class="spHead"><div>'+
      '<h3>'+esc(s.month)+' · 人员配置</h3><p>按月末有效岗位统计。缺口只计算已核编岗位，录用后实际报到才计入在岗。</p></div>'+
      (isHR()?'<div class="spHead">'+(s.priorBudgets?.length?action('carry',-1,'沿用上月编制'):'')+action('add',-1,'登记编制','primary')+'</div>':'')+'</div>'+
      '<div class="spTotals">'+metric('在岗总人数',s.actual)+metric('核编岗位缺口',s.gap)+
      metric('交办未到齐',s.tracking,'单')+metric('待 HR 接收',s.accepting,'单')+'</div></div>'+
      (s.plans.length?s.plans.map(card).join(''):'<div class="panel spEmpty">本月尚未登记编制，暂不判断缺口。</div>')+
      (other?'<section class="panel spUnplanned"><h3>未核编岗位</h3><p>仅列在岗人数。部门或岗位未核实时，先到员工档案核对。</p>'+other+'</section>':'')+
      '<small>仅沿用手工登记的原申请号。交办和回执保存在本机，不会发送钉钉消息。</small></section>';
  };

  function carryForm(s){
    const prior=s.priorBudgets;
    if(!isHR()||!prior?.length)return;
    const form=showOp('沿用上月编制','<p>由 '+esc(prior[0].month)+' 带入 '+esc(s.month)+'。只选本月核编人数不变的岗位，有变化的单独登记。已有本月编制的岗位自动跳过。</p>'+
      '<div class="opMembers">'+prior.map((r,i)=>'<label class="opCheck"><input type="checkbox" name="slot" value="'+i+'"><span>'+
        job(r)+' · '+r.capacity+' 人<small>上月依据 · '+esc(r.reference)+'</small></span></label>').join('')+'</div>'+
      '<p id="carryTotal" aria-live="polite">尚未选择岗位</p>'+opField('本月核编依据','reference','','text','maxlength="100"')+
      '<label class="opCheck"><input type="checkbox" name="confirmed" required>已核对本月岗位和人数。原申请继续跟进，不重复建单。</label>',
      '确认登记本月编制',v=>{
        const rows=selected();
        if(!rows.length||rows.length>100)throw Error('请选择 1 至 100 个岗位');
        return {action:'staffing_carry',month:s.month,rows,reference:v.reference,confirmed:true};
      },'已登记本月编制并重新核算岗位缺口');
    const selected=()=>[...form.querySelectorAll('[name=slot]:checked')].map(el=>prior[Number(el.value)]);
    form.oninput=e=>{
      if(e.target.name!=='confirmed')form.elements.confirmed.checked=false;
      const rows=selected();
      $('carryTotal').textContent='已选 '+rows.length+' 个岗位 · 核定编制 '+rows.reduce((n,r)=>n+r.capacity,0)+' 人';
    };
  }

  function showForm(kind,p={}){
    const track=kind==='track', accept=kind==='accept', link=kind==='link';
    const close=kind==='close',follow=kind==='follow';
    const title=track?'交给 HR 跟进':accept?'接收交办':close?'关闭未录用名额':follow?'安排原申请跟进':link?'关联原申请':'登记岗位编制';
    const month=roleView.month;
    const input=(name,label,props='')=>'<label>'+label+'<input name="'+name+'" value="'+esc(name==='requested'?'':p[name]??'')+'" '+props+'></label>';
    const datalist=(id,values)=>'<datalist id="'+id+'">'+[...new Set(values.filter(Boolean))].map(v=>'<option value="'+esc(v)+'"></option>').join('')+'</datalist>';
    let body='';
    if(close||follow){
      body='<p>'+job(p)+' · '+esc(p.requestRef)+'</p>'+
        (close?'<p>关闭 '+(p.remaining-p.waiting)+' 个未录用名额，保留已到岗及已接受录用的名额。关闭后不再选拔新候选人，不撤销外部申请。</p>'+
          '<div class="formFields">'+input('reason','关闭原因与依据','required maxlength="180"')+'</div>':
          '<p>仅登记本月跟进或面试安排，管理层可见。请勿记录简历、联系方式等个人信息。</p>'+
          '<div class="formFields"><label class="span">跟进时间<input name="when" type="datetime-local" min="'+month+'-01T00:00" max="'+monthEnd(month)+'T23:59" required></label>'+
          input('owner','跟进人','required maxlength="32"')+input('note','下一步安排','required maxlength="180"')+'</div>');
    }else if(track||accept){
      body='<p>'+job(p)+' · '+esc(p.requestRef)+'</p><p>申请 '+p.requested+' 人，已到岗 '+p.arrived+' 人，待到岗 '+p.waiting+' 人。</p>'+
        '<p>继续使用这张原申请，入职建档后自动反馈到岗结果。不新增招聘名额，也不发送外部通知。</p>';
    }else{
      const jobs=[...flowState.staffing.plans,...flowState.staffing.unplanned];
      const locked=link?' readonly':'';
      body='<p>'+esc(month)+' · 同岗多张申请共用一份编制。'+(link?'还可关联 '+p.available+' 个名额。':'请核对本月编制及在岗人数。')+'</p>'+
        '<div class="formFields">'+input('department','部门','required maxlength="48" list="spDepts"'+locked)+
        input('role','岗位','required maxlength="48" list="spRoles"'+locked)+
        input('capacity','核定编制（人）','required type="number" min="0" max="9999"'+locked)+
        input('reference','核编依据','required maxlength="100" placeholder="编制表或核准单号"'+locked)+
        '<div class="span"><b>原招聘申请</b><p>'+(link?'请填写已有申请的三项信息。':'无在办申请时，以下三项均可留空。')+'</p></div>'+
        input('requestRef','原申请号','maxlength="60" list="spRefs"'+(link?' required':''))+
        input('requested','需求人数','type="number" min="1" max="9999"')+
        input('due','希望到岗日','type="date" min="'+month+'-01" max="'+monthEnd(month)+'"')+'</div>'+
        datalist('spDepts',jobs.map(x=>x.department))+datalist('spRoles',jobs.map(x=>x.role))+
        datalist('spRefs',(flowState.candidates||[]).map(c=>c.requestRef));
    }
    dialog(title,'<form id="staffingForm">'+body+'<p id="staffingError" role="alert"></p>'+
      '<div class="spButtons"><button id="spCancel" type="button">取消</button><button id="spSave" class="primary">'+
      (track?'确认交办':accept?'确认接收':close?'确认关闭':'保存')+'</button></div></form>');
    const form=$('staffingForm');
    $('spCancel').onclick=()=>$('dialog').close();
    if(!track&&!accept&&!close&&!follow){
      const fields=['requestRef','requested','due'].map(k=>form.elements.namedItem(k));
      if(link){
        for(const field of fields)field.value='';
        fields[1].max=p.available;
      }
      form.oninput=()=>{
        const required=link||fields.some(input=>input.value.trim());
        for(const field of fields)field.required=required;
      };
      form.oninput();
    }
    form.onsubmit=async event=>{
      event.preventDefault();
      const save=$('spSave'),error=$('staffingError');
      if(save.disabled)return;
      const payload={action:track?'staffing_track':'staffing_save',month,requestRef:p.requestRef};
      if(accept)payload.accept=true;
      if(close||follow){
        payload.action=close?'staffing_close':'staffing_follow';
        Object.assign(payload,Object.fromEntries(new FormData(form)));
        if(close)payload.seats=p.remaining-p.waiting;
      }else if(!track&&!accept){
        Object.assign(payload,Object.fromEntries(new FormData(form)));
        payload.capacity=Number(payload.capacity);
        payload.requested=Number(payload.requested);
      }
      save.disabled=true;
      error.textContent='';
      try{await saveModule(payload,track?'已交给 HR 跟进':accept?'已接收原申请':follow?'已登记跟进安排':close?'已关闭未录用名额':'已保存本月岗位编制')}
      catch(err){error.textContent=err.message;save.disabled=false}
    };
  }

  window.bindStaffing=()=>{
    const panel=$('staffingPanel');
    if(!panel)return;
    panel.onclick=event=>{
      const el=event.target.closest('button');
      if(!el)return;
      if(el.dataset.applicant&&isHR())return openHR('hiring',el.dataset.applicant,true);
      const {planAction:kind,index}=el.dataset;
      const s=flowState.staffing;
      if(kind==='carry')return carryForm(s);
      const p=(kind==='prefill'?s.unplanned:kind==='link'?s.plans:s.requests)[index];
      if(kind==='recruit'&&isHR())return startRecruitment(p.requestRef);
      if(kind)showForm(kind,p);
    };
  };
})();

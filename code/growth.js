'use strict';
// 按员工主键、生效月取最后一条核实资料。此前沿用原始档案，不能把新部门倒填到旧月份。
function positionRecordAt(p, month) {
  if (!month || (p.joined && month < p.joined.slice(0, 7))) return null;
  return (p.positions || []).reduce((best, row) =>
    row.month <= month && (!best || best.month < row.month) ? row : best, null) || p;
}
function departmentAt(p, month) { return positionRecordAt(p, month)?.department || '' }
function positionAt(p, month) { return positionRecordAt(p, month)?.role || '' }

const growthPanel = (() => {
  const months = analyticsMonths;
  const isHR = () => roleView.role === 'hr';
  const available = p => months.filter(m => p.joined && m >= p.joined.slice(0, 7) && (!p.exitMonth || m < p.exitMonth) && (!p.visibleMonths || p.visibleMonths.includes(m)));
  const candidateFor = p => isHR() && p.candidate &&
    flowState.candidates?.find(c => c.id === p.candidate && (!c.employee || c.employee === p.employee));
  const action = (key, title, ref='') =>
    '<button type="button" class="careerAction" data-career-action="'+key+'" data-ref="'+esc(ref)+'">'+esc(title)+'</button>';
  const formatPeriod = period => ({'2026-H1':'2026 年上半年','2026-H2':'2026 年下半年','2026':'2026 年度'})[period] || period;

  function render(p, month) {
    const hr = isHR(), self = roleView.role === 'employee';
    const items = [], missing = [];
    const add = (date, title, detail, key, ref='', sort=date) =>
      items.push({date, title, detail, key, ref, sort:sort || ''});
    const c = candidateFor(p);
    if (hr) {
      if (c) {
        const date = k => c.events?.find(e=>e.action===k)?.at?.slice(0,10) || '';
        add(date('apply'), '招聘登记', [c.source, c.requestRef ? '原申请 '+c.requestRef : '原申请号暂无记录'].filter(Boolean).join(' · '), 'hire');
        if (c.interview || date('interview')) add(date('interview'), '面试', '查看招聘办理记录', 'hire');
        else missing.push('面试');
        if (c.offer) add(date('offer'), '确认录用', c.offer, 'hire');
        else missing.push('录用单');
      } else missing.push('招聘与面试');
    }
    if (p.joined) add(p.joined, '入职建档', p.number ? '工号 '+p.number : '入职资料', 'joined');
    else missing.push('入职日期');
    for (const pos of p.positions || []) {
      if (pos.carried || pos.month > month) continue;
      add(pos.effective || pos.month, '部门与岗位生效', [pos.department, pos.role].filter(Boolean).join(' · '), 'position', pos.month);
    }
    if (!p.positions?.some(x=>x.month<=month)) missing.push('岗位变更');
    for (const a of p.assignments || []) {
      if (a.month > month) continue;
      add(a.effective || a.month, '考核人变更', a.owner || '已调整', 'owner', a.month);
    }
    if (!p.assignments?.some(x=>x.month<=month)) missing.push('考核人变更');
    (p.training || []).forEach((t,i) => { if (t.day.slice(0,7)<=month) add(t.day, '完成培训', t.course, 'training', i) });
    if (!p.training?.length) missing.push('培训');
    const noReview = [];
    for (const m of available(p)) {
      if (m > month) continue;
      const r = reviewAt(p, m);
      const legacy = !self && p.legacy && m==='2026-11' && p.legacyScores?.[0];
      if (!r && !legacy) { if (hr) noReview.push(m); continue }
      const published = r?.stage === 'published';
      const status = published ? '已发布' : self ? '未发布' : r?.stage==='reviewed' ? '已复核' : legacy ? '考评草稿' :
        ({planned:'已设目标', scored:'待复核', reviewed:'已复核'})[r?.stage] || '月度记录';
      add(m, '月度考评', status, 'review', m, m+'-31');
    }
    for (const row of p.periods || []) {
      if (self && row.stage !== 'published' && !row.published) continue;
      const end = row.period === '2026-H1' ? '2026-06-30' : '2026-12-31';
      if (end.slice(0,7)>month) continue;
      add(formatPeriod(row.period), '独立考评', self ? '已发布' : '已审核', 'period', row.period, end);
    }
    if (!items.some(x=>x.key==='review'||x.key==='period')) missing.push('历次考评');
    const nodes = items.sort((a,b)=>b.sort.localeCompare(a.sort)).map(i =>
      '<li><button type="button" class="careerNode" data-career-action="'+i.key+'" data-ref="'+esc(i.ref)+'">'+
      '<span>'+esc(i.date || '日期未记录')+'</span><span><b>'+esc(i.title)+'</b><small>'+esc(i.detail)+'</small></span>'+
      '<span aria-hidden="true">›</span></button></li>').join('');
    const noData = missing.length ? '<p>暂无记录 · '+missing.map(esc).join('、')+'</p>' : '';
    const fill = noReview.length ? '<div class="careerFoot">月考暂无记录 '+noReview.map(m=>action('review', '办理 '+m, m)).join('')+'</div>' : '';
    const position = positionRecordAt(p, month);
    const canRecord = hr && available(p).some(m=>!p.positions?.some(x=>x.month===m));
    return '<section class="career" data-career-person="'+esc(p.employee)+'" data-month="'+esc(month)+'">'+
      '<div class="careerHead"><small>'+esc(month)+' · '+(position && position !== p ? '按生效月显示' : '原始档案')+'</small>'+
      (canRecord ? action('change', '登记部门与岗位') : '')+'</div>'+
      '<dl><div><dt>部门</dt><dd>'+esc(departmentAt(p,month)||'暂无记录')+'</dd></div><div><dt>岗位</dt><dd>'+esc(positionAt(p,month)||'暂无记录')+'</dd></div></dl>'+
      '<details><summary>成长时间线 <small>'+items.length+' 条</small></summary><ol>'+nodes+'</ol>'+noData+fill+'</details></section>';
  }

  function positionForm(p, m) {
    const choices = available(p).filter(month=>!(p.positions || []).some(pos=>pos.month === month));
    if (!isHR() || !choices.length) return;
    const initial = choices.includes(m) ? m : '';
    dialog('登记部门与岗位', '<form id="flowForm"><div class="formIntro">'+esc(p.name)+' · '+esc(p.number)+
      '<br>仅登记已核实的演示资料。自选定月份起生效，入职当月从入职日起算。每月只可登记一次，不改变考核人、计分方案或原始档案。</div>'+
      '<div class="formFields"><label class="span">生效月<select name="month" required>'+
      '<option value="">请选择已核实的月份</option>'+choices.map(t=>'<option value="'+t+'" '+(initial===t?'selected':'')+'>'+t+'</option>').join('')+'</select></label>'+
      '<label>部门<input name="department" required maxlength="48"></label><label>岗位<input name="role" required maxlength="48"></label>'+
      '<label class="span">核实依据<input name="reference" required maxlength="100" placeholder="填写演示材料名称或单号"></label></div>'+
      '<p id="formError" role="alert" hidden></p><div class="formActions"><button id="cancelPosition" type="button">取消</button>'+
      '<button type="submit" class="primary">确认登记</button></div></form>');
    const form=$('flowForm');
    const reflect = () => {
      const month=form.elements.month.value;
      form.elements.department.value=departmentAt(p, month);
      form.elements.role.value=positionAt(p, month);
    };
    reflect();
    form.elements.month.onchange=reflect;
    $('cancelPosition').onclick=()=>$('dialog').close();
    form.onsubmit=async e=>{
      e.preventDefault();
      if(sending || !isHR()) return;
      const request={action:'position', employee:p.employee, ...Object.fromEntries(new FormData(form))};
      const error=$('formError'), inputs=[...form.elements, $('close')];
      sending=true; error.hidden=true;
      for (const el of inputs) el.disabled=true;
      try{
        flowState=await flowApi(request);
      }catch(err){
        error.hidden=false;error.textContent=err.message;return;
      }finally{
        sending=false;
        for (const el of inputs) el.disabled=false;
      }
      $('dialog').close();
      await changeMonth(request.month,'employees',p.employee);
      toast('已保存 '+request.month+' 的部门与岗位');
    };
  }

  document.addEventListener('click', async e=>{
    const button=e.target.closest('button[data-career-action]');
    const section=button?.closest('[data-career-person]');
    if (!section || sending) return;
    const p=flowState.people?.find(x=>x.employee===section.dataset.careerPerson);
    if(!p) return;
    const k=button.dataset.careerAction, ref=button.dataset.ref;
    const show=(title,rows)=>dialog(title,kv([['员工',p.name],['工号',p.number],...rows]));
    if(k==='change') return positionForm(p,section.dataset.month);
    if(k==='hire'){
      const c=candidateFor(p);
      if(c) await openHR('hiring', c.id, true);
    }else if(k==='review' && available(p).includes(ref)){
      if(roleView.role==='employee'){
        const r=reviewAt(p,ref);
        const visible=r?.stage==='published';
        return show('月度考评',[['考核月',ref],['结果',visible ? r.score+' 分' : '未发布']]);
      }
      await changeMonth(ref, 'reviews', p.employee);
    }else if(k==='joined'){
      return show('入职档案',[['入职日期',p.joined],['档案编号',p.employee],['岗位',positionAt(p,p.joined?.slice(0,7))||'暂无记录']]);
    }else if(k==='position'){
      const item=p.positions?.find(x=>x.month===ref);
      if(item) show('部门与岗位',[['生效日期',item.effective||item.month],['部门',item.department],['岗位',item.role],
        ...(isHR()?[['核实依据',item.reference],['登记时间',item.at]]:[])]);
      return;
    }else if(k==='owner'){
      const item=p.assignments?.find(x=>x.month===ref);
      if(item) show('考核人变更',[['生效日期',item.effective||item.month],['考核人',item.owner],
        ...(isHR()?(item.history||[]).map(h=>[h.at,h.previous+' → '+h.owner]):[])]);
      return;
    }else if(k==='training'){
      const t=p.training?.[Number(ref)];
      if(t) show('培训记录',[['完成日期',t.day],['课程',t.course],...(isHR()?[['登记记录',t.note]]:[])]);
      return;
    }else if(k==='period'){
      const r=p.periods?.find(x=>x.period===ref);
      if(r && (roleView.role!=='employee'||r.stage==='published'||r.published))
        show('独立考评结果',[['考核期间',formatPeriod(ref)],['分数',r.score],...(isHR()?[
          ['审核人',r.reviewer],['方案版本',r.rule],['依据',r.reference],['导入行',r.row]]:[])]);
      return;
    }
    const target=$('archive');
    if(target){ target.tabIndex=-1;target.focus({preventScroll:true});target.scrollIntoView({block:'start'}) }
  });
  return render;
})();

'use strict';
const periodNames={'2026-H1':'上半年','2026-H2':'下半年','2026':'全年'};
function assignmentMonths(p,month){
  const next=(p.assignments||[]).map(a=>a.month).filter(m=>m>month).sort()[0];
  return analyticsMonths.filter(m=>m>=month&&(!next||m<next)&&(!p.exitMonth||m<p.exitMonth));
}
function archivePanels(p,emp){
  const hr=roleView.role==='hr', self=roleView.role==='employee';
  const results=(p.periods||[]).filter(r=>!self||r.published||r.stage==='published');
  const lines=Object.entries(periodNames).map(([id,label])=>{
    const row=results.find(r=>r.period===id);
    if(!row)return '<div class="annualCell"><span>'+label+'</span><b>—</b><small>'+(id==='2026-H1'&&p.joined>'2026-06-30'?'未入职':'暂无结果')+'</small></div>';
    return '<div class="annualCell"><span>'+label+'</span><b>'+esc(row.score)+'</b><small>'+(self?'已发布':'已审核')+(hr && row.reviewer?' · '+esc(row.reviewer):'')+'</small></div>';
  }).join('');
  const details=hr&&results.length?'<details><summary>查看依据与方案版本</summary>'+results.map(r=>
    '<div class="history">'+pair('2026 年'+esc(periodNames[r.period]),r.rule)+pair('审核人',r.reviewer)+pair('依据',r.reference)+pair('导入记录',r.batch+' · 第 '+r.row+' 行')+'</div>').join('')+'</details>':'';
  const half='<section class="archiveBlock"><div class="row"><h3>半年与年度考评</h3>'+ (hr?btn('importPeriod','导入已审结果','link'):'')+'</div>'+
    '<div class="annualGrid">'+lines+'</div><small>2026 年 · 独立导入已审结果，不取月均分。</small>'+details+'</section>';
  const training=[...(p.training||[])].sort((a,b)=>(b.day||'').localeCompare(a.day||''));
  const learn=emp?'<section class="archiveBlock"><div class="row"><h3>培训记录 · '+training.length+'</h3>'+ (hr?btn('addTraining','登记培训','link'):'')+'</div>'+
    (training.length?training.map(t=>textBox((t.day||'日期未记录')+' · '+t.course, hr&&t.note?t.note:'已完成')).join(''):'<p class="explain">还没有培训记录。</p>')+'</section>':'';
  const versions=hr?p.sheetHistory?.[0]?.versions||[]:[];
  const audit=versions.length?'<details><summary>表格同步记录 · '+versions.length+' 次</summary>'+[...versions].reverse().map(v=>
    '<div class="history">'+pair('第 '+v.version+' 版 · '+esc(v.at),v.score+' 分')+
    pair('方案',v.rule)+pair('销售实绩 / 目标',money(v.values[1])+' / '+money(v.values[0]))+pair('回款实绩 / 目标',money(v.values[3])+' / '+money(v.values[2]))+
    pair('月度经营','第 '+v.salesRow+' 行 · '+v.code)+pair('人员映射','第 '+v.peopleRow+' 行 · '+v.owner)+pair('同步编号',v.batch)+'</div>').join('')+'</details>':'';
  const changes=(hr?p.assignments||[]:[]).map(a=>'<details><summary>考核人变更 · '+esc(a.effective)+' 生效</summary>'+
    (a.history||[]).map(h=>'<div class="history">'+pair(esc(h.previous)+' → '+esc(h.owner),h.at)+'<small>'+esc(h.reason)+'</small></div>').join('')+'</details>').join('');
  const selected=roleView.month;
  const assign=hr&&emp&&selected&&selected>'2026-11'&&p.joined&&p.joined.slice(0,7)<selected&&
    (!p.exitMonth||selected<p.exitMonth)&&
    !(flowState.reviews||[]).some(r=>r.employee===p.employee&&assignmentMonths(p,selected).includes(r.month))
    ?btn('assignOwner','调整 '+selected+' 考核人','link'):'';
  return audit+half+changes+assign+learn;
}
async function periodRequest(path,body='',batch=''){
  const response=await demoFetch('/period-'+path,{method:'POST',headers:{'X-HR-Demo':'1','X-Batch':batch},body});
  const result=await response.json();
  if(!response.ok)throw Error(result.message||'导入失败，请核对工作簿');
  return result;
}
function periodImport(person){
  if(roleView.role!=='hr')return;
  dialog('导入半年与年度考评','<p class="explain">支持 2026 年上半年、下半年及年度的独立结果。使用虚构样表，按工号与姓名核对，仅接受标为「已审核」的行。</p>'+
    '<a href="/periods.xlsx" download="已审核考评_虚构样表.xlsx">下载虚构样表（含两位同名员工）</a>'+
    '<p class="explain">同人同期间，已存的相同结果将跳过，有冲突则整批停止。上传后先预览，再确认保存。</p>'+
    '<input id="periodFile" type="file" accept=".xlsx" hidden>'+btn('periodPick','选择 Excel 预览','wide primary')+
    '<p id="periodError" class="explain" role="alert"></p><div id="periodPreview"></div>');
  const preview=$('periodPreview'),error=$('periodError'),pick=$('periodPick'),modal=$('dialog');
  let token='';
  const cancel=()=>{if(token)periodRequest('cancel','',token).catch(()=>{});token=''};
  modal.addEventListener('close',cancel,{once:true});
  pick.onclick=()=>$('periodFile').click();
  $('periodFile').onchange=async e=>{
    const f=e.target.files[0];e.target.value='';if(!f)return;
    cancel();preview.innerHTML='';error.textContent='';
    if(f.size>2097152||!f.name.toLowerCase().endsWith('.xlsx')){error.textContent='请选择 2 MB 以内的 xlsx 文件';return}
    pick.disabled=true;pick.textContent='正在核对…';
    try{
      const resp=await periodRequest('preview',f);
      token=resp.batch;if(!preview.isConnected||!modal.open){cancel();return}
      preview.innerHTML='<h3>新增 '+resp.added+' 条 · 跳过 '+resp.skipped+' 条</h3><div class="periodPreviewList">'+resp.rows.map(r=>
        '<div class="history">'+pair(esc(r.name)+' · '+esc(r.number)+' · '+esc(periodNames[r.period]),r.score+' 分')+
        '<small>第 '+r.row+' 行 · '+esc(r.reviewer)+' · '+esc(r.rule)+' · '+esc(r.reference)+'</small></div>').join('')+'</div>'+
        btn('periodConfirm',resp.added?'确认入档 '+resp.added+' 条':'全部已入档，关闭','primary wide');
      $('periodConfirm').onclick=async()=>{
        if(!resp.added){modal.close();return}
        if(sending)return;
        const batch=token;token='';sending=true;
        $('close').disabled=pick.disabled=$('periodConfirm').disabled=true;
        try{
          const saved=await periodRequest('confirm','',batch);
          flowState=saved;modal.close();sending=false;
          const key=person?.employee||saved.people.find(x=>x.number===resp.rows[0].number)?.employee;
          await openHR('employees',key,true);
          toast('已入档 '+saved.result.added+' 条，跳过 '+saved.result.skipped+' 条');
        }catch(err){error.textContent=err.message+'，请重新预览';preview.innerHTML=''}
        finally{sending=false;$('close').disabled=pick.disabled=false}
      };
    }catch(err){error.textContent=err.message}
    finally{pick.disabled=false;pick.textContent='重新选择文件'}
  };
}
function trainingForm(p,assign=false){
  if(roleView.role!=='hr')return;
  const original=flowState.people.find(x=>x.employee===p.employee);
  const month=roleView.month,previous=ownerAt(original,month);
  if(assign){
    const affected=assignmentMonths(original,month).filter(m=>original.eligibleMonths?.[m]);
    const warning=affected.length?'<p class="rsConflict">变更后请重新核对 '+affected.join('、')+' 应考名单。原表考核人保留，确认新版名单后更新。</p>':'';
    dialog('调整考核人','<form id="flowForm"><div class="formIntro">'+esc(p.name)+' · '+esc(p.number)+'<br>'+month+'-01 生效，保留上月归属。设置目标后将锁定考核关系。</div>'+warning+
      '<div class="formFields"><label>当前考核人<input value="'+esc(previous)+'" readonly></label><label>新考核人<input required maxlength="32" name="owner"></label>'+
      '<label class="span">变更原因<textarea required name="reason" maxlength="160"></textarea></label></div><p id="formError" role="alert" hidden></p>'+
      '<div class="formActions">'+btn('cancelEdit','取消')+'<button class="primary" type="submit">确认变更</button></div></form>');
  }else dialog('登记培训','<form id="flowForm"><div class="formIntro">'+esc(p.name)+' · '+esc(p.number)+' · '+esc(p.role)+'</div><div class="formFields">'+
    '<label>课程名称<input required name="course" maxlength="60"></label><label>完成日期<input required type="date" name="day" min="'+esc(p.joined>'2026-01-01'?p.joined:'2026-01-01')+'" max="'+monthEnd(analyticsMonths.at(-1))+'"></label>'+
    '<label class="span">培训记录<textarea required name="note" maxlength="300" rows="3"></textarea></label></div>'+
    '<p id="formError" role="alert" hidden></p><div class="formActions">'+btn('cancelEdit','取消')+'<button type="submit" class="primary">保存培训记录</button></div></form>');
  bind('cancelEdit',()=>$('dialog').close());
  const form=$('flowForm');
  form.onsubmit=async e=>{
    e.preventDefault();if(sending)return;
    const inputs=Object.fromEntries(new FormData(form));
    sending=true;$('close').disabled=true;for(const el of form.elements)el.disabled=true;
    try{
      flowState=await flowApi({action:assign?'assign':'training',month,previous,employee:p.employee,...inputs});
      $('dialog').close();sending=false;
      await openHR('employees',p.employee,true);
      toast(assign?'已更新 '+month+' 考核人':'培训记录已保存');
    }catch(err){$('formError').hidden=false;$('formError').textContent=err.message}
    finally{sending=false;$('close').disabled=false;for(const el of form.elements)el.disabled=false}
  };
}
$('dialog').addEventListener('cancel',e=>{if(sending)e.preventDefault()});
if($('issues'))$('issues').onclick=()=>{if(data)explainBatch()};

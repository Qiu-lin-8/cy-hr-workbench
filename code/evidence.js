'use strict';

// Render the existing batch and its recorded rule hits. No model calls or changes to the records.
function explainBatch(){
  if(!data?.rows)return dialog('待核对清单','<p class="explain">当前没有月报，请先导入数据。</p>');
  const batch=data;
  const rows=batch.rows.filter(r=>r.issues.length);
  const heading=esc(batch.month)+' · '+esc(batch.origin)+' · 本地规则核查';
  if(!rows.length){
    const pending=batch.rows.filter(r=>!r.reviewed).length;
    return dialog('待核对清单','<div class="evBatch"><small>'+heading+'</small>'+
      '<div class="evClear"><b>本批未发现规则异常</b><p>共 '+batch.rows.length+' 条记录，'+
      (pending?'其中 '+pending+' 条仍需人工复核。':'均已在本批次标记复核。')+'</p></div></div>');
  }

  const counts=new Map(), aliases=new Map();
  let total=0;
  for(const row of rows){
    if(row.emp&&!aliases.has(row.emp))aliases.set(row.emp,'E'+String(aliases.size+1).padStart(3,'0'));
    for(const problem of row.issues){
      counts.set(problem,(counts.get(problem)||0)+1);
      total++;
    }
  }
  const sorted=[...counts].sort((a,b)=>b[1]-a[1]);
  const aggregate=rows.length+' 条待查记录 · '+total+' 项异常';
  const caveat='按记录统计。同一条记录可能有多项异常，同一处错填也可能影响多行。';
  const line=nums=>nums.length?'第 '+nums.join('、')+' 行':'无匹配';
  const origin=r=>'人员映射 '+line(r.peopleRow?[r.peopleRow]:[])+'　·　月度经营 '+line(r.salesRows);
  const alias=r=>aliases.get(r.emp)||'无工号';
  const metrics=['销售目标','销售实绩','回款目标','实际回款'];
  const guidance={
    '原表得分格式有误':'请核对 G 列原始分数，按 0 到 100 分填写，最多两位小数。未取得原表分数时留空。',
    '试算分与原表得分不一致':'请核对同一考核月的结算依据、目标和实绩，检查权重、单项封顶与取整方式。差异核清前不能复核。',
    '编号未匹配人员':'核对当月花名册和业务员编号，确认归属后再补充映射。',
    '缺经营记录':'查当月经营表是否漏行或填错业务员编号。未查明前保留缺失。',
    '缺业务员编号':'从业务员名册核实编号，并确认与工号一一对应。',
    '工号重复':'对照当月档案核实每条映射，避免同一员工重复计入。',
    '一号对应多人':'核对业务员编号的当月归属，区分转岗和错填。',
    '经营记录重复':'核实是否混入明细与汇总，按已确认口径整理为一人一月一行。',
    '缺少工号':'按人事档案补齐工号，保留前导零。',
    '缺少姓名':'从当月人事档案按工号核对姓名。',
    '缺少考核人':'核对当月考核关系，确认该员工的考核人。'
  };
  function advice(problem){
    if(guidance[problem])return guidance[problem];
    if(problem.endsWith('格式有误'))return '核对原始金额和单位，按元填写，最多保留两位小数。';
    if(problem.endsWith('须大于零'))return '查当月批准的目标值。无有效目标时请先确认适用规则。';
    if(problem.endsWith('为负，需核实'))return '对照退款、冲销和入账月份，核实负数的处理口径。';
    return '对照原始报表补齐凭据。仅在确认实际为零时填 0。';
  }
  function evidence(r,problem){
    if(problem==='原表得分格式有误'||problem==='试算分与原表得分不一致'){
      const original='月度经营 G'+r.salesRows[0]+' 原值「'+r.referenceScore+'」';
      if(r.scoreDelta==null)return original;
      return original+' · 试算 '+r.score+' 分 · 差额（试算减原表）'+(Number(r.scoreDelta)>0?'+':'')+r.scoreDelta+' 分';
    }
    const i=metrics.findIndex(name=>problem.includes(name));
    if(i>=0)return metrics[i]+'原值「'+(r.values[i]||'空白')+'」';
    if(problem==='经营记录重复')return '同一编号命中 '+r.salesRows.length+' 行，未合并金额';
    if(problem==='缺少工号'||problem==='缺少姓名'||problem==='缺少考核人'||problem==='缺业务员编号')
      return problem.replace(/^缺少?/,'')+'原值「空白」';
    if(problem==='工号重复'||problem==='一号对应多人'){
      const field=problem==='工号重复'?'emp':'code';
      return '人员映射 '+line(rows.filter(x=>x.peopleRow&&x[field]===r[field]).map(x=>x.peopleRow))+' 使用同一编号';
    }
    return problem==='缺经营记录'?'经营表没有与该编号对应的明细':'人员表没有与该编号对应的工号';
  }
  const summary=sorted.map(([problem,n])=>'<span>'+esc(problem)+' <b>'+n+'</b></span>').join('');
  const cards=rows.map(r=>'<article><div class="evHead"><div><b>'+esc(r.name||(r.peopleRow?'姓名缺失':'未匹配人员'))+
    '</b> <small>'+esc(alias(r))+'</small></div><button type="button" data-ev-key="'+esc(r.key)+'">定位记录 ›</button></div>'+
    '<div class="evId">工号 '+esc(r.emp||'缺失')+'　·　业务员编号 '+esc(r.code||'缺失')+'</div>'+
    '<small>'+esc(origin(r))+'</small>'+r.issues.map(problem=>
      '<div class="evReason"><b>'+esc(problem)+'</b><span>'+esc(evidence(r,problem))+'</span><p>'+
      esc(advice(problem))+'</p></div>').join('')+'</article>').join('');

  dialog('待核对清单','<section id="evBatch" class="evBatch"><small>'+heading+'</small>'+
    '<div class="evHead"><strong>'+aggregate+'</strong><button type="button" id="evDownload">下载脱敏清单</button></div>'+
    '<div class="evSummary">'+summary+'</div><p class="evNote">'+caveat+'</p>'+
    '<div class="evCards" tabindex="0" aria-label="逐条核查依据">'+cards+'</div>'+
    '<p class="evNote">下载仅含工号代号、源行、异常和核查建议。请人工核实原表后重新导入。</p></section>');

  const valid=()=>{
    if(data===batch)return true;
    explainBatch();
    return false;
  };
  $('evBatch').querySelector('.evCards').onclick=e=>{
    const button=e.target.closest('[data-ev-key]');
    if(!button||!valid())return;
    selected=Number(button.dataset.evKey);
    filter='flag';
    $('search').value='';
    $('dialog').close();
    render();
    const row=$('rows').querySelector('tr.chosen');
    row?.focus({preventScroll:true});
    (innerWidth<991?$('detail'):row)?.scrollIntoView({block:'nearest'});
  };
  $('evDownload').onclick=()=>{
    if(!valid())return;
    // Export an allowlist only. Raw IDs, names, reviewer names and cell contents stay in this view.
    const txt=[batch.month+' 待核对清单',aggregate,caveat,'工号代号仅用于本批核对，按首次出现顺序生成。',
      ...sorted.map(([problem,n])=>problem+' × '+n)];
    for(const r of rows){
      txt.push('',alias(r)+'　'+origin(r),...r.issues.map(problem=>'• '+problem+'　'+advice(problem)));
    }
    const link=document.createElement('a');
    link.href=URL.createObjectURL(new Blob(['\ufeff'+txt.join('\r\n')],{type:'text/plain;charset=utf-8'}));
    link.download='待核对清单_'+batch.month+'.txt';
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),3000);
  };
}

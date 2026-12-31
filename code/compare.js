'use strict';

// Compare within a month by employee number only. Never pair two rows by name or row position.
function replacementRows(before,after){
  const groups=new Map(), items=[];
  const single=(kind,old,row)=>items.push({kind,old,row,changes:[]});
  if(!before||before.month!==after.month){
    after.rows.forEach(r=>single('incoming',null,r));
    return items;
  }
  for(const [index,batch] of [before,after].entries()){
    for(const r of batch.rows){
      if(!r.emp){single('uncertain',index?null:r,index?r:null);continue}
      if(!groups.has(r.emp))groups.set(r.emp,[[],[]]);
      groups.get(r.emp)[index].push(r);
    }
  }
  const labels=['销售目标','销售实绩','回款目标','实际回款'];
  // Normalize only valid decimal formatting, never turn a blank cell into zero.
  const numeric=s=>/^[0-9]{1,12}(\.[0-9]{1,2})?$/.test(s)?Number(s):s;
  for(const [left,right] of groups.values()){
    // A duplicate business row is deliberately not aggregated by core. Its blank
    // values therefore cannot be interpreted as empty cells or unchanged figures.
    if(left.length>1||right.length>1||[...left,...right].some(r=>r.salesRows.length>1)){
      left.forEach(r=>single('uncertain',r,null));
      right.forEach(r=>single('uncertain',null,r));
      continue;
    }
    const [old]=left,[row]=right;
    if(!old||!row){single(row?'added':'missing',old,row);continue}
    const changes=[];
    for(const [key,label] of [['name','姓名'],['code','业务员编号'],['owner','考核人']]){
      if(old[key]!==row[key])changes.push([label,old[key],row[key]]);
    }
    const fields=r=>[...r.values,r.referenceScore??null,r.score,r.scoreDelta??null];
    const previous=fields(old),next=fields(row);
    [...labels,'原表得分','试算分','试算减原表'].forEach((label,i)=>{
      if(numeric(previous[i])!==numeric(next[i]))changes.push([label,previous[i],next[i]]);
    });
    const ambiguous=old.name!==row.name||!row.name||[old,row].some(r=>r.issues.includes('一号对应多人'));
    const different=changes.length||old.issues.join('|')!==row.issues.join('|');
    items.push({kind:ambiguous?'uncertain':different?'changed':'same',old,row,changes});
  }
  return items;
}

async function previewReplacement(file){
  if(busy||switching||roleView.role!=='hr')return toast('请在 HR 视角完成当前操作后再导入');
  const current=data,batch=activeBatch,token=viewToken;
  const valid=()=>current===data&&batch===activeBatch&&token===viewToken&&roleView.role==='hr'&&!busy&&!switching;
  dialog('核对新月报','<p id="replaceLoading" role="status">正在读取工作簿，当前月报保持不变…</p>');
  const loading=$('replaceLoading'),modal=$('dialog');
  let next;
  try{
    const response=await demoFetch('/import-preview',{method:'POST',headers:{'X-HR-Demo':'1'},body:file});
    next=await response.json();
    if(!response.ok||!next?.rows?.length)throw Error(next?.message||'未读到有效的月报记录');
  }catch(e){
    if(modal.open&&loading.isConnected){
      modal.close();
      toast(e.message==='Failed to fetch'?'未连接本机服务，当前月报未变更':e.message);
    }
    return;
  }
  if(!modal.open||!loading.isConnected)return;
  if(!valid()){modal.close();return toast('视角或批次已变化，请重新选择文件')}

  const comparable=current?.month===next.month;
  const items=replacementRows(current,next);
  const labels={changed:'有变更',added:'新增',missing:'新表缺少',uncertain:'待辨认',same:'未变',incoming:'新表记录'};
  const types=comparable?['changed','added','missing','uncertain','same']:['incoming'];
  const counts=Object.fromEntries(types.map(k=>[k,items.filter(x=>x.kind===k).length]));
  const issues=b=>b.rows.reduce((n,r)=>n+r.issues.length,0);
  const flags=next.rows.filter(r=>r.issues.length).length;
  const reviewed=current?.rows.filter(r=>r.reviewed).length||0;
  const change=comparable?issues(next)-issues(current):0;
  const summary=comparable?'异常 '+issues(current)+' → '+issues(next)+' 项（'+
    (change>0?'增加 '+change:change<0?'减少 '+(-change):'总数不变')+'）':'新表异常 '+issues(next)+' 项';
  const source=b=>esc(b.month)+' · 销售 '+b.weight+'% / 回款 '+(100-b.weight)+'%';
  const caption=comparable?'按唯一工号核对。行次调整不计变更。':
    current?'跨月不可比，仅列新表。不会按姓名推断人员增减。':'当前没有月报，仅预览新表。';
  const filters=types.map(k=>'<button type="button" data-replace-filter="'+k+'"'+(counts[k]?'':' disabled')+
    '>'+labels[k]+' <b>'+counts[k]+'</b></button>').join('');
  dialog('更换月报前核对','<section id="replacePreview">'+
    '<p class="rpFile">'+esc(file.name)+'</p>'+
    (current?'<div class="rpSource"><span>当前</span>'+source(current)+'</div>':'')+
    '<div class="rpSource"><span>新表</span>'+source(next)+'</div>'+
    '<div class="rpSummary"><strong>'+summary+'</strong><span>新表 '+flags+' 条待查 · 异常行不能复核</span></div>'+
    '<p class="rpNote">'+caption+(counts.uncertain?' 编号不明、映射冲突或经营记录重复时请查原表。':'')+'</p>'+
    '<div class="rpFilters" role="group" aria-label="按记录筛选">'+filters+'</div>'+
    '<div id="replaceRows" aria-label="月报核对明细" tabindex="0"></div><div id="replacePages"></div>'+
    '<p class="rpReset">'+(reviewed?'原表 '+reviewed+' 条复核标记将失效，包括未变记录。':'导入后每条记录都需人工复核。')+
    '已保存的考评和发布记录不受影响。</p>'+
    '<div class="rpActions"><button type="button" id="replaceCancel">取消</button>'+
    '<button type="button" class="primary" id="replaceConfirm">确认导入</button></div></section>');

  const cell=v=>v==null||v===''?'空白':esc(v);
  const origin=r=>'人员映射 '+(r.peopleRow?'第 '+r.peopleRow+' 行':'无匹配')+' · 月度经营 '+
    (r.salesRows.length?'第 '+r.salesRows.join('、')+' 行':'无匹配');
  function card({kind,old,row,changes}){
    const r=row||old;
    const from=old&&!row?'原表':row&&!old?'新表':'';
    const title=from?from+' · '+labels[kind]:labels[kind];
    const detail=changes.map(([field,a,b])=>'<div class="rpDiff"><span>'+field+'</span><s>'+cell(a)+
      '</s><span aria-hidden="true">→</span><b>'+cell(b)+'</b></div>').join('');
    const lines=old&&row?'原表 '+origin(old)+'<br>新表 '+origin(row):origin(r);
    const visible=old&&row?'':'<p>考核人 '+cell(r.owner)+(r.salesRows.length===1?
      ' · 销售目标 / 实绩 '+cell(r.values[0])+' / '+cell(r.values[1])+
      ' · 回款目标 / 实绩 '+cell(r.values[2])+' / '+cell(r.values[3]):'')+
      (r.referenceScore!=null?' · 原表得分 '+cell(r.referenceScore):'')+' · 试算 '+esc(r.score??'未计分')+'</p>';
    const removed=old&&row?old.issues.filter(issue=>!row.issues.includes(issue)):[];
    const added=old&&row?row.issues.filter(issue=>!old.issues.includes(issue)):[];
    const remain=old&&row?row.issues.filter(issue=>old.issues.includes(issue)):r.issues;
    const note=(label,list,cls)=>list.length?'<p class="'+cls+'">'+label+' · '+esc(list.join('、'))+'</p>':'';
    return '<article data-replace-kind="'+kind+'" data-replace-emp="'+esc(r.emp)+'"><div class="rpTitle">'+
      '<b>'+esc(r.emp||'无工号')+'　'+esc(r.name||'未匹配')+'</b> '+esc(r.code||'缺业务员编号')+
      '<span>'+title+'</span></div>'+detail+visible+
      note('新增异常',added,'rpWarn')+note('原异常已不再出现',removed,'rpPrior')+
      note(from?from+'异常':'仍有异常',remain,'rpWarn')+
      (old?.reviewed?'<p class="rpWarn">原表已复核，标记不沿用</p>':'')+
      '<small>'+lines+'</small></article>';
  }
  const panel=$('replacePreview'),list=$('replaceRows'),pager=$('replacePages');
  let kind=types.find(k=>counts[k]),page=0;
  const limit=25;
  function show(){
    const rows=items.filter(item=>item.kind===kind);
    for(const button of panel.querySelectorAll('[data-replace-filter]')){
      button.setAttribute('aria-pressed',String(button.dataset.replaceFilter===kind));
    }
    list.innerHTML=rows.slice(page*limit,(page+1)*limit).map(card).join('');
    list.scrollTop=0;
    const pages=Math.ceil(rows.length/limit);
    pager.innerHTML=pages>1?'<button type="button" id="replacePrev" '+(page?'':'disabled')+
      '>上一页</button><span>'+(page+1)+' / '+pages+'</span><button type="button" id="replaceNext" '+
      (page+1===pages?'disabled':'')+'>下一页</button>':'';
  }
  panel.querySelector('.rpFilters').onclick=e=>{
    const btn=e.target.closest('[data-replace-filter]');
    if(!btn)return;
    kind=btn.dataset.replaceFilter;page=0;show();
  };
  pager.onclick=e=>{
    if(e.target.id!=='replacePrev'&&e.target.id!=='replaceNext')return;
    page+=e.target.id==='replaceNext'?1:-1;show();list.focus();
  };
  show();
  $('replaceCancel').onclick=()=>modal.close();
  $('replaceConfirm').onclick=async()=>{
    if(!modal.open||!panel.isConnected)return;
    modal.close();
    if(!valid())return toast('视角或批次已变化，请重新选择文件');
    await request('import',file,'已导入新月报，请核对异常并逐条复核。');
  };
}

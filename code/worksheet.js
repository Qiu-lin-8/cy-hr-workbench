'use strict';
// Retain only opaque handles for edited batches. The server still checks the active HR view.
function rememberBatch(edited){
  keepWork=edited;
  try{
    if(edited&&activeBatch)sessionStorage.setItem('hr.work',JSON.stringify({viewToken,activeBatch}));
    else sessionStorage.removeItem('hr.work');
  }catch{
    if(edited)batchNotice('此浏览器暂时无法记住批次，刷新或关闭前请导出。');
  }
}
function batchNotice(text){
  $('batchNotice').textContent=text;
  $('batchNotice').hidden=false;
}
async function selectReviews(rows,shown){
  if(busy||!data||!rows.length)return;
  const batch=data.batch;
  dialog('核对本批月报','<p id="bulkLoad" role="status">正在核对应考名单与当月档案…</p>');
  const loading=$('bulkLoad');
  let check;
  try{
    const response=await demoFetch('/review-check',{method:'POST',headers:{'X-HR-Demo':'1','X-Batch':batch}});
    check=await response.json();
    if(!response.ok)throw Error(check.message);
  }catch(e){
    loading.textContent=(e.message==='Failed to fetch'?'本机连接中断':e.message)+'。批量复核暂不可用，可继续逐行核查。';
    return;
  }
  if(!loading.isConnected||!$('dialog').open||data?.batch!==batch)return;
  const excluded=rows.filter(r=>check.blocked[r.key]);
  rows=rows.filter(r=>!check.blocked[r.key]);
  const skipped=excluded.length?'<details id="bulkExcluded" '+(!rows.length?'open':'')+'><summary>已排除 '+excluded.length+' 条名单外或资料不符的记录</summary>'+
    excluded.map(r=>'<p>'+esc(r.emp)+' · '+esc(r.name)+' · '+esc(check.blocked[r.key])+'</p>').join('')+'</details>':'';
  dialog('核对本批月报','<section id="bulkPanel"><p class="explain">'+esc(data.month)+' · '+esc(data.origin)+' · 销售 '+data.weight+
    '% / 回款 '+(100-data.weight)+'%。'+(check.version?'按第 '+check.version+' 版应考名单核对':'未导入本月应考名单，仅核对表内数据')+'。筛选结果共 '+shown+' 条，可选 '+rows.length+' 条。</p>'+skipped+
    '<div class="row"><label><input type="checkbox" id="bulkAll"> 选中下方全部</label><span id="bulkCount" aria-live="polite"></span></div>'+
    '<div id="bulkRows">'+rows.map(r=>'<label><input type="checkbox" value="'+r.key+'"><span><b>'+esc(r.name)+' · '+esc(r.emp)+'</b>'+
      '<small>'+esc(r.code)+' · '+esc(r.owner)+' · 经营第 '+r.salesRows[0]+' 行</small>'+
      '<small>销售 '+money(r.values[1])+' / '+money(r.values[0])+' 元</small>'+
      '<small>回款 '+money(r.values[3])+' / '+money(r.values[2])+' 元</small></span>'+
      '<b>'+esc(r.score)+' 分</b></label>').join('')+'</div>'+
    '<p class="explain">请核对实绩和目标后再勾选。仅标记本批表格，不写入考评草稿或发布成绩。</p>'+
    '<div class="actions">'+btn('bulkBack','取消')+btn('bulkOK','确认复核','primary')+'</div></section>');
  const all=$('bulkAll'),boxes=[...$('bulkRows').querySelectorAll('input')],go=$('bulkOK');
  const keys=()=>boxes.filter(x=>x.checked).map(x=>Number(x.value));
  function update(){
    const n=keys().length;
    $('bulkCount').textContent='已选 '+n+' / '+rows.length+' 条';
    go.disabled=n===0;
    all.indeterminate=n>0&&n<rows.length;
    all.checked=n>0&&n===rows.length;all.disabled=!rows.length;
  }
  all.onchange=()=>{boxes.forEach(b=>b.checked=all.checked);update()};
  $('bulkRows').onchange=update;update();
  $('bulkBack').onclick=()=>$('dialog').close();
  go.onclick=()=>{
    const selectedRows=keys();
    if(!selectedRows.length||busy)return;
    $('dialog').close();
    if(batch!==data?.batch||roleView.role!=='hr')return toast('批次或视角已变化，请重新选择');
    request('review-many',JSON.stringify({keys:selectedRows,version:check.version}),'已复核 '+selectedRows.length+' 条月报记录，可导出留存');
  };
}

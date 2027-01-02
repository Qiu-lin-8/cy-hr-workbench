'use strict';
(()=>{
 const num=n=>n==null?'—':Number(n).toLocaleString('zh-CN',{maximumFractionDigits:2});
 const stageName=k=>k==='detached'?'实绩已另行更正':phases[k]||'无计划';
 const sourceRows=rows=>`<div class="lgSource">${rows.map(r=>`<div><b>${esc(r.employee)} · ${esc(r.category)}</b><span>${esc(r.id)} · ${esc(r.region)} / ${esc(r.lead)}</span><span>销售 ${num(r.sales)}　回款 ${num(r.paid)}</span></div>`).join('')}</div>`;
 const version=b=>`<details><summary>第 ${b.version} 版 · ${esc(b.reference)} · ${b.at} · ${b.rows.length} 行</summary>${sourceRows(b.rows)}</details>`;
 function records(book){
   if(!book)return '<p class="explain">该月尚未保存销售实绩单。首次导入可按本月已下达目标的员工核对。</p>';
   return `<div class="lgHead"><h3>已保存 · 第 ${book.version} 版</h3><small>${esc(book.reference)} · ${book.at}</small></div>
    <div class="lgProgress">${book.progress.map(x=>`<button data-lg-review="${esc(x.employee)}" ${x.employee?'':'disabled'}><b>${esc(x.number)}</b><span>${esc(x.disputed?'有疑问待核实':stageName(x.stage))}</span><strong>${x.score==null?'—':x.score+' 分'} ›</strong></button>`).join('')}</div>
    <details><summary>查看来源与历史版本（${1+book.history.length}）</summary>${version(book)+book.history.map(version).join('')}</details>`;
 }
 function check(model){
   const fresh=model.items.filter(x=>!x.reason&&!x.same).length;
   return `<div class="lgHead"><h3>本次核对 · ${model.items.length} 人</h3><span>变更 ${fresh} 人 · 异常 ${model.items.filter(x=>x.reason).length} 人</span></div>
     ${model.omitted.length?`<p class="lgError">更正必须覆盖上版全部工号。缺少 ${model.omitted.map(esc).join('、')}</p>`:''}
     ${model.items.map(x=>`<article class="lgLine ${x.reason?'lgInvalid':''}"><div><b>${esc(x.name||'未匹配')} · ${esc(x.number)}</b><span>${esc(x.owner)} · ${esc(stageName(x.stage))}</span></div>
     <div><span>销售 ${num(x.sales)} / ${num(x.target)}</span><span>回款 ${num(x.paid)} / ${num(x.payTarget)}</span></div>
     <strong>${x.reason?esc(x.reason):x.same?'保留原版':(x.before==null?'待录入':x.before)+' → '+x.score+' 分'}</strong>
     <details><summary>来源 ${x.sources.length} 行</summary>${sourceRows(model.rows.filter(r=>r.employee===x.number))}</details></article>`).join('')}
     ${model.ready?`<label>来源单号<input name="ref" maxlength="48" required placeholder="填写原单或凭证编号"></label>
      <label class="lgConsent"><input type="checkbox" name="checked" required>已核对目标、当月到账及原单。变更人员回到待复核，关联激励和工资记录需按新版本核查。</label>
      <button type="submit" class="primary" id="lgSave">写入 ${fresh} 人考评 · 等待复核</button>`:`<p class="explain">${fresh||model.items.some(x=>x.reason)?'请修正原表或核实员工目标后重新导入。整单尚未写入。':'原表与当前实绩一致，无需重复登记。'}</p>`}`;
 }
 async function send(path,body){
   const response=await demoFetch('/ledger-'+path,{method:'POST',headers:{'X-HR-Demo':'1'},body});
   const result=await response.json();
   if(!response.ok)throw Error(result.message);
   return result;
 }
 function show(){
   if(!flowState||roleView.role!=='hr'||switching||sending)return;
   const month=roleView.month;
   const item=flowState.handoff, incoming=item?.stage==='pending';
   dialog('销售实绩联动 · '+month,`<form id="ledgerForm"><div class="lgIntro"><b>单月经营表 → 销售考评 → 激励核对</b>
    <p>按工号合并品类，核对在岗状态、主管与考核人、销售目标。回款目标取自已保存计划。演示计分按销售 70%、回款 30%，各项封顶 100%。</p>
    <a href="/ledger-example.xlsx" download>下载联动样表（2026 年 12 月）↓</a></div>
    ${item?`<section class="lgInbox"><b>管理层交表 · ${item.count} 行 · ${incoming?'待核对':item.stage==='returned'?'已退回':'已写入考评'}</b>
      <small>${esc(item.at)}</small>
      ${incoming?`<p>请先核对这份交表或退回，期间暂停手动导入。</p>
        <button type="button" id="lgInbox" class="primary">预览并核对</button>
        <details><summary>退回管理层修改</summary>
        <label>退回原因<input id="lgReturnNote" maxlength="80" placeholder="请说明哪项数据需要核实，限 80 字"></label>
        <button id="lgReturn" type="button">确认退回</button></details>`:item.note?'<p>退回原因　'+esc(item.note)+'</p>':''}</section>`:''}
    ${month==='2026-11'?'<p>原 11 月考评请从「表格复核」核对与同步。</p>':`<div class="lgActions"><button type="button" id="lgPick">选择 Excel / CSV</button>
    <input type="file" id="lgFile" hidden accept=".xlsx,.csv">${month==='2026-12'?'<button type="button" id="lgTry">载入联动样表</button>':''}
    <small>最多 1,500 行 · 2 MB · 请保留工号前导零</small></div>`}
    <section id="lgCheck"></section><p id="lgMessage" role="status"></p><section id="lgBooks">${records(flowState.ledger)}</section></form>`);
   const form=$('ledgerForm'),status=$('lgMessage'),box=$('lgCheck'),token=viewToken;
   let ticket='',checking=false;
   const active=()=>form.isConnected&&$('dialog').open&&token===viewToken;
   const lock=busy=>{
     for(const id of ['lgPick','lgTry','lgFile'])if($(id))$(id).disabled=busy||incoming;
     for(const id of ['lgInbox','lgReturn','lgReturnNote'])if($(id))$(id).disabled=busy;
   };
   lock(false);
   const load=async (file,inbox=false)=>{
     if(checking||sending||inbox!==incoming)return;
     checking=true;ticket='';box.replaceChildren();status.textContent='正在核对当月工号、目标与考评版本…';
     lock(true);
     try{
       if(!inbox&&!file)file=await (await fetch('/ledger-example.xlsx')).blob();
       if(file?.size>2097152)throw Error('每个文件最多 2 MB');
       const m=inbox?await send('inbox',JSON.stringify({id:item.id})):await send('preview',file);
       if(!active())return;
       box.innerHTML=check(m);status.textContent='';
       if(m.ready)ticket=m.ticket;
     }catch(e){status.textContent=e.message}
     finally{checking=false;if(active())lock(false)}
   };
   bind('lgInbox',()=>load(null,true));
   bind('lgTry',()=>load());
   bind('lgPick',()=>{$('lgFile').value='';$('lgFile').click()});
   if($('lgFile'))$('lgFile').onchange=e=>{if(e.target.files[0])load(e.target.files[0])};
   form.onclick=e=>{
     const link=e.target.closest('[data-lg-review]');
     if(!link||sending)return;
     $('dialog').close();monthById[link.dataset.lgReview]=month;
     openHR('reviews',link.dataset.lgReview,true);
   };
   async function finish(returning){
     if(checking||sending||!active())return;
     const note=$('lgReturnNote')?.value.trim();
     if(returning){
       if(!incoming)return;
       if(!note){status.textContent='请填写退回原因。';$('lgReturnNote').focus();return}
     }else if(!ticket||!form.elements.checked?.checked)return;
     sending=$('close').disabled=true;lock(true);
     if($('lgSave'))$('lgSave').disabled=true;
     status.textContent=returning?'正在退回…':'正在写入并回读考评…';
     try{
       const next=returning?await send('return',JSON.stringify({id:item.id,note})):
         await send('commit',JSON.stringify({ticket,confirmed:true,reference:form.elements.ref.value}));
       if(returning)signalRecordChange();
       if(viewToken!==token)return;
       flowState=next;
       const repaint=()=>{
         if(viewToken!==token||flowState!==next)return;
         if(['desk','inbox'].includes(viewId))paintDesk();
         else if(viewId==='reviews')listView();
       };
       if(active())$('dialog').addEventListener('close',repaint,{once:true});else repaint();
       if(active()){
         sending=$('close').disabled=false;
         show();
         $('lgMessage').textContent=returning?'已退回管理层，未变更考评。':`已保存第 ${next.result.version} 版，${next.result.changed} 人待复核。点击工号查看考评。`;
         $('lgMessage').scrollIntoView({block:'nearest'});
       }
     }catch(err){status.textContent=err.message+' 请重新载入核对。'}
     finally{sending=$('close').disabled=false;ticket='';if(active())lock(false)}
   }
   bind('lgReturn',()=>finish(true));
   if(incoming)$('lgReturnNote').onkeydown=e=>{if(e.key==='Enter')e.preventDefault()};
   form.onsubmit=e=>{e.preventDefault();finish(false)};
 }
 document.addEventListener('click',async e=>{
   const trigger=e.target.closest('#ledgerImport,[data-ledger-source]');
   if(!trigger||roleView.role!=='hr')return;
   const month=trigger.dataset.ledgerSource;
   if(month&&month!==roleView.month)await changeMonth(month,viewId,chosen[viewId]);
   if(month&&month!==roleView.month)return;
   const token=viewToken,index=seq;
   try{
     const next=await flowApi({action:'read'});
     if(token!==viewToken||index!==seq||sending||switching||$('dialog').open)return;
     flowState=next;show();
   }catch(err){if(token===viewToken)toast(err.message)}
 });
})();

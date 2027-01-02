'use strict';
// Standalone sales scenario. Model inputs are artificial and never written into the appraisal ledger.
(() => {
  const dimensions = {region:'区域',lead:'主管',category:'品类'};
  const areas = ['郑州','豫北','豫东','豫南','豫西'];
  const products = ['炊具','厨房电器','生活电器'];
  const population = [4,3,2,3,3,3,2,2,3,4];
  const openings = [0,1,1,0,0,0,2,0,1,1];
  const months = Array.from({length:14}, (_,i)=>new Date(Date.UTC(2026,i)).toISOString().slice(0,7));
  const wan = n=>(n/10000).toFixed(2);
  const roundMoney = n=>Math.round(n*100)/100;
  const yuan = n=>n.toLocaleString('zh-CN');
  const pct = (n,d)=>d>0?(100*n/d).toFixed(1)+'%':'—';
  const delta = (now,old)=>old>0?(now>old?'+':'')+pct(now-old,old):'—';
  const tone = n=>n<0?'siLoss':'siGain';
  const team = population.map((n,i)=>({
    region:areas[Math.floor(i/2)],lead:'主管 '+String.fromCharCode(65+i),n,open:openings[i]
  }));
  const ledger = new Map();
  function entries(month){
    if(ledger.has(month))return ledger.get(month);
    const [year,m]=month.split('-').map(Number);
    const season=[102,73,95,107,109,123,94,98,102,108,135,116][m-1];
    const rows=[];
    for(const [i,t] of team.entries()){
      for(let p=1;p<=t.n;p++){
        for(const [k,category] of products.entries()){
          const employee='XS-'+String.fromCharCode(65+i)+String(p).padStart(2,'0');
          const target=Math.round(([485,735,365][k]+i*5+p*9)*season*(1+(year-2025)*.05));
          const rate=75+((year*17+m*23+i*13+p*5+k*7)%44)+[5,1,-5,-11,3][Math.floor(i/2)];
          const sales=Math.round(target*rate/100);
          const paid=Math.round(sales*(72+((year+m*17+i*11+p*9+k)%29))/100);
          // One unmapped quota per month, so sales and receipts remain visible without inventing a target.
          const missing=i===0&&p===1&&k===0;
          rows.push({region:t.region,lead:t.lead,employee,category,sales,paid,target:missing?null:target,id:'SIM-'+month.replace('-','')+'-'+employee.slice(3)+'-'+(k+1)});
        }
      }
    }
    ledger.set(month,rows);
    return rows;
  }
  function summarize(rows){
    const people=new Set(),leads=new Set();
    let sales=0,target=0,paid=0,eligibleSales=0,missing=0;
    for(const r of rows){
      people.add(r.employee);leads.add(r.lead);
      sales+=r.sales;paid+=r.paid;
      if(r.target>0){target+=r.target;eligibleSales+=r.sales}
      else missing++;
    }
    const n=people.size;
    const open=team.filter(t=>leads.has(t.lead)).reduce((sum,t)=>sum+t.open,0);
    return {n,open,sales:roundMoney(sales),target:roundMoney(target)||null,eligibleSales:roundMoney(eligibleSales),missing,paid:roundMoney(paid),per:n?sales/n:0};
  }
  function slice(month,filter){
    return entries(month).filter(r=>Object.entries(filter).every(([k,value])=>!value||r[k]===value));
  }
  function compare(month,filter){
    const rows=slice(month,filter);
    const previous=(Number(month.slice(0,4))-1)+month.slice(4);
    return {rows,now:summarize(rows),old:summarize(slice(previous,filter)),previous};
  }
  const alerts={
    short:{title:'销售未达标',hint:'销售额低于已设月目标',test:r=>r.target>0&&r.sales<r.target},
    slow:{title:'回款需跟进',hint:'已回款 ÷ 销售额低于 80%',test:r=>r.sales>0&&r.paid*100<r.sales*80},
    missing:{title:'未设销售目标',hint:'不计入销售目标达成率',test:r=>!(r.target>0)}
  };
  const reasons=r=>Object.values(alerts).filter(a=>a.test(r)).map(a=>a.title).join('、')||'—';
  function csvCell(value){
    if(typeof value==='number'&&Number.isFinite(value))return String(value);
    let text=String(value??'').replace(/[\u0000-\u001f\u007f]/g,' ');
    if(/^[\s\u200b]*[=+@\-＝＋＠－]/u.test(text))text="'"+text;
    return '"'+text.replaceAll('"','""')+'"';
  }
  const allowed=()=>roleView.role==='boss'&&['dashboard','operations'].includes(viewId);
  window.fusionSalesData = month=>{
    if(roleView.role!=='boss'||!months.includes(month))return null;
    const book=flowState?.ledger;
    if(book?.month===month){
      const regions=[...new Set(book.rows.map(x=>x.region))];
      return {version:book.version,total:summarize(book.rows),groups:regions.map(region=>({region,...summarize(book.rows.filter(x=>x.region===region))}))};
    }
    return {total:summarize(entries(month)),groups:areas.map(region=>({region,...summarize(slice(month,{region}))}))};
  };
  window.salesInsights = function(start,region=''){
    if(!allowed())return;
    let month=months.includes(start)?start:months[0], filter={}, group='region', showDetail=false;
    const book=flowState?.ledger?.month===month?flowState.ledger:null;
    if(book?book.rows.some(x=>x.region===region):areas.includes(region)){filter.region=region;group='lead';showDetail=true}
    const button=(attr,text)=>'<button type="button" '+attr+'>'+text+'</button>';
    const opt=(v,selected,title=v)=>'<option value="'+v+'"'+(v===selected?' selected':'')+'>'+title+'</option>';
    const trails=()=>Object.keys(dimensions).filter(k=>filter[k]);
    let issue='',sheet=book;
    const clear=()=>{group='region';filter={};showDetail=false;issue=''};
    const frame=document.createElement('div');
    frame.className='board salesInsight';
    live.replaceChildren(frame);
    function currentRows(f){
      if(!sheet)return slice(month,f);
      return sheet.rows.filter(r=>Object.entries(f).every(([k,v])=>r[k]===v));
    }
    function priorSum(rows){
      return rows.some(r=>r.prior==null)?null:roundMoney(rows.reduce((sum,r)=>sum+r.prior,0));
    }
    function selected(f=filter){
      if(!sheet)return compare(month,f);
      const rows=currentRows(f);
      return {rows,now:summarize(rows),old:{sales:priorSum(rows)},previous:(Number(month.slice(0,4))-1)+month.slice(4)};
    }
    function importSheet(){
      dialog('导入单月销售样表','<div class="siImport"><p>请仅使用虚构或已授权脱敏样表。默认仅作本页分析，离开即清除。单独确认交给 HR 后才会保存整表。</p>'+
        '<a href="/ledger-example.xlsx" download>下载 2026 年 12 月交表示例 ↓</a>　'+
        '<a href="/sales-template.xlsx" download>下载 Excel 样表 ↓</a><p>按经营月、工号和品类汇总，每组一行。仅计本月销售的到账款。留空或为零的销售目标不参与达成率；同期缺失时不计算整体同比。</p>'+
        '<label>Excel (.xlsx) 或 UTF-8 CSV · 2 MB 内 · 最多 1500 条<input type="file" id="siFile" accept=".xlsx,.csv"></label>'+
        '<div id="siPreview" role="status"></div></div>');
      const input=$('siFile'), box=$('siPreview');
      input.onchange=async()=>{
        const file=input.files[0];
        if(!file){box.replaceChildren();return}
        const active=()=>allowed()&&frame.isConnected&&input.isConnected&&$('dialog').open&&input.files[0]===file;
        try{
          if(!/\.(csv|xlsx)$/i.test(file.name)||file.size>2097152)throw Error('请选择 2 MB 内的 .xlsx 或 .csv 文件。');
          box.textContent='正在核对样表…';
          const resp=await demoFetch('/sales-preview',{method:'POST',headers:{'X-HR-Demo':'1'},body:file});
          const model=await resp.json();
          if(!active())return;
          if(!resp.ok)throw Error(model.message||'请检查文件内容。');
          const sum=summarize(model.rows);
          box.innerHTML='<h3>'+esc(model.month)+' · '+model.rows.length+' 条 · '+sum.n+' 名销售</h3>'+
            '<p>销售 '+yuan(sum.sales)+' 元　回款 '+yuan(sum.paid)+' 元</p>'+
            '<p>目标未设 '+sum.missing+' 条　同期未填 '+model.rows.filter(r=>r.prior==null).length+' 条</p>'+
            '<button type="button" class="primary" id="siApply">使用样表分析</button>';
          const reason=roleView.month!==model.month?'工作月为 '+roleView.month+'，请先切换到样表月份再交表。':
            model.month==='2026-11'?'11 月请用「表格复核」处理。':flowState.handoff?.stage==='pending'?'本月已有表等待 HR 核对，暂不能重复提交。':'';
          box.insertAdjacentHTML('beforeend',reason?'<p>'+esc(reason)+'</p>':
            '<button type="button" id="siHand">交 HR 核对</button><section hidden id="siConfirm">'+
            '<b>确认将 '+model.rows.length+' 行经营明细交给 HR？</b><p>本机会保存整表数据，HR 可查看所有工号的原始明细。HR 确认前不会写入考评。提交后如需修改，请联系 HR 退回。</p>'+
            '<button class="primary" id="siSend">确认保存并交表</button><button id="siCancel">取消</button><p id="siResult"></p></section>');
          if(!reason){
            $('siHand').onclick=()=>{$('siConfirm').hidden=false;$('siSend').focus()};
            $('siCancel').onclick=()=>{$('siConfirm').hidden=true;$('siHand').focus()};
            $('siSend').onclick=async()=>{
              if(!active()||sending)return;
              const controls=[input,$('siHand'),$('siApply'),$('siSend'),$('siCancel'),$('close')];
              sending=true;controls.forEach(x=>x.disabled=true);
              $('siResult').textContent='正在保存整表…';
              try{
                const response=await demoFetch('/sales-send',{method:'POST',headers:{'X-HR-Demo':'1'},body:file});
                const next=await response.json();
                if(!response.ok)throw Error(next.message||'交表未成功，请刷新核实。');
                signalRecordChange();
                if(!active())return;
                flowState=next;$('dialog').close();render('#siImport');
                toast('已交 HR 核对，尚未写入考评。');
              }catch(e){if(active())$('siResult').textContent=e.message}
              finally{sending=false;controls.forEach(x=>x.disabled=false)}
            };
          }
          $('siApply').onclick=()=>{
            if(!active())return;
            sheet=model;month=model.month;clear();showDetail=true;$('dialog').close();render('#siImport');
          };
        }catch(err){if(active())box.textContent=err.message}
      };
    }
    function trend(){
      if(sheet){
        const {now,old}=selected();
        const line=(label,value)=>'<div class="siSheetValue"><span>'+label+'</span><b>'+(value==null?'未提供完整金额':yuan(value)+' 元')+'</b></div>';
        return '<section class="panel siCompare"><h3>单月样表 · '+month+'</h3>'+
          line('本期销售额',now.sales)+line('上年同期',old.sales)+line('已设目标的销售额',now.eligibleSales)+line('对应销售目标',now.target)+
          '<p>人均按表内销售工号去重。未提供编制，不计算缺编。销售目标或上年同期缺失，相关比率显示为 —。</p></section>';
      }
      const data=months.map(m=>compare(m,filter));
      const peak=Math.max(...data.flatMap(x=>[x.now.sales,x.old.sales]));
      const bars=data.map(({now,old},i)=>{
        const name=months[i];
        const bar=(value,x,cls)=>'<rect class="'+cls+'" x="'+x+'" y="'+(100-100*value/peak)+'" width="9" height="'+(100*value/peak)+'" rx="2"/>';
        return button('data-si-month="'+name+'" aria-pressed="'+(name===month)+'" aria-label="'+name+' 销售 '+wan(now.sales)+' 万元，去年 '+wan(old.sales)+' 万元" title="'+name+' · '+wan(now.sales)+' 万元，去年同期 '+wan(old.sales)+' 万元"',
          '<svg viewBox="0 0 24 100" preserveAspectRatio="none" aria-hidden="true">'+bar(old.sales,2,'siOld')+bar(now.sales,13,'siNow')+'</svg><span>'+(name.endsWith('01')?name.slice(2,4)+'年':+name.slice(5))+'</span>');
      }).join('');
      return '<section class="panel siTrend"><div class="siHead"><h3>月度销售额</h3><span><i></i>本期　<i></i>上年同期</span></div><p>'+month+' · '+wan(data[months.indexOf(month)].now.sales)+' 万元，去年同期 '+wan(data[months.indexOf(month)].old.sales)+' 万元</p><div class="siBars">'+bars+'</div><small>点击柱形切换月份，单位为万元</small></section>';
    }
    function summary(now,old){
      const stat=(label,value,unit,hint)=>'<div class="statBox"><span>'+label+'</span><div class="statVal"><b>'+value+'</b><small>'+unit+'</small></div><small>'+hint+'</small></div>';
      return '<div class="boardStats">'+
        stat('销售额',wan(now.sales),'万元','同比 <b class="'+tone(now.sales-old.sales)+'">'+delta(now.sales,old.sales)+'</b>')+
        stat('销售目标达成率',pct(now.eligibleSales,now.target),'',now.target?'目标 '+wan(now.target)+' 万元'+(now.missing?' · 排除 '+now.missing+' 条':''):'尚未设定目标')+
        stat('当月销售已回款',wan(now.paid),'万元','回款率 '+pct(now.paid,now.sales))+
        stat('人均销售额',wan(now.per),'万元',sheet||filter.category?'覆盖销售 '+now.n+' 人 · 按工号去重':'在岗 '+now.n+' 人 / 编制 '+(now.n+now.open)+' 人')+
        '</div>';
    }
    function ranking(){
      const values=[...new Set(currentRows(filter).map(r=>r[group]))];
      const lines=values.map(value=>({value:esc(value),...selected({...filter,[group]:value})}))
        .sort((a,b)=>b.now.sales-a.now.sales);
      const peak=Math.max(1,...lines.map(x=>x.now.sales));
      const tab=Object.keys(dimensions).map(k=>button('data-si-group="'+k+'" aria-pressed="'+(k===group)+'"',dimensions[k])).join('');
      const line=({value,now,old})=>button('class="siLine" data-si-pick="'+value+'" aria-label="查看'+value+'明细"',
        '<span class="siName"><b>'+value+'</b><small>'+now.n+' 人'+(sheet||group==='category'||filter.category?'':' · 缺 '+now.open+' 人')+'</small></span>'+
        '<span class="siValues"><b>'+wan(now.sales)+'</b><svg width="100%" height="6" aria-hidden="true"><rect width="100%" height="6" rx="3"/><rect width="'+(100*now.sales/peak)+'%" height="6" rx="3"/></svg></span>'+
        '<span class="'+tone(now.sales-old.sales)+'">'+delta(now.sales,old.sales)+'</span><span>'+pct(now.eligibleSales,now.target)+'</span><span>'+wan(now.per)+'</span><span>'+wan(now.paid)+'</span>'+svg('next',14));
      return '<section class="panel siRank"><div class="siHead"><h3>'+dimensions[group]+'对比</h3><div class="siTabs">'+tab+'</div></div>'+
        '<p>点一行查看下一级，金额单位为万元。</p><div class="siLabels"><span>'+dimensions[group]+'</span><span>销售额</span><span>同比</span><span>达成率</span><span>人均</span><span>已回款</span><span></span></div>'+lines.map(line).join('')+'</section>';
    }
    function alertsPanel(rows){
      return '<section class="siAlerts" aria-label="经营异常明细">'+Object.entries(alerts).map(([name,a])=>{
        const count=rows.filter(a.test).length;
        return button('data-si-alert="'+name+'" aria-pressed="'+(issue===name)+'"'+(count?'':' disabled'),
          '<span>'+a.title+' <b>'+count+'</b> 条</span><small>'+a.hint+'</small>'+svg('next',14));
      }).join('')+'</section><p class="siCriteria">按销售工号和品类逐条核查，可重复命中。80% 是演示提醒线，不判断账期是否逾期。点击只筛选明细。</p>';
    }
    function subset({rows,previous}){
      if(sheet){
        const items=issue?rows.filter(alerts[issue].test):rows;
        return {items,prior:priorSum(items),now:summarize(items),previous};
      }
      const lookup=new Map(slice(previous,filter).map(p=>[p.employee+p.category,p]));
      const items=(issue?rows.filter(alerts[issue].test):rows).map(r=>({...r,prior:lookup.get(r.employee+r.category).sales}));
      return {items,prior:items.reduce((total,r)=>total+r.prior,0),now:summarize(items),previous};
    }
    function download(){
      const {items}=subset(selected());
      if(!items.length)return;
      const records=[['模拟T+汇总行','经营月','区域','主管','销售工号','品类','月销售目标(元)','销售额(元)','上年同期销售额(元)','已回款(元)','未回款(元)','回款率','核对事项(回款提醒线80%)']];
      if(sheet)records[0][0]='样表汇总行';
      for(const r of items)records.push([r.id,month,r.region,r.lead,r.employee,r.category,r.target,r.sales,r.prior,r.paid,roundMoney(r.sales-r.paid),pct(r.paid,r.sales),reasons(r)]);
      const csv=records.map(row=>row.map(csvCell).join(',')).join('\r\n');
      const a=document.createElement('a');
      a.href=URL.createObjectURL(new Blob(['\ufeff',csv],{type:'text/csv;charset=utf-8'}));
      a.download=(sheet?'样表分析_':'模拟销售_')+month+'_'+(alerts[issue]?.title||'明细')+'_'+items.length+'条.csv';
      document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
    }
    function details(data){
      const {items,now,prior,previous}=subset(data);
      const head=['模拟汇总行','区域 / 主管','销售工号','品类','销售目标','销售额','上年同期','同比','已回款','未回款','回款率','核对事项'];
      const columns=cells=>'<tr>'+cells.map((c,i)=>'<td data-label="'+head[i]+'">'+esc(c)+'</td>').join('')+'</tr>';
      if(sheet)head[0]=sheet===book?'原表来源':'样表来源';
      const amounts=(r,last)=>[r.target?yuan(r.target):'未设',yuan(r.sales),last==null?'—':yuan(last),delta(r.sales,last),yuan(r.paid),yuan(roundMoney(r.sales-r.paid)),pct(r.paid,r.sales)];
      const label=alerts[issue]?.title||'销售明细';
      const hint=trails().map(k=>filter[k]).join(' / ')||'全部区域';
      return '<section class="panel siDetails" id="siDetail" tabindex="-1"><div class="siHead"><h3>'+month+' '+label+' · '+items.length+' 条</h3><div class="siFilters">'+
        (issue?button('class="link" data-si-all','返回筛选结果'):'')+button('class="link" data-si-hide','收起明细 ↑')+
        (items.length?button('id="siExport"',sheet?'导出样表明细 ↓':'导出模拟明细 ↓'):'')+'</div></div>'+
        '<p>'+(sheet?(sheet===book?'已保存实绩':'已导入样表'):'模拟 T+')+' · '+esc(hint)+' · 单位为元 · 同比匹配 '+previous+' 同工号与品类'+(issue?' · '+alerts[issue].hint:'')+'</p>'+
        (items.length?'<div class="siScroll"><table><thead><tr>'+head.map(h=>'<th>'+h+'</th>').join('')+'</tr></thead><tbody>'+
        items.map(r=>columns([r.id,r.region+' / '+r.lead,r.employee,r.category,...amounts(r,r.prior),reasons(r)])).join('')+
        '</tbody><tfoot>'+columns(['合计','当前明细',now.n+' 人','—',...amounts(now,prior),now.missing?'未设 '+now.missing+' 条':'—'])+'</tfoot></table></div>':'<p>当前筛选范围没有此类记录。</p>')+'</section>';
    }
    function render(focus){
      if(!allowed()||!frame.isConnected)return;
      const item=flowState?.handoff;
      const receipt=item?'<div class="siReceipt" role="status"><div><b>'+esc(item.month)+' · '+({pending:'等待 HR 核对',returned:'HR 已退回，请修改后重新交表',accepted:'HR 已写入考评'})[item.stage]+'</b>'+
        '<small>整表 '+item.count+' 行 · '+esc(item.at)+'</small>'+(item.note?'<div>退回原因　'+esc(item.note)+'</div>':'')+'</div>'+
        (item.stage==='pending'?button('id="siRefresh"','刷新交表状态'):'')+'</div>':'';
      const data=selected();
      const chips=trails().map(k=>button('data-si-clear="'+k+'" aria-label="移除'+esc(filter[k])+'"',esc(filter[k])+' ×')).join('');
      frame.innerHTML='<div class="page-head"><div><div class="eyebrow">管理层 · 独立演示</div><h1>销售经营分析</h1></div><div class="actions">'+
        (sheet?button('id="siRestore"','恢复模拟'):'<label><span>经营月</span><select id="siPeriod">'+months.map(v=>opt(v,month)).join('')+'</select></label>')+
        (book&&sheet!==book?button('id="siBook"','已保存实绩 · '+book.month):'')+
        button('id="siImport"',sheet?'更换样表':'导入样表')+
        button('id="siBack"','返回绩效看板')+'</div></div>'+
        receipt+
        (book&&sheet===book?'<p class="siNotice"><strong>已保存销售实绩 · '+month+' · 第 '+book.version+' 版</strong>　来源 '+esc(book.reference)+' · '+book.progress.length+' 人 · '+book.progress.filter(x=>['reviewed','published'].includes(x.stage)&&!x.disputed).length+' 人已复核 · '+book.progress.filter(x=>x.stage==='detached').length+' 人已另行更正，需重新核对。仅统计本批工号。</p>':sheet?'<p class="siNotice"><strong>本地样表 · '+esc(month)+'</strong>　仅本页分析，离开即清除。未写入考评或奖金。</p>':
          '<p class="siNotice"><strong>模拟 T+ 数据</strong>　虚构团队和销售流水，未连接客户系统，不参与绩效和奖金计算。仅使用本页筛选。</p>')+
        '<div class="siControls"><div class="siFilters">'+(chips||'<b>全部区域 · 全部品类</b>')+(chips?button('class="link" data-si-reset','清空筛选'):'')+'</div>'+
        button('id="siReveal" class="link"','查看明细（'+data.rows.length+'）›')+'</div>'+
        summary(data.now,data.old)+alertsPanel(data.rows)+'<div class="siGrid">'+ranking()+trend()+'</div>'+
        (showDetail?details(data):'')+
        '<p class="siExplain">人均销售额按当月销售工号去重计算，同一人可销售多个品类。回款仅计当月销售对应款项，已回款 ÷ 销售额为回款率。同比按相同筛选条件与上年同月比较。汇总先加总元，再转换为万元。</p>';
      if(focus)frame.querySelector(focus)?.focus({preventScroll:true});
    }
    frame.onchange=e=>{
      if(e.target.id!=='siPeriod'||!months.includes(e.target.value))return;
      month=e.target.value;render('#siPeriod');
    };
    frame.onclick=e=>{
      const el=e.target.closest('button');
      if(!el||!allowed()||!frame.isConnected)return;
      const d=el.dataset;
      let scrollDetail=false;
      if(el.id==='siBack'){
        if(viewId==='operations')openHR('dashboard',null,true);
        else paintBoard();
        $('salesOpen')?.focus();return;
      }
      if(el.id==='siExport'){download();return}
      if(el.id==='siBook'&&book){sheet=book;month=book.month;clear();render();return}
      if(el.id==='siImport'){importSheet();return}
      if(el.id==='siRefresh'){openHR(viewId);return}
      if(el.id==='siRestore'){sheet=null;clear();month=months.includes(start)?start:months[0];render('#siPeriod');return}
      if(d.siAlert&&Object.hasOwn(alerts,d.siAlert)){issue=d.siAlert;showDetail=scrollDetail=true}
      else if(el.id==='siReveal'||d.siAll!==undefined){issue='';showDetail=scrollDetail=true}
      else if(d.siHide!==undefined){showDetail=false;issue=''}
      else if(d.siReset!==undefined){clear()}
      else if(d.siClear){
        delete filter[d.siClear];
        if(d.siClear==='region')delete filter.lead;
        group=d.siClear;
      }else if(d.siMonth&&months.includes(d.siMonth)){month=d.siMonth}
      else if(d.siGroup){
        group=d.siGroup;
        delete filter[group];
        if(group==='region')delete filter.lead;
      }else if(d.siPick){
        filter[group]=d.siPick;
        if(group==='lead')filter.region=currentRows(filter)[0].region;
        const next=Object.keys(dimensions).find(k=>!filter[k]);
        if(next)group=next;
        showDetail=true;
        scrollDetail=!next;
      }else return;
      render(d.siMonth?'[data-si-month][aria-pressed=true]':'.siTabs [aria-pressed=true]');
      if(scrollDetail){
        frame.querySelector('#siDetail').focus({preventScroll:true});
        frame.querySelector('#siDetail').scrollIntoView({block:'start'});
      }else if(d.siHide!==undefined){
        frame.querySelector('#siReveal').focus();
      }
    };
    render('#siPeriod');
  };
})();

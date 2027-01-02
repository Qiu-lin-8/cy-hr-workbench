'use strict';
// The HR chart reads only the current view's stored rows. The mock sales ledger stays separate.
(() => {
  const metrics=[
    ['在岗人数','人','按入职、离岗月份及当前可见范围统计。'],
    ['绩效均分','分','仅统计有效得分，含草稿。不同考评方案的均值只供参考。'],
    ['回款达成率','%','已录实绩合计 ÷ 对应回款目标合计，不封顶。无实绩、无有效目标及原表总分不参与。'],
    ['考评完成率','%','已复核或已发布人数 ÷ 本月样本人数。没有任何考评记录时不显示比例。']
  ];
  const enabled=()=>analyticsRole()&&Array.isArray(flowState?.people);
  const number=(v,i)=>v==null?'—':i===0?String(v):metricFixed(v);
  const display=(v,i)=>number(v,i)+(v==null?'':metrics[i][1]);
  const tc=(action,label)=>'<button type="button" class="fsLink" '+action+'>'+label+svg('next',15)+'</button>';
  function snapshot(month){
    const all=boardRows(month), rows=rosterRows(all,'auto',hasRoster(month));
    const scored=rows.filter(r=>r.score!=null);
    const done=rows.filter(r=>r.stage==='reviewed'||r.stage==='published');
    let target=0,actual=0;
    const paid=rows.filter(r=>{
      const review=reviewAt(r.p,month);
      if(!review||review.kind==='external')return false;
      const x=measurement(review,'pay');
      if(x.invalid||x.raw==null)return false;
      target+=x.target;actual+=x.actual;
      return true;
    });
    const recorded=rows.some(x=>reviewAt(x.p,month));
    return {month,all,rows,scored,paid,done,target,actual,values:[
      all.length||null,boardAverage(scored,'score'),target>0?100*actual/target:null,
      recorded&&rows.length?100*done.length/rows.length:null
    ]};
  }
  function samples(model,i){
    const {month,all,rows,scored,paid,done}=model;
    if(i===0)return '可见在岗 '+all.length+' 人';
    const mode=hasRoster(month)?'应考名单':'在岗样本';
    return mode+' · '+['',scored.length+' 人有分',paid.length+' 人有目标和实绩',model.values[3]===null?'暂无考评':done.length+' / '+rows.length+' 人已复核'][i];
  }
  function statsCard(selected){
    if(!enabled()||!analyticsMonths.includes(roleView.month))return '';
    const sets=analyticsMonths.map(snapshot),index=analyticsMonths.indexOf(roleView.month);
    const cur=sets[index],prev=sets[index-1];
    const cards=metrics.map(([name,unit],i)=>{
      const value=cur.values[i],before=prev?.values[i];
      let hint='暂无可比上月';
      if(value==null)hint='暂无有效数据';
      else if(before!=null&&(i===0||hasRoster(cur.month)===hasRoster(prev.month))){
        const diff=Number(number(value,i))-Number(number(before,i));
        hint=diff===0?'较上月持平':'较上月 <em class="'+(diff>0?'fsUp':'fsDown')+'">'+(diff>0?'↑ ':'↓ ')+number(Math.abs(diff),i)+(i>1?' 个点':'')+'</em>';
      }
      return '<button type="button" data-fs-metric="'+i+'" aria-pressed="'+(selected===i)+'"><span>'+name+'</span>'+
        '<strong>'+number(value,i)+(value==null?'':'<span>'+unit+'</span>')+'</strong><small>'+hint+'</small></button>';
    }).join('');
    return '<section class="fsCard fsOverview" data-fs-mode="'+selected+'">'+
      '<div class="fsHead"><h2>业务总览</h2>'+tc('data-fs-board','绩效看板')+'</div>'+
      '<div class="fsMetrics">'+cards+'</div>'+
      '<div class="fsHead fsCaption"><small>'+cur.month+' · '+samples(cur,selected)+'</small>'+tc('data-fs-month="'+cur.month+'"','本月明细')+'</div>'+
      graph(sets,selected)+
      '<p class="fsHint">'+(roleView.role==='manager'?'分管范围':'本机记录')+' · '+metrics[selected][2]+' 点击月份查明细。</p></section>';
  }
  function graph(sets,i){
    const values=sets.map(s=>s.values[i]);
    const active=values.filter(Number.isFinite);
    if(!active.length)return '<div class="fsBlank">所选指标在 '+sets[0].month+' 至 '+sets.at(-1).month+' 暂无有效记录。</div>';
    const high=Math.max(...active), low=Math.min(...active);
    const step=Math.max(1,Math.ceil((high-low)/3));
    const bottom=Math.max(0,Math.floor(low/step)*step-step);
    const top=Math.max(high+step,bottom+4*step);
    const x=j=>(j+.5)*100/sets.length,y=v=>130-103*(v-bottom)/(top-bottom);
    const positions=values.map((v,j)=>v==null?null:[x(j),y(v)]);
    let paths='';
    // Keep gaps as hard breaks. An unavailable month must not draw a trough at 0.
    for(let k=1;k<positions.length;k++){
      const l=positions[k-1],r=positions[k];
      if(!l||!r)continue;
      paths+='<path d="M'+l+' L'+r+' V130 H'+l[0]+' Z" fill="url(#fsFade)"/>'+
        '<path d="M'+l+' L'+r+'" stroke="currentColor" stroke-width="2.6" vector-effect="non-scaling-stroke"/>';
    }
    const grid=[0,1,2,3,4].map(n=>'<line x1="0" y1="'+(26+n*26)+'" x2="100%" y2="'+(26+n*26)+'" stroke="#e1e6eb" stroke-dasharray="4 4"/>').join('');
    const points=positions.map((pos,j)=>{
      const focus=sets[j].month===roleView.month;
      const label=display(values[j],i);
      if(!pos)return '<text x="'+x(j)+'%" y="84" class="fsNoValue">无数据</text>';
      const [cx,cy]=pos;
      return '<g data-fs-month="'+sets[j].month+'"><title>'+sets[j].month+' · '+label+'</title>'+
        (focus?'<line x1="'+cx+'%" y1="'+cy+'" x2="'+cx+'%" y2="130" stroke="currentColor" stroke-dasharray="3 4"/>':'')+
        '<circle cx="'+cx+'%" cy="'+cy+'" r="'+(focus?5:3.4)+'" stroke="currentColor" stroke-width="2.5" fill="white"/>'+
        '<text x="'+cx+'%" y="'+(cy-12)+'">'+label+'</text><circle cx="'+cx+'%" cy="'+cy+'" r="13" fill="transparent"/></g>';
    }).join('');
    const labels=sets.map(s=>'<button type="button" data-fs-month="'+s.month+'" aria-current="'+(s.month===roleView.month)+'" aria-label="'+s.month+' '+display(s.values[i],i)+'，查看明细">'+s.month+'</button>').join('');
    return '<div class="fsGraph"><svg width="100%" height="142" aria-hidden="true"><defs><linearGradient id="fsFade" x1="0" y1="0" x2="0" y2="1">'+
      '<stop stop-color="currentColor" stop-opacity=".2"/><stop offset="1" stop-color="currentColor" stop-opacity=".02"/></linearGradient></defs>'+
      grid+'<svg width="100%" height="142" viewBox="0 0 100 142" preserveAspectRatio="none">'+paths+'</svg>'+points+'</svg><div class="fsAxis">'+labels+'</div></div>';
  }
  function drill(month,i){
    if(!enabled()||!analyticsMonths.includes(month))return;
    const model=snapshot(month),list=[model.all,model.scored,model.paid,model.rows][i];
    const details=list.map((row,k)=>{
      const p=row.p;
      let info=row.department||'部门待核实';
      if(i===1)info=metricFixed(row.score)+' 分 · '+stageName(row.stage);
      if(i===2){
        const r=measurement(reviewAt(p,month),'pay');
        info='实收 '+metricAmount(r.actual)+' / 目标 '+metricAmount(r.target);
      }
      if(i===3)info=reviewAt(p,month)?stageName(row.stage):'无考评记录';
      return '<button type="button" data-fs-person="'+k+'"><b>'+esc(p.name)+'<small>'+esc(p.number)+'</small></b><span>'+esc(info)+'</span>'+svg('next',14)+'</button>';
    }).join('');
    dialog(month+' · '+metrics[i][0],'<div class="fsDrill"><h3>'+display(model.values[i],i)+'　'+samples(model,i)+'</h3><p>'+metrics[i][2]+'</p>'+
      (i===2&&model.target?'<p>合计实收 '+metricAmount(model.actual)+' / 回款目标 '+metricAmount(model.target)+'</p>':'')+
      (details||'<p>本月无符合口径的记录。</p>')+'</div>');
    for(const button of $('body').querySelectorAll('[data-fs-person]'))button.onclick=()=>{
      const id=list[Number(button.dataset.fsPerson)].p.employee;
      if(!enabled()||!boardRows(month).some(r=>r.p.employee===id))return;
      $('dialog').close();monthById[id]=month;openHR('employees',id,true);
    };
  }
  let currentMetric=0;
  window.fusionStats=()=>statsCard(currentMetric);
  let regionMode='sales';
  window.fusionRegions=()=>{
    if(roleView.role!=='boss')return '';
    const data=window.fusionSalesData?.(roleView.month);
    if(!data)return '';
    const {groups,total}=data;
    const collections=regionMode==='paid';
    const ratio=r=>{
      const amount=collections?r.paid:r.eligibleSales,base=collections?r.sales:r.target;
      return {amount,base,rate:base>0&&Number.isFinite(amount)?100*amount/base:null};
    };
    const rates=groups.map(g=>({...g,...ratio(g)})).sort((a,b)=>(b.rate??-1)-(a.rate??-1));
    const {amount,base,rate}=ratio(total);
    const names=collections?['已回款','当月销售额']:['有目标的销售额','对应销售目标'];
    const text=r=>r==null?'—':r.toFixed(1)+'%';
    const wan=n=>n==null?'—':(n/10000).toFixed(2)+' 万元';
    const toggle=(key,title)=>'<button type="button" data-fs-type="'+key+'" aria-pressed="'+(key===regionMode)+'">'+title+'</button>';
    const peak=Math.max(100,...rates.map(r=>r.rate));
    const rows=rates.map(r=>'<button type="button" class="fsRegionRow" data-fs-region="'+esc(r.region)+'" title="'+names[0]+' '+metricAmount(r.amount)+' ÷ '+names[1]+' '+metricAmount(r.base)+'">'+
      '<b>'+esc(r.region)+'</b><svg width="100%" height="11" aria-hidden="true"><rect width="100%" height="9" y="1" rx="5" fill="#edf0f4"/>'+
      (r.rate==null?'':'<rect width="'+100*r.rate/peak+'%" height="9" y="1" rx="5" fill="'+(collections?'#547ea6':r.rate>=100?'#3b8778':'#d78349')+'"/>')+
      '<line x1="'+10000/peak+'%" x2="'+10000/peak+'%" y1="0" y2="11" stroke="#627687"/></svg>'+
      '<strong>'+text(r.rate)+'</strong>'+svg('next',14)+'</button>').join('');
    return '<section class="fsCard fsRegions"><div class="fsHead"><h2>'+(collections?'区域销售回款率':'区域销售达成率')+'</h2>'+tc('data-fs-region=""','经营概览')+'</div>'+
      '<div class="fsSource"><span>'+(data.version?'实绩单 v'+data.version+' · 仅本批工号':'模拟 T+')+' · '+roleView.month+'</span><div class="fsSwitch" role="group" aria-label="区域分析指标">'+toggle('sales','销售达成')+toggle('paid','回款分析')+'</div></div>'+
      '<div class="fsBasis" aria-live="polite"><span>'+names[0]+' '+wan(amount)+'</span><span>÷ '+names[1]+' '+wan(base)+'</span><b>'+text(rate)+'</b></div>'+
      rows+'<p class="fsHint">竖线为 100%。'+(collections?'仅计当月销售对应的到账款，未设独立的区域回款目标。':total.missing?'未设目标 '+total.missing+' 条，不计入销售达成率。':'')+'</p></section>';
  };
  function bindOverview(){
    const root=live.querySelector('.fsOverview');
    if(!root)return;
    root.onclick=event=>{
      if(!enabled())return;
      const el=event.target.closest('button,[data-fs-month]');
      if(!el)return;
      if(el.hasAttribute('data-fs-board')){
        Object.assign(boardFilter,{month:roleView.month,owner:'',department:'',basis:'',band:'',roster:'auto'});
        openHR('dashboard');return;
      }
      if(el.dataset.fsMonth)return drill(el.dataset.fsMonth,Number(root.dataset.fsMode));
      const i=Number(el.dataset.fsMetric);
      if(!metrics[i])return;
      currentMetric=i;
      root.outerHTML=statsCard(i);bindOverview();
      live.querySelector('.fsMetrics [aria-pressed=true]')?.focus({preventScroll:true});
    };
  }
  function bindRegions(){
    const box=live.querySelector('.fsRegions');
    if(!box)return;
    box.onclick=async e=>{
      const btn=e.target.closest('button');
      if(!btn||roleView.role!=='boss')return;
      if(btn.dataset.fsType){
        regionMode=btn.dataset.fsType;
        box.outerHTML=window.fusionRegions();
        bindRegions();
        live.querySelector('.fsSwitch [aria-pressed=true]')?.focus({preventScroll:true});
      }else if(btn.hasAttribute('data-fs-region')){
        await window.openSalesView(btn.dataset.fsRegion);
        const index=regionMode==='paid'?3:2;
        const metric=live.querySelector('.salesInsight .boardStats .statBox:nth-child('+index+')');
        if(metric&&roleView.role==='boss'){
          metric.classList.add('fsLinkedStat');
          metric.scrollIntoView({block:'nearest'});
        }
      }
    };
  }
  window.bindFusionStats=()=>{
    bindOverview();bindRegions();
  };
})();

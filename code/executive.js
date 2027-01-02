'use strict';
(()=>{
  const pct=(done,total)=>total?Math.floor(100*done/total)+'%':'—';
  const money=n=>Number(n).toLocaleString('zh-CN',{maximumFractionDigits:2})+' 元';
  const tile=(go,title,value,detail)=>`<button type="button" data-ex-go="${go}">
    <span>${title}${svg('next',14)}</span><strong>${value}</strong><small>${detail}</small></button>`;
  const risk=(go,label,n,unit)=>n>0?`<button type="button" data-ex-go="${go}">${label} <b>${n} ${unit}</b></button>`:'';
  function read(){
    if(roleView.role!=='boss'||viewId!=='desk')return null;
    const x=flowState.executive,d=flowState.development;
    if(!x||x.month!==roleView.month||!d)return null;
    const trained=d.items.filter(row=>['visited','feedback'].includes(row.stage)).length;
    const total=d.items.length+d.unplanned;
    const contracts=d.contractCounts;
    const registered=Object.values(contracts).reduce((sum,n)=>sum+n,0);
    return {x,d,trained,total,contracts,registered,s:x.sample};
  }
  window.executivePanel=()=>{
    const state=read();
    if(!state)return '';
    const {x,d,trained,total,contracts,registered,s}=state;
    const pay=flowState.pay, bonus=flowState.incentives;
    const risks=risk('relations','合同已过期',contracts.expired,'份')+
      risk('incentives','工资需重核',pay.stale+pay.mismatch,'笔')+
      risk('incentives','激励待核实',bonus.stale+bonus.unexplained,'笔')+
      risk('training','课程逾期',d.courseCounts.overdue,'项')+
      risk('performance','销售考评未纳入',s.tracked-s.accepted,'人');
    const cost=x.costThousands!=null?(x.costThousands/10).toFixed(1)+' 万元':
      !x.staff?'无在岗人员':x.staff<3?'不足 3 人':x.confirmed<x.staff?'待核齐':'待核实';
    return `<section class="exOverview" aria-label="人效与成本">
      <div class="exHeading"><h3>人效与成本</h3><button type="button" data-ex-go="scope">${esc(x.month)} · 数据口径 ${svg('next',14)}</button></div>
      <div class="exFigures">
      ${tile('sample','人均销售额 · 样本',s.accepted?money(s.sales/s.accepted):'暂无可用样本',
        s.tracked?'已纳入 '+s.accepted+' / '+s.tracked+' 人':'未登记销售考评')}
      ${tile('incentives','人力成本合计',cost,x.staff?'已核 '+x.confirmed+' / '+x.staff+' 人 · '+pct(x.confirmed,x.staff):'无工资核对范围')}
      ${tile('training','新人带教反馈率',total?pct(trained,total):'暂无新人',total?'已反馈 '+trained+' / '+total+' 人':'无带教记录')}
      ${tile('relations','合同待跟进',registered?d.contractPending+' 份':'暂无登记',
        registered?'30 天内到期 '+(contracts.due||0)+' 份 · 跟进中 '+(contracts.tracking||0)+' 份':'仅统计已登记合同')}
      </div>
      ${risks?'<div class="exRisks"><span>优先核查</span>'+risks+'</div>':''}
    </section>`;
  };
  function explain({x,d,s,registered},sampleOnly){
    const sample=`<h3>销售考评 · ${esc(x.month)}</h3>
      <p>已登记 ${s.tracked} 人，纳入 ${s.accepted} 人。按当月在岗工号去重，限来源明确、已复核或已发布、无未决异议、目标和实绩完整的销售考评。未纳入的人员不按零计算。</p>
      ${s.accepted?pair('样本销售额',money(s.sales))+pair('样本人均销售额',money(s.sales/s.accepted))+
        pair('样本回款',money(s.receipts))+pair('样本人均回款',money(s.receipts/s.accepted)):''}
      <p>仅反映已复核样本，与经营看板的销售全表统计范围不同。</p>`;
    const scope=`<h3>工资核对台账</h3>
      <p>当月在岗 ${x.staff} 人，已核 ${x.confirmed} 人。应发工资与单位承担费用相加，汇总后取整到千元。至少 3 人且全员核对归档后才显示，发生差异、依据变化或更正时暂停展示。</p>
      <h3>培训与开发</h3>
      <p>已反馈人数 ÷ 应带教人数。包括本系统记录期内入职的在岗新人及已有带教计划的在岗员工。未安排 ${d.unplanned} 人，待完成或反馈 ${d.coachPending} 人。</p>
      <h3>员工关系</h3>
      <p>截至月末，已登记合同 ${registered} 份。待跟进包括未结的已过期、30 天内到期和其他跟进中合同，按份去重。未登记的合同无法判断风险。</p>`;
    dialog(sampleOnly?'销售样本人效':'人效与成本 · 工作台记录',`<div class="exNote">${sample}${sampleOnly?'':scope}</div>
      <button type="button" class="primary wide" data-ex-go="performance">查看当月考评</button>`);
  }
  document.addEventListener('click',event=>{
    const button=event.target.closest('[data-ex-go]');
    if(!button||sending||switching)return;
    const data=read();
    if(!data)return;
    const go=button.dataset.exGo;
    if(go==='scope'||go==='sample')return explain(data,go==='sample');
    if($('dialog').open)$('dialog').close();
    window.goBusiness(go);
  });
})();

'use strict';
// Never transfer personnel data between tabs. Each tab re-reads using its own view.
let updateChannel,pendingRefresh=false,refreshTimer;
try{updateChannel=new BroadcastChannel('hr-workbench-updates')}catch{}
function signalRecordChange(){updateChannel?.postMessage('saved')}
function scheduleRefresh(){
 if(!pendingRefresh)return;
 clearTimeout(refreshTimer);
 refreshTimer=setTimeout(async()=>{
   if(!pendingRefresh||!['desk','inbox'].includes(viewId))return;
   const available=()=>!switching&&!sending&&!busy&&flowState&&!deskModule&&
     !document.querySelector('dialog[open],#live input:focus,#live select:focus,#live textarea:focus,#live details[open]');
   if(!available()){
     if($('deskReload'))$('deskReload').textContent='有更新 · 刷新';
     return;
   }
   const before=flowState,token=viewToken,start=seq;
   try{
     const next=await flowApi({action:'read'});
     if(start!==seq||token!==viewToken||before!==flowState||!available())return;
     pendingRefresh=false;
     flowState=next;
     paintDesk();
   }catch{if($('deskReload'))$('deskReload').textContent='请刷新'}
 },250);
}
if(updateChannel)updateChannel.onmessage=event=>{
 if(event.data==='saved'){pendingRefresh=true;scheduleRefresh()}
};
document.addEventListener('close',scheduleRefresh,true);
document.addEventListener('focusout',scheduleRefresh);
document.addEventListener('toggle',scheduleRefresh,true);
let classicLayout=false;
function syncLayout(){
 const url=new URL(location.href);
 if(url.searchParams.get('layout')!=='fusion'){
   url.searchParams.set('layout','fusion');
   history.replaceState(history.state,'',url.href);
 }
 const changed=document.documentElement.dataset.layout!=='fusion';
 classicLayout=false;
 document.documentElement.dataset.layout='fusion';
 document.title='HR工作台 · 融合版';
 return changed;
}
syncLayout();
window.addEventListener('popstate',()=>{
 if(syncLayout()&&location.hash==='#desk'&&viewId==='desk'&&flowState)paintDesk();
});
function fusionHero(actions){
 if(classicLayout)return '<div class="fusionTitle classicHeading"><div><div class="eyebrow">沿用原申请与员工档案，跟进本月人事事项</div><h1>'+roleNames[roleView.role]+'</h1></div>'+(window.fusionSearch?.()||'')+'<div class="actions">'+actions+'</div></div>';
 const now=new Date(),hour=now.getHours()
 const today=now.toLocaleDateString('zh-CN',{year:'numeric',month:'long',day:'numeric',weekday:'long'})
 const name=roleView.role==='manager'?roleView.subject:roleView.role==='employee'?flowState.people[0]?.name:''
 const hi=hour<6?'你好':hour<12?'早上好':hour<14?'中午好':hour<18?'下午好':'晚上好'
 const title=name?hi+'，'+name:roleNames[roleView.role]
 return `<section class="fusionHero"><div class="fintro">
 <div class="fdate"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v5m10-5v5M3 11h18"/></svg>${esc(today)}<i></i>河南省代理</div>
 <h1>${esc(title)}</h1>${window.fusionSearch?.()||''}</div>
 <div class="actions">${actions}</div></section>`
}
function fusionHeader(title,actions=''){
 return `<div class="fusionTitle"><div><button class="link" data-return-desk>‹　返回工作台</button><h1>${esc(title)}</h1></div>${window.fusionSearch?.()||''}<div class="actions">${actions}</div></div>`
}
function fusionHighlights(){
 if(viewId!=='desk')return ''
 const metrics=window.fusionStats?.()||''
 const calendar=window.fusionAgenda?.()||''
 const regions=window.fusionRegions?.()||''
 return `<section class="fusionHighlights ${metrics?'':'fSingle'}">${metrics}${calendar}</section>`+regions+(roleView.role==='boss'?window.executivePanel?.()||'':'')
}
function bindFusion(){
 window.bindFusionSearch?.()
 if(['desk','inbox','calendar'].includes(viewId))window.bindFusionAgenda?.()
 if(viewId==='desk')window.bindFusionStats?.()
 live.querySelector('[data-return-desk]')?.addEventListener('click',returnToDesk)
}
function paintFusionCalendar(){
 live.innerHTML=fusionHeader('今日日程')+(window.fusionCalendar?.()||'')
 bindFusion()
}
function paintFusionOperations(region=''){
 if(roleView.role!=='boss')return
 window.salesInsights(roleView.month,region)

}
window.openSalesView=async (region='')=>{
 if(roleView.role!=='boss')return
 await openHR('operations',null,true)
 if(region&&viewId==='operations')paintFusionOperations(region)
}
function mountBusiness(html){
 return `<dialog id="businessCard" aria-labelledby="moduleTitle"><div class="fusionModule">${html}</div></dialog>`
}
window.goBusiness=async key=>{
 if(!Object.hasOwn(moduleNames,key)||!hasModules()||sending||switching)return
 if(viewId!=='desk')await openHR('desk',null,true)
 if(viewId==='desk'&&hasModules())changeModule(key)
}
function bindBusiness(){
 const card=$('businessCard')
 if(!deskModule)return
 const leave=()=>{
  if(sending||switching)return
  const key=deskModule
  card?.close()
  changeModule('')
  scheduleRefresh()
  live.querySelector(`[data-module="${key}"]`)?.focus({preventScroll:true})
 }
 if(card){
 card.oncancel=e=>{e.preventDefault();leave()}
 card.onclick=e=>{
  if(e.target!==card)return
  const box=card.getBoundingClientRect()
  if(e.clientX<box.left||e.clientX>box.right||e.clientY<box.top||e.clientY>box.bottom)leave()
 }
 }
 bind('toOverview',leave)
 bind('addModuleEvent',()=>window.scheduleModule(deskModule))
 for(const row of live.querySelectorAll('[data-hire-case]'))row.onclick=()=>{
   if(roleView.role==='hr')openHR('hiring',row.dataset.hireCase,true)
 }
 for(const button of live.querySelectorAll('[data-hire-phase]'))button.onclick=()=>{
   const key=button.getAttribute('aria-pressed')==='true'?'':button.dataset.hirePhase
   for(const item of live.querySelectorAll('[data-hire-phase]'))item.setAttribute('aria-pressed',String(item.dataset.hirePhase===key))
   for(const row of live.querySelectorAll('[data-hire-case]'))row.hidden=!!key&&row.dataset.snapshot!==key
   $('hireListTitle').textContent=key?phases[key]+' · '+flowState.recruitment[key]+' 人':'在办名单'
 }
 bind('fromHiring',async()=>{
   if(roleView.role!=='hr'||sending)return
   await openHR('hiring',null,true)
   $('batchCandidates')?.click()
 })
 bind('seeBoard',()=>openHR('dashboard',null,true))
 bind('seeApplicants',async()=>{
   if(roleView.role!=='hr'||sending)return
   await openHR('hiring',null,true)
   live.querySelector('[data-stage="active"]')?.click()
 })
 if(!card)return
 card.showModal()
 card.scrollTop=0
}

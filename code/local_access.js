'use strict';
let privateToken='';
window.sessionHeader=()=>privateToken?{'X-HR-Session':privateToken}:{};
const userRequest=async(path,body='')=>{
 const resp=await demoFetch('/'+path,{method:'POST',headers:{'X-HR-Demo':'1','X-Batch':activeBatch},body});
 const result=await resp.json();
 if(!resp.ok)throw Error(result.message||'请稍后再试');
 return result;
};
window.endAccount=()=>{
 for(const k of ['hr.session','hr.work','hr.view'])sessionStorage.removeItem(k);
 history.replaceState(null,'',location.pathname+location.search+'#desk');
 location.reload();
};
async function startAccount(){
 const show=account=>{
   window.hrAccount=account;
   const top=document.querySelector('header .switcher');
   top.hidden=true;
   const exit=document.createElement('button');
   exit.textContent='退出';
   exit.id='exitAccount';
   exit.title=account.name+' · 退出本机账号';
   top.after(exit);
   exit.onclick=async()=>{try{await userRequest('logout')}finally{endAccount()}};
   $('sources').lastChild.textContent=account.name;
   document.documentElement.dataset.signed='yes';
   startDesk();
 };
 privateToken=sessionStorage.getItem('hr.session')||'';
 if(privateToken){
   try{return show(await userRequest('whoami'))}catch{privateToken='';sessionStorage.removeItem('hr.session')}
 }
 const login=document.createElement('form');
 login.id='accessLogin';
 login.innerHTML=`<small>河南省代理　/　本机账号</small><h1>登录 HR 工作台</h1>
 <label>账号<input name="name" autocomplete="username" required maxlength="40"></label>
 <label>口令<input type="password" name="password" required autocomplete="current-password" maxlength="128"></label>
 <p role="alert"></p><button type="submit" class="primary wide">进入工作台</button>`;
 document.body.append(login);
 login.onsubmit=async e=>{
   e.preventDefault();
   login.querySelector('button').disabled=true;
   try{
     const {token,...user}=await userRequest('login',JSON.stringify(Object.fromEntries(new FormData(login))));
     privateToken=token;
     sessionStorage.setItem('hr.session',token);
     login.remove();show(user);
   }catch(err){
     login.querySelector('p').textContent=err.message;
     login.querySelector('button').disabled=false;
   }
 };
}
if(!standaloneMode)$('workArchive').hidden=true;
$('workArchive').onclick=async()=>{
 if(busy||roleView.role!=='hr')return;
 dialog('月报存档与恢复',`<section id="workSlots"><p>存档保留本机表格数据、权重和复核进度，重启后可恢复最近 10 份。恢复会替换当前预览，已经提交的考评保持不变。</p>
 <button class="primary" id="saveSlot">保存当前月报进度</button><p role="status"></p><div></div></section>`);
 const root=$('workSlots'),list=root.querySelector('div'),status=root.querySelector('[role=status]');
 const listSlots=async()=>{
   const items=await userRequest('work-list');
   list.innerHTML=items.map(x=>`<div><b>${esc(x.month)} · ${esc(x.origin)}</b><small>${esc(x.at.replace('T',' '))}　销售权重 ${x.weight}%　已复核 ${x.done}/${x.count} 条</small><button data-restore="${x.id}">恢复</button></div>`).join('')||'<p>尚无存档</p>';
 };
 let pending=false;
 root.onclick=async ev=>{
   const button=ev.target.closest('button');
   if(!button||busy||pending)return;
   if(button.dataset.restore&&button.dataset.sure!=='yes'){
     button.dataset.sure='yes';button.textContent='确认替换当前预览';return;
   }
   pending=true;
   try{
     if(button.id==='saveSlot'){
       await userRequest('work-save');
       status.textContent='已保存在本机';await listSlots();
     }else if(button.dataset.restore){
       const result=await userRequest('work-open',JSON.stringify(button.dataset.restore));
       if(!root.isConnected||!$('dialog').open)return;
       data=result;activeBatch=result.batch;rememberBatch(true);
       selected=0;filter='all';$('search').value='';$('dialog').close();render();
       batchNotice('已恢复历史月报的复核进度。同步前请核对最新来源和版本。');
     }
   }catch(err){status.textContent=err.message}finally{pending=false}
 };
 try{await listSlots()}catch(err){status.textContent=err.message}
};
const auditLabels={apply:'登记候选人',questions:'面试清单',screen:'初筛',interview:'面试',offer:'录用',onboard:'入职',reject:'终止招聘',ledger_send:'提交销售原表',ledger_return:'退回销售原表',ledger_commit:'销售实绩写入',rule_save:'岗位方案存版',score:'录入实绩',plan:'月度目标',position_result:'岗位月考',weighted_result:'分项考评',review:'复核',publish:'发布',summary:'摘要确认',work_save:'保存表格',assign:'考核人调整',staffing_save:'核编与补员',staffing_track:'交办补员',training:'培训',coach_plan:'安排带教',coach_finish:'完成带教',probation_visit:'试用回访',incentive_save:'登记激励',incentive_confirm:'确认激励',pay_save:'工资核对',pay_confirm:'工资归档',audit_import:'导入原表',audit_answer:'原表核查',move_open:'发起异动',move_confirm:'确认异动',result_question:'提出考评疑问',result_answer:'答复考评',result_ack:'员工签收',roster_confirm:'确认应考名单',period_confirm:'登记跨期结果',work_assign:'管理层交办',work_claim:'接收交办',work_report:'提交回执',work_close:'完成验收',sync:'同步考评草稿'};
document.addEventListener('click',async ev=>{
 if(!ev.target.closest('#activityLog')||roleView.role!=='hr')return;
 dialog('业务操作记录','<div id="activityList">正在读取本机记录…</div>');
 const area=$('activityList');
 try{
   const rows=await userRequest('activity');
   area.innerHTML='<p>最近 150 次已保存的业务操作，时间为本机时间。演示模式按视角记录。</p>'+
    (rows.map(x=>`<div><b>${esc(auditLabels[x.action]||x.action)}</b><span>${esc(x.name)} · ${esc(roleNames[x.role])}</span><small>${esc(x.at.replace('T',' '))}　${esc(x.month)}　${esc(x.target)}</small></div>`).join('')||'暂无新记录');
 }catch(err){area.textContent=err.message}
});

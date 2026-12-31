'use strict';

// 只有 HR 工作台能打开完整名单。预览不更改当期口径，确认时仅提交本次票据。
function openRoster(){
  if(roleView.role!=='hr'||!flowState||sending)return;
  const month=roleView.month, version=flowState.rosterVersions?.[month]||0;
  const active=flowState.people.filter(p=>p.joined&&p.joined.slice(0,7)<=month&&(!p.exitMonth||month<p.exitMonth));
  const history=flowState.rosterHistory?.[month]||[];
  const currentFile=history.find(rec=>rec.version===version);
  const previous=history.filter(rec=>rec.version<version);
  const included=new Map(active.filter(p=>p.eligibleMonths?.[month]===true).map(p=>[p.number,p]));
  const outside=active.filter(p=>p.eligibleMonths?.[month]===false)
    .map(p=>({name:p.name,number:p.number,owner:ownerAt(p,month)}));
  const checked=(currentFile?.rows||[]).map(r=>{
    const p=included.get(r.number);
    const owner=p&&p.name===r.name?ownerAt(p,month):null;
    return {...r,warning:owner===r.owner?'':owner?'当月生效 '+owner+'，需核对':'未匹配当月档案，需核对'};
  });
  const warnings=checked.filter(r=>r.warning).length;
  const list=(title,rows,expanded=false)=>'<details class="rsGroup" '+(expanded?'open':'')+'><summary>'+
    title+' · '+rows.length+' 人</summary><ul>'+rows.map(r=>'<li><span><b>'+esc(r.name)+'</b> · '+esc(r.number)+
    (r.row?'<small>第 '+esc(r.row)+' 行</small>':'')+'</span><span>'+(r.row?'原表考核人 ':'考核人 ')+esc(r.owner)+
    (r.warning?'<small class="rsConflict">'+esc(r.warning)+'</small>':'')+
    (r.added&&version?'<em>新增</em>':r.removed?'<em>移出</em>':'')+'</span></li>').join('')+
    (rows.length?'':'<li>暂无人员</li>')+'</ul></details>';
  const older=previous.length?'<details id="rosterHistory"><summary>历史名单 · '+previous.length+
    ' 版</summary>'+previous.map(h=>list('第 '+esc(h.version)+' 版 · '+esc(h.at)+' 确认',h.rows)).join('')+'</details>':'';
  const current=version?
    '<b>当前生效 · 第 '+version+' 版</b>'+
    (currentFile?'<small class="rsWhen">'+esc(currentFile.at)+' 确认</small>'+
      (warnings?'<p class="rsConflict">'+warnings+' 人的档案或考核关系有变，请展开名单内记录核对。</p>':'')+
      list('名单内',checked):'<p>原始名单暂不可查，请刷新后核对。</p>')+list('名单外',outside)+older:
    '<b>本月未导入</b><p>当前按 '+active.length+' 名在职员工展示，不能据此判定漏考。</p>';
  dialog('应考名单 · '+esc(month),'<section id="rosterPanel"><div id="rosterCurrent">'+current+'</div>'+
    '<p>请上传当月完整名单，一人一行。模板含 3 名虚构员工，请按需修改。月份和工号用文本格式，保留工号前导零。</p>'+
    '<div class="rsActions">'+btn('rosterTemplate','下载虚构模板')+btn('rosterPick','选择 Excel 预览','primary')+
    '<input type="file" id="rosterFile" accept=".xlsx" hidden></div><p id="rosterError" role="alert"></p>'+
    '<div id="rosterPreview" aria-live="polite"></div></section>');
  const modal=$('dialog'), error=$('rosterError'), preview=$('rosterPreview'), file=$('rosterFile');
  const pick=$('rosterPick'), template=$('rosterTemplate');
  const activeDialog=()=>modal.open&&preview.isConnected&&roleView.role==='hr'&&roleView.month===month;
  const request=async(path,body)=>{
    const headers={'X-HR-Demo':'1'};
    if(typeof body==='string')headers['Content-Type']='application/json';
    const response=await demoFetch('/roster-'+path,{method:body?'POST':'GET',headers,body});
    if(!response.ok)throw Error((await response.json()).message||'读取名单失败');
    return path==='template'?response.blob():response.json();
  };
  template.onclick=async()=>{
    template.disabled=true;
    error.textContent='';
    try{
      const blob=await request('template');
      if(!activeDialog())return;
      const a=document.createElement('a');
      a.href=URL.createObjectURL(blob);
      a.download='应考名单_虚构模板_'+month+'.xlsx';
      a.click();
      setTimeout(()=>URL.revokeObjectURL(a.href),3000);
    }catch(e){error.textContent=e.message}
    finally{template.disabled=false}
  };
  pick.onclick=()=>file.click();
  file.onchange=async()=>{
    const f=file.files[0];
    file.value='';
    if(!f||sending)return;
    error.textContent='';
    preview.replaceChildren();
    if(!f.name.toLowerCase().endsWith('.xlsx')||!f.size||f.size>2097152){
      error.textContent='请选择 2 MB 以内的非空 .xlsx 文件';
      return;
    }
    pick.disabled=true;pick.textContent='正在核对…';
    try{
      const check=await request('preview',f);
      if(!activeDialog())return;
      if(check.month!==month||!check.ticket)throw Error('预览与当前月份不符，请重新选择文件');
      const next=check.version+1;
      preview.innerHTML='<h3 tabindex="-1">导入预览 · '+esc(month)+'</h3>'+
        (check.changed?'<p>新增 '+check.added+' 人，移出 '+check.removed+' 人。确认后按第 '+next+
          ' 版名单统计，保留历史名单和考评记录。</p>':
          '<p>与当前第 '+check.version+' 版一致，无需重复导入。</p>')+
        list('名单内',check.rows,true)+list('名单外',check.outside,check.removed>0)+
        '<div class="rsActions">'+btn('rosterCancel',check.changed?'取消':'关闭')+
        (check.changed?btn('rosterConfirm','确认应考 '+check.rows.length+' 人','primary'):'')+'</div>';
      preview.querySelector('h3').focus();
      $('rosterCancel').onclick=()=>modal.close();
      if(!check.changed)return;
      const save=$('rosterConfirm'), cancel=$('rosterCancel');
      save.onclick=async()=>{
        if(sending||!activeDialog())return;
        sending=true;
        cancel.disabled=save.disabled=pick.disabled=template.disabled=$('close').disabled=true;
        save.textContent='正在保存…';
        try{
          await request('confirm',JSON.stringify({ticket:check.ticket}));
        }catch(e){
          error.textContent=e.message+'，请重新预览。';
          preview.replaceChildren();
          return;
        }finally{
          sending=false;pick.disabled=template.disabled=$('close').disabled=false;
        }
        modal.close();
        await openHR('desk');
        toast(month+' 应考名单已确认 · 第 '+next+' 版 · '+check.rows.length+' 人');
      };
    }catch(e){error.textContent=e.message}
    finally{pick.disabled=false;pick.textContent='重新选择文件'}
  };
}

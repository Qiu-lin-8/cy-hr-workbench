'use strict';

// Personal calendar entries never change HR workflow state.
(()=>{
  const pad=n=>String(n).padStart(2,'0');
  const iso=d=>[d.getFullYear(),pad(d.getMonth()+1),pad(d.getDate())].join('-');
  const today=()=>iso(new Date());
  function shift(s,steps){
    const d=new Date(s+'T12:00:00');
    d.setDate(d.getDate()+steps);
    return iso(d);
  }
  const valid=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&d>='1900-01-01'&&d<='2099-12-31'&&shift(d,0)===d;
  const dateText=d=>Number(d.slice(5,7))+'月'+Number(d.slice(-2))+'日';
  const weekday=d=>'周'+'日一二三四五六'[new Date(d+'T12:00:00').getDay()];
  const now=()=>{const d=new Date();return pad(d.getHours())+':'+pad(d.getMinutes())};
  const account=()=>window.hrAccount?.name||(document.documentElement.dataset.accounts==='on'?'signed-in':'');
  const key=()=> 'cy.hr.agenda.v1:'+JSON.stringify([roleView.role,roleView.subject||'',...(account()?[account()]:[])]);
  // The index is stored with existing calendar entries. Keep it independent of card display order.
  const keys=['','staffing','hiring','training','performance','incentives','relations'];
  const modules=()=>roleView.role==='employee'?['个人日程','我的档案','','我的培训','我的业绩']:
    ['个人日程',...keys.slice(1,roleView.role==='manager'?5:7).map(k=>moduleNames[k])];
  const permittedModule=m=>m>0&&keys[m]&&['hr','boss'].includes(roleView.role)&&hasModules();
  const linked=m=>permittedModule(m)&&typeof window.goBusiness==='function';
  const category=m=>modules()[m]||'个人日程';
  const paths={prev:'M15 6l-6 6 6 6',next:'M9 6l6 6-6 6',plus:'M5 12h14M12 5v14',check:'M4 12l5 5L20 6',close:'M6 6l12 12M18 6L6 18',
    pencil:'M15 5l4 4M4 20l5-1L21 7a3 3 0 0 0-4-4L5 15z',undo:'M9 6l-5 5 5 5M4 11h10a6 6 0 0 1 6 6v2'};
  const icon=(name,size=16)=>'<svg aria-hidden="true" width="'+size+'" height="'+size+'" viewBox="0 0 24 24" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="2" fill="none"><path d="'+paths[name]+'"/></svg>';
  const action=(name,content,cls='',label='',extra='')=>'<button type="button" data-fa="'+esc(name)+'" class="'+cls+'" '+(label?'aria-label="'+esc(label)+'" title="'+esc(label)+'"':'')+' '+extra+'>'+content+'</button>';
  const empty=text=>'<p class="faEmpty">'+text+'</p>';
  let panel,notice,expiry,owner='',day='',timer;
  let planner=null,channel;
  try{channel=new BroadcastChannel('hr-planner')}catch{}
  const volatile=new Map();
  function init(){
    if(panel)return;
    panel=document.createElement('dialog');
    panel.className='faScope faDialog';
    panel.setAttribute('aria-labelledby','faTitle');
    notice=document.createElement('div');
    notice.className='faScope faNotice';
    notice.setAttribute('role','status');
    notice.hidden=true;
    document.body.append(panel,notice);
    panel.addEventListener('close',()=>{if(!panel.open)panel.replaceChildren()});
    panel.addEventListener('submit',save);
    panel.addEventListener('input',e=>e.target.setCustomValidity?.(''));
  }
  function ensure(){
    init();
    if(owner===key())return;
    owner=key();day=today();planner=null;
    if(panel.open)panel.close();
    notice.hidden=true;
  }
  function seed(){
    // Generic reminders, explicitly labelled. No sample personnel or links to transaction records.
    const reminders=({
      hr:[['09:30','核对招聘进度',2],['14:00','整理培训材料',3],['16:30','准备考评沟通',4]],
      boss:[['09:00','查看经营简报',0],['14:30','梳理团队用人计划',1],['16:00','回顾考评进度',4]],
      manager:[['09:30','团队晨会',0],['14:00','准备带教材料',3],['16:30','梳理团队目标',4]],
      employee:[['09:00','整理今日工作',0],['14:00','复习培训内容',3],['17:00','记录工作进展',4]]
    })[roleView.role]||[];
    return reminders.map(([time,title,m],i)=>({id:'demo'+i,date:today(),time,title,m,note:'本机日程示例，可调整或删除。',sample:true,done:false}));
  }
  const inScope=p=>p===planner&&p.owner===key();
  function legacy(){
    if(account())return null;
    try{
      const rows=JSON.parse(localStorage.getItem(owner));
      return Array.isArray(rows)?rows:null;
    }catch{return null}
  }
  function message(text){
    if(!panel.open)return flash(text);
    let target=panel.querySelector('.faProblem');
    if(!target){
      target=document.createElement('p');
      target.className='faProblem';target.setAttribute('role','alert');
      panel.querySelector('.faBody').prepend(target);
    }
    target.textContent=text;panel.scrollTop=0;
  }
  function syncLabel(){
    if(planner?.mode==='server')return account()?'本机数据库 · 本人账号':'本机数据库 · 按演示视角区分';
    if(planner?.mode==='browser')return volatile.has(owner)?'浏览器存储受限，仅本页有效':'当前后端不支持日程同步，仅存于本浏览器';
    return '日程未能载入，请刷新重试';
  }
  async function request(data){
    const resp=await demoFetch('/planner',{method:'POST',headers:{'X-HR-Demo':'1','Content-Type':'application/json'},
      body:JSON.stringify(data),signal:AbortSignal.timeout(12000)});
    const result=await resp.json();
    if(!resp.ok)throw Error(result.message||'日程服务不可用');
    return result;
  }
  function adopt(p,snapshot){
    p.mode='server';p.revision=snapshot.revision;p.rows=snapshot.events||[];
  }
  window.loadPlanner=async()=>{
    ensure();
    const p=planner={owner,mode:'loading',rows:[],revision:0};
    try{
      const remote=await request({});
      if(!inScope(p))return;
      if(remote.browserOnly){
        if(!account()){
          p.mode='browser';p.rows=volatile.get(owner)||legacy()||seed();
          return;
        }
        throw Error('账号模式需要本机数据库');
      }
      adopt(p,remote);
      if(account())return;
      // Only import the local list automatically into an empty, never-saved calendar.
      const previous=legacy();
      if(remote.events===null){
        const saved=await request({revision:0,events:previous||seed()});
        if(!inScope(p))return;
        adopt(p,saved);
        if(!saved.conflict){
          if(previous)try{localStorage.removeItem(owner)}catch{}
          return;
        }
      }
      if(previous?.length)p.importable=previous;
    }catch{
      if(inScope(p))p.mode='error';
    }
  };
  async function sync(manual=false){
    const p=planner;
    if(!p||p.mode!=='server'||!inScope(p)||p.saving||p.syncing||panel.open||switching||!document.querySelector('.faAgenda'))return;
    p.syncing=true;
    const version=p.revision;
    try{
      const latest=await request({});
      if(!inScope(p)||panel.open||p.saving||version!==p.revision)return;
      if(latest.revision!==version){adopt(p,latest);refresh()}
      if(manual===true)flash('已同步本机日程');
    }catch{
      if(manual===true&&inScope(p))flash('同步失败，仍显示上次记录。请稍后重试。');
    }finally{p.syncing=false}
  }
  if(channel)channel.onmessage=sync;
  window.addEventListener('focus',sync);
  setInterval(()=>{if(!document.hidden)sync()},15000);
  async function store(list){
    const p=planner;
    if(!p||!inScope(p)||p.saving)return false;
    if(p.mode==='browser'&&!account()){
      p.rows=list;
      try{localStorage.setItem(owner,JSON.stringify(list));volatile.delete(owner)}
      catch{volatile.set(owner,list)}
      return true;
    }
    if(p.mode!=='server'){message(syncLabel());return false}
    p.saving=true;
    const controls=[...panel.querySelectorAll('input,select,textarea,button')].filter(el=>!el.disabled);
    controls.forEach(el=>el.disabled=true);
    panel.oncancel=e=>e.preventDefault();
    try{
      const result=await request({revision:p.revision,events:list});
      if(!inScope(p))return false;
      if(result.browserOnly)throw Error('当前服务不支持持久化');
      adopt(p,result);
      if(result.conflict){
        refresh();
        const form=panel.querySelector('form');
        if(panel.open&&form){
          if(form.dataset.key){
            form.dataset.key='';
            form.querySelector('[type=submit]').textContent='另存为新日程';
            message('原日程已有其他修改，未覆盖。请保留本次输入为新日程，或取消后核对最新记录。');
          }else message('其他页面已更新日程，已载入最新记录。本次内容未保存，请再次确认。');
        }else{
          panel.close();
          flash('其他页面已更新日程。本次未保存，请核对后重试。');
        }
        return false;
      }
      channel?.postMessage('saved');
      return true;
    }catch(err){
      if(inScope(p))message('未确认保存，请检查日程或刷新后核对。'+(err.name==='Error'?err.message:''));
      return false;
    }finally{
      p.saving=false;controls.forEach(el=>el.disabled=false);panel.oncancel=null;
    }
  }
  function events(){
    ensure();
    const rows=planner?.rows||[];
    return rows.filter(e=>e&&typeof e.id==='string'&&/^[\w-]+$/.test(e.id)&&valid(e.date)&&
      typeof e.title==='string'&&typeof e.time==='string'&&/^([01]\d|2[0-3]):[0-5]\d$/.test(e.time)&&
      Number.isInteger(e.m)&&modules()[e.m]).map(e=>({...e})).sort((a,b)=>(a.date+a.time).localeCompare(b.date+b.time));
  }
  function eventRow(e,short){
    const done=e.done?'撤销完成':'完成日程';
    return '<article class="faEvent faTone'+e.m+(e.done?' faChecked':'')+'" data-fa-id="'+e.id+'">'+
      action('tick:'+e.id,'<span>'+icon('check')+'</span>','faTick',done+' · '+e.title,'aria-pressed="'+!!e.done+'"')+
      action('event:'+e.id,'<time>'+e.time+'</time><span class="faCopy"><b>'+esc(e.title)+'</b><small>'+category(e.m)+(e.sample?' · 示例':'')+(e.done?' · 已完成':'')+'</small></span>'+icon('next'),'faOpen','查看日程 · '+e.title)+
      (short?'':action('edit:'+e.id,icon('pencil'),'faIcon','编辑日程 · '+e.title))+'</article>';
  }
  function agenda(date,short,rows){
    const list=rows.filter(e=>e.date===date);
    const title=short?'今日日程':(date===today()?'今天':dateText(date));
    return '<section class="faScope faCard faAgenda'+(short?' faShort':'')+'"><div class="faBetween"><h2>'+title+' <small>'+list.filter(e=>e.done).length+
      ' / '+list.length+' 已完成</small></h2>'+(planner?.mode==='error'?action('reload','重试','faSoft'):action('add',icon('plus')+'添加日程','faSoft'))+'</div>'+
      (planner?.mode==='error'?'<p class="faProblem">'+syncLabel()+'</p>':'')+
      (planner?.importable?action('merge','合并此浏览器原有日程（'+planner.importable.length+' 项）','faSoft'):'')+
      '<div class="faEvents">'+(list.map(e=>eventRow(e,short)).join('')||empty('这一天还没有安排'))+'</div>'+
      (short?action('calendar','查看全部日程'+icon('next',15),'faAll'):'')+'</section>';
  }
  function calendar(){
    const rows=events(),monday=shift(day,-((new Date(day+'T12:00:00').getDay()+6)%7));
    const days=Array.from({length:7},(_,i)=>shift(monday,i));
    const future=rows.filter(e=>e.date>day&&!e.done);
    return '<div class="faScope faCalendar"><section class="faCard faWeek"><div class="faBetween"><div class="faFlex">'+
      action('prev',icon('prev',19),'faIcon','上一周',valid(shift(day,-7))?'':'disabled')+
      '<input type="date" class="faDate" aria-label="查看日期" value="'+day+'" min="1900-01-01" max="2099-12-31">'+
      action('next',icon('next',19),'faIcon','下一周',valid(shift(day,7))?'':'disabled')+'</div>'+action('today','回到今天','faSoft')+'</div>'+
      '<div class="faDays">'+days.map(d=>action('day:'+d,'<small>'+(d===today()?'今天':weekday(d))+'</small><b>'+Number(d.slice(-2))+'</b>'+
        (rows.some(e=>e.date===d)?'<i></i>':''),'',d+' '+weekday(d),valid(d)?'aria-pressed="'+(d===day)+'"':'disabled')).join('')+'</div></section>'+
      '<div class="faLayout">'+agenda(day,false,rows)+'<section class="faCard faUpcoming"><h2>后续安排</h2>'+
      (future.map(e=>action('goto:'+e.id,'<span>'+(e.date.slice(0,4)===day.slice(0,4)?dateText(e.date):e.date)+' · '+e.time+'</span><b>'+esc(e.title)+'</b>'+icon('next'),'faUpcomingRow')).join('')||empty('暂无后续日程'))+
      '</section></div><p class="faNote">'+syncLabel()+'。勾选不会变更业务状态。'+
      (planner?.mode==='server'?action('sync','同步日程','faPlain'):'')+'</p></div>';
  }
  function flash(message,button=''){
    clearTimeout(expiry);
    const host=document.querySelector('#businessCard[open]')||document.body;
    if(notice.parentNode!==host)host.append(notice);
    notice.innerHTML=esc(message)+(volatile.has(owner)?' · 浏览器存储受限，仅本页有效':'')+button;
    notice.hidden=false;
    expiry=setTimeout(()=>notice.hidden=true,5000);
  }
  function display(title,html){
    notice.hidden=true;
    panel.innerHTML='<div class="faBetween"><h2 id="faTitle">'+esc(title)+'</h2>'+action('close',icon('close',18),'faIcon','关闭')+'</div>'+html;
    if(!panel.open)panel.showModal();
    panel.scrollTop=0;
    panel.querySelector('[autofocus]')?.focus();
  }
  function show(id){
    const e=events().find(row=>row.id===id);
    if(!e){flash('该日程已移除或不属于当前视角');return}
    display(e.title,'<div class="faBody"><b>'+e.date+'　'+weekday(e.date)+'　'+e.time+'</b><span>'+category(e.m)+' · '+(e.done?'已完成':'未完成')+'</span>'+
      '<p class="faMemo">'+esc(e.note||'暂无备注')+'</p>'+
      (linked(e.m)?action('module:'+id,'进入关联业务 · '+esc(category(e.m))+icon('next'),'faSoft'):'')+
      '<small>仅改变个人日程，不代办审批或业务。</small><div class="faFoot">'+
      action('remove:'+id,'删除','faDelete')+action('edit:'+id,icon('pencil')+'编辑','faPlain')+
      action('tick:'+id,e.done?icon('undo')+'撤销完成':icon('check')+'完成日程','faPrimary')+'</div></div>');
  }
  function editor(e,m=0){
    const date=e?.date||(!m&&document.querySelector('.faCalendar')?day:today());
    const title=e?.title||(m?'跟进'+category(m):'');
    const selected=e?.m??m;
    display((e?'编辑':'添加')+'日程','<form class="faBody" data-key="'+(e?.id||'')+'">'+
      '<label>日程名称<input name="title" maxlength="60" required autofocus placeholder="例如  与销售主管核对回款" value="'+esc(title)+'"></label>'+
      '<div class="faFields"><label>日期<input type="date" name="date" value="'+date+'" min="1900-01-01" max="2099-12-31" required></label>'+
      '<label>时间<input type="time" name="time" value="'+(e?.time||(date===today()?now():'09:00'))+'" required></label></div>'+
      '<label>关联业务<select name="module">'+modules().map((m,i)=>m?'<option value="'+i+'" '+(selected===i?'selected':'')+'>'+m+'</option>':'').join('')+'</select></label>'+
      '<label>备注 <small>选填</small><textarea name="note" rows="3" maxlength="300" placeholder="补充地点或准备资料">'+esc(e?.note)+'</textarea></label>'+
      '<small>'+syncLabel()+'。请勿填写敏感信息。</small><div class="faFoot">'+action('close','取消','faPlain')+
      '<button class="faPrimary" type="submit">'+icon('check')+'保存日程</button></div></form>');
  }
  async function save(ev){
    ev.preventDefault();
    if(key()!==owner){ensure();return}
    const form=ev.target,data=new FormData(form),field=form.elements.namedItem('title');
    const title=data.get('title').trim(),date=data.get('date'),time=data.get('time');
    if(!title){field.setCustomValidity('请填写日程名称');field.reportValidity();return}
    if(!valid(date))return;
    const list=events(),id=form.dataset.key;
    const existing=list.find(e=>e.id===id);
    if(id&&!existing){panel.close();refresh();flash('该日程已删除');return}
    const row=existing||{id:crypto.randomUUID(),done:false};
    Object.assign(row,{date,time,title,m:Number(data.get('module')),note:data.get('note').trim(),sample:false});
    if(!existing)list.push(row);
    if(!await store(list))return;
    panel.close();day=date;
    refresh(row.id,false,!document.querySelector('#businessCard[open]'));
    flash((existing?'已更新':'已添加')+' · '+dateText(date)+' '+time,action('event:'+row.id,'查看'));
  }
  function refresh(id,animate=false,bring=false){
    const full=document.querySelector('.faCalendar');
    const target=full||document.querySelector('.faAgenda.faShort');
    if(!target)return;
    const prev=target.querySelector('.faEvents')?.scrollTop||0;
    target.outerHTML=full?calendar():window.fusionAgenda();
    const list=document.querySelector('.faEvents');
    if(!list)return;
    list.scrollTop=prev;
    const card=[...list.children].find(el=>el.dataset.faId===id);
    if(!id||!card||document.querySelector('#businessCard[open]'))return;
    if(animate)card.classList.add('faCelebrate');
    if(bring){
      card.scrollIntoView({block:'nearest'});
      if(!animate)card.classList.add('faArrival');
    }
    card.querySelector('.faTick')?.focus({preventScroll:true});
  }
  function setDay(d,focus){
    if(!valid(d))return;
    day=d;refresh();
    const target=document.querySelector('.faDays [aria-pressed="true"]');
    if(focus)target?.focus({preventScroll:true});
  }
  document.addEventListener('change',ev=>{
    if(!ev.target.matches('.faCalendar .faDate'))return;
    if(valid(ev.target.value))setDay(ev.target.value);
    else ev.target.value=day;
  });
  document.addEventListener('click',async ev=>{
    const hit=ev.target.closest('.faScope [data-fa]');
    if(!hit||hit.disabled)return;
    if(owner!==key()){ensure();refresh();return}
    const [cmd,id]=hit.dataset.fa.split(':');
    if(planner?.saving)return;
    if(cmd==='sync')return sync(true);
    if(cmd==='reload'){await window.loadPlanner();refresh();return}
    if(cmd==='merge'&&planner?.importable&&!account()){
      const imported=events();
      for(const e of planner.importable){
        if(!e||typeof e!=='object'){flash('原日程格式异常，请保留本地数据。');return}
        const existing=imported.find(x=>x.id===e.id);
        if(existing&&(e.sample||['time','date','title','note','m','done'].every(k=>existing[k]===e[k])))continue;
        imported.push(existing?{...e,id:crypto.randomUUID()}:e);
      }
      if(await store(imported)){
        try{localStorage.removeItem(owner)}catch{}
        delete planner.importable;
        refresh();flash('旧日程已合并，保留两边不同的修改。');
      }
      return;
    }
    if(cmd==='calendar'){day=today();return openHR('calendar',null,true)}
    if(cmd==='day')return setDay(id,true);
    if(cmd==='today')return setDay(today(),true);
    if(cmd==='prev'||cmd==='next')return setDay(shift(day,cmd==='prev'?-7:7),true);
    if(cmd==='close')return panel.close();
    if(cmd==='add')return editor();
    const list=events(),row=list.find(e=>e.id===id);
    if(!row){panel.close();refresh();flash('该日程已移除');return}
    if(cmd==='event')return show(id);
    if(cmd==='module'&&linked(row.m)){
      panel.close();
      if(document.querySelector('#businessCard[open]')&&deskModule===keys[row.m])return;
      return window.goBusiness(keys[row.m]);
    }
    if(cmd==='edit')return editor(row);
    if(cmd==='goto'){day=row.date;return refresh(id,false,true)}
    if(cmd==='remove'){
      return display('删除日程','<div class="faBody"><p class="faMemo">确定删除「'+esc(row.title)+'」吗？相关业务记录将保留。</p><div class="faFoot">'+
        action('event:'+id,'取消','faPlain')+action('delete:'+id,'确认删除','faPrimary')+'</div></div>');
    }
    if(cmd==='delete'){
      if(await store(list.filter(e=>e.id!==id))){panel.close();refresh();flash('已删除日程')}
      return;
    }
    if(cmd==='tick'||cmd==='undo'){
      row.done=cmd==='tick'&&!row.done;
      if(!await store(list))return;
      const hadDialog=panel.open;
      if(hadDialog){panel.close();day=row.date}
      refresh(id,row.done,hadDialog);
      flash(row.done?'已完成日程':'已恢复为未完成',row.done?action('undo:'+id,'撤销'):'');
    }
  });
  window.fusionAgenda=()=>agenda(today(),true,events());
  window.fusionCalendar=calendar;
  window.fusionEvents=()=>events().map(({id,title,date,time})=>({id,title,date,time}));
  window.showFusionEvent=show;
  window.scheduleModule=module=>{
    ensure();
    const m=keys.indexOf(module);
    if(!permittedModule(m)||panel.open)return false;
    editor(null,m);
    return true;
  };
  window.bindFusionAgenda=()=>{
    ensure();
    clearTimeout(timer);
    const midnight=new Date();midnight.setHours(24,0,0,0);
    timer=setTimeout(()=>{if(document.querySelector('.faAgenda')){refresh();window.bindFusionAgenda()}},midnight-Date.now()+100);
  };
  window.addEventListener('storage',ev=>{
    if(!account()&&planner?.mode==='browser'&&(ev.key===owner||ev.key===null)&&owner===key()){
      planner.rows=legacy()||[];
      notice.hidden=true;
      refresh();
    }
  });
})();

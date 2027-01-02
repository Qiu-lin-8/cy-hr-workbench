'use strict';

// All suggestions use only the current scoped view. Never store names or queries across roles.
(()=>{
  const icons={
    find:'M21 21l-5.3-5.3 M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0',
    close:'M6 6l12 12 M18 6 6 18',go:'M6 18 18 6M6 6h12v12',
    employee:'M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M4 21v-2a5 5 0 0 1 5-5h6a5 5 0 0 1 5 5v2',
    candidate:'M6 3h8l5 5v13H5V3h1 M14 3v6h5 M9 13h6 M9 17h4',
    task:'M8 5H4v16h16V5h-4 M8 3h8v4H8z M8 14l3 3 5-6',
    event:'M4 5h16v16H4z M8 3v4 M16 3v4 M4 10h16 M9 14h1 M14 14h1 M9 17h1',
    chart:'M3 3v17h18 M7 15l4-5 4 3 5-8'
  };
  const icon=(path,size=17)=>'<svg width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+path+'"/></svg>';
  const aliases={
    staffing:'组织架构 编制 补员 缺编 申请 人员配置',hiring:'简历 入职 面试 招人 录用',
    training:'课程 带教 学习 复训',performance:'考评 考核 复核 KPI 评分 目标',
    incentives:'工资 奖金 激励 薪资 调薪 社保 营销 复核',relations:'转岗 离职 试用期 人事异动 交接 合同 续签 回访'
  };
  const normalize=s=>String(s??'').normalize('NFKC').toLowerCase().trim();
  const blocked=()=>!flowState||switching||sending||busy||!!document.querySelector('dialog[open]');

  async function modulePage(key){
    if(!hasModules()||!Object.hasOwn(moduleNames,key))return;
    deskModule='';
    await openHR('desk',null,true);
    if(viewId==='desk'&&hasModules())changeModule(key);
  }
  async function assigned(t){
    deskModule='';
    if(t.month&&t.month!==roleView.month)await changeMonth(t.month,'desk');
    else await openHR('desk',null,true);
    if(viewId!=='desk'||!hasModules())return;
    const row=[...live.querySelectorAll('[data-topic]')].find(el=>el.dataset.topic===t.topic);
    if(!row){
      if(t.module==='employees')showHubList('unknown');
      else if(t.module)changeModule(t.module);
      else toast('当前工作月未找到该交办，请刷新。');
      return;
    }
    const section=row.closest('details');
    if(section)section.open=true;
    row.focus({preventScroll:true});row.scrollIntoView({block:'center'});
  }
  async function record(dest,key,check){
    if(!permitted(dest))return;
    if(dest==='home'){
      selectPage('home');filter='all';selected=key;$('search').value='';render();
      $('detail')?.scrollIntoView({block:'nearest'});
    }else{
      if(dest==='reviews'||dest==='employees')monthById[key]=roleView.month;
      await openHR(dest,key,true);
      if(key)$('archive')?.scrollIntoView({block:'start'});
    }
    if(check)toast('请核对人员映射和当月档案。');
  }
  async function personal(index){
    await openHR('desk',null,true);
    live.querySelectorAll('.selfGrid>section')[index]?.scrollIntoView({block:'start'});
  }

  function entries(value){
    const terms=normalize(value).split(/\s+/),quick=!terms[0],matches=[];
    function add(title,sub,keywords,path,run){
      const words=normalize([title,sub,keywords].join(' '));
      if(terms.every(q=>words.includes(q)))matches.push({title,sub,path,run});
    }
    const {role,month,subject}=roleView;
    const employee=role==='employee',hr=role==='hr';
    if(hasModules()){
      Object.entries(moduleNames).forEach(([key,label],i)=>add(label,'业务模块',aliases[key],moduleIcons[i],()=>modulePage(key)));
    }else if(employee){
      const p=flowState.people.find(p=>p.number===subject);
      if(p){
        add(p.name,'我的档案 · '+p.number,'员工 工号 '+p.number,icons.employee,()=>personal(0));
        add('我的培训','个人记录',p.training?.map(t=>t.course).join(' '),moduleIcons[2],()=>personal(0));
        const review=reviewAt(p,month);
        add('我的绩效',review?'已发布结果':'个人考评','月考 考核 反馈',moduleIcons[3],()=>personal(1));
        const receipt=review&&flowState.feedback?.find(x=>x.version===review.version&&x.month===month);
        if(review&&!['ack','open'].includes(receipt?.status)){
          add('确认收到考评结果','待办 · '+month,'签收 回执 绩效',icons.task,()=>personal(1));
        }
      }
    }else if(permitted('employees')){
      add('团队档案','员工名册','团队 人员 员工',icons.employee,()=>record('employees'));
      add('团队考核','绩效考核','团队 考评 复核',moduleIcons[3],()=>record('reviews'));
    }
    if(!employee&&(!quick||!hasModules())){
      add('绩效看板','数据分析','绩效 趋势 成绩 业绩',icons.chart,()=>openHR('dashboard',null,true));
    }
    if(quick)return matches;
    if(permitted('calendar'))add('今日日程','日历','安排 提醒',icons.event,()=>openHR('calendar',null,true));
    if(permitted('inbox'))add('待办中心','工作清单','待办 清单',icons.task,()=>{
      deskFilter='priority';deskOwner='';return openHR('inbox',null,true);
    });
    if(permitted('operations'))add('经营分析','销售数据','区域 销售 主管 品类',icons.chart,()=>openHR('operations',null,true));
    if(!employee&&permitted('employees')){
      for(const p of flowState.people){
        if(role==='manager'&&(!p.visibleMonths?.includes(month)||ownerAt(p,month)!==subject))continue;
        add(p.name,'员工档案 · '+p.number,['工号',p.code,departmentAt(p,month),positionAt(p,month)].join(' '),icons.employee,()=>record('employees',p.employee));
      }
    }
    if(hr){
      for(const c of flowState.candidates){
        add(c.name,'候选人 · '+(phases[c.stage]||c.stage),['简历',c.role,c.department,c.requestRef,c.email,c.source].join(' '),icons.candidate,()=>record('hiring',c.id));
      }
    }
    if(!employee){
      for(const category of deskCases().categories){
        if(category.id==='published'||(['new','draft'].includes(category.id)&&!hasRoster(month)))continue;
        for(const item of category.items){
          if(!permitted(item.dest))continue;
          const period=item.dest==='home'?data?.month:month;
          add(item.name+' · '+item.desc,'待办 · '+category.title+(item.dest==='home'?' · '+period:''),
            [item.owner,item.number,period,item.dest==='reviews'?'绩效 考核':''].join(' '),
            icons.task,()=>record(item.dest,item.key,item.check));
        }
      }
    }
    if(hasModules()&&flowState.work){
      const {options,items,previous}=flowState.work;
      for(const t of [...items,...previous]){
        if(t.stage==='closed')continue;
        add(t.label,'交办 · '+t.due,['待办',t.handler,workStates[t.stage]].join(' '),icons.task,()=>assigned(t));
      }
      for(const t of options){
        add(t.label,'待办 · '+t.count+' '+t.unit,moduleNames[t.module],icons.task,
          ()=>t.module==='employees'?showHubList('unknown'):modulePage(t.module));
      }
    }
    for(const evt of window.fusionEvents?.()||[]){
      add(evt.title,'日程 · '+[evt.date,evt.time].filter(Boolean).join(' '),'',icons.event,()=>window.showFusionEvent(evt.id));
    }
    return matches;
  }

  window.fusionSearch=()=>{
    const placeholder=roleView.role==='employee'?'搜索我的档案、培训、绩效或日程':'搜索业务、人员、待办或日程';
    return '<div class="fusionFinder"><div class="fsField">'+icon(icons.find,19)+
      '<input id="fusionQuery" type="text" role="combobox" aria-controls="fusionMatches" aria-expanded="false" aria-autocomplete="list" autocomplete="off" enterkeyhint="search" maxlength="90" aria-label="'+placeholder+'" placeholder="'+placeholder+'">'+
      '<kbd>'+(/Mac|iPhone|iPad/.test(navigator.platform)?'⌘ K':'Ctrl K')+'</kbd>'+
      '<button type="button" class="fsClear" aria-label="清空搜索" hidden>'+icon(icons.close)+'</button></div>'+
      '<div id="fusionMatches" role="listbox" aria-label="工作台搜索结果" hidden></div></div>';
  };

  let controller;
  window.bindFusionSearch=()=>{
    controller?.abort();
    const input=$('fusionQuery'),box=$('fusionMatches');
    if(!input||!box)return;
    controller=new AbortController();
    const root=input.closest('.fusionFinder'),clear=root.querySelector('.fsClear'),hint=root.querySelector('kbd');
    const on=(el,type,fn)=>el.addEventListener(type,fn,{signal:controller.signal});
    let list=[],index=-1,token='';
    function hide(){
      box.hidden=true;box.replaceChildren();list=[];index=-1;
      input.setAttribute('aria-expanded','false');input.removeAttribute('aria-activedescendant');
    }
    function find(){
      if(blocked()||!root.isConnected)return hide();
      const word=input.value.trim();
      token=viewToken;list=entries(word);index=-1;
      clear.hidden=!word;hint.hidden=!!word;
      box.innerHTML='<div class="fsCount" role="presentation">'+(word?'找到 '+list.length+' 项':'快速进入')+'</div>'+
        list.map((r,i)=>'<div role="option" aria-selected="false" id="fsRow'+i+'" data-fs="'+i+'"><span>'+icon(r.path)+'</span><b>'+esc(r.title)+'</b><small>'+esc(r.sub)+'</small>'+icon(icons.go,15)+'</div>').join('')+
        (list.length?'':'<p>当前视角下未找到匹配内容，试试姓名、工号或业务简称。</p>');
      box.scrollTop=0;box.hidden=false;
      box.classList.toggle('fsAbove',input.getBoundingClientRect().top>innerHeight*.6);
      input.setAttribute('aria-expanded','true');input.removeAttribute('aria-activedescendant');
    }
    async function choose(i){
      const result=list[i];
      if(!result||token!==viewToken||blocked())return hide();
      hide();input.value='';clear.hidden=true;hint.hidden=false;input.blur();
      try{await result.run()}catch(e){toast(e.message||'记录已变化，请重新搜索。')}
    }
    on(input,'focus',find);on(input,'input',find);
    on(input,'click',()=>{if(box.hidden)find()});
    on(input,'keydown',e=>{
      if(e.isComposing||e.keyCode===229)return;
      if(e.key==='Escape'||e.key==='Tab'){hide();return}
      if(!['Enter','ArrowDown','ArrowUp'].includes(e.key))return;
      e.preventDefault();
      if(box.hidden)find();
      if(!list.length)return;
      if(e.key==='Enter'){choose(Math.max(index,0));return}
      if(index>=0)$('fsRow'+index).setAttribute('aria-selected','false');
      index=e.key==='ArrowDown'?(index+1)%list.length:(index<=0?list.length:index)-1;
      const row=$('fsRow'+index);
      row.setAttribute('aria-selected','true');input.setAttribute('aria-activedescendant',row.id);
      row.scrollIntoView({block:'nearest'});
    });
    on(clear,'click',()=>{input.value='';input.focus();find()});
    on(box,'mousedown',e=>e.preventDefault());
    on(box,'click',e=>{const row=e.target.closest('[data-fs]');if(row)choose(Number(row.dataset.fs))});
    on(document,'pointerdown',e=>{if(!box.hidden&&!root.contains(e.target))hide()});
    on(document,'focusin',e=>{if(!box.hidden&&!root.contains(e.target))hide()});
    on(document,'keydown',e=>{
      if(!root.isConnected||!input.getClientRects().length||blocked()||e.isComposing)return;
      if((e.ctrlKey||e.metaKey)&&!e.altKey&&e.key.toLowerCase()==='k'){
        e.preventDefault();input.focus();input.select();find();
      }
    });
  };
})();

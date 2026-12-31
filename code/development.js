'use strict';

(()=>{
  const hr=()=>roleView.role==='hr';
  const active=()=>flowState.people.filter(p=>p.joined&&p.joined.slice(0,7)<=roleView.month&&(!p.exitMonth||p.exitMonth>roleView.month));
  const tasks=()=>flowState.development?.items||[];
  const actionNames={plan:'安排带教',finish:'登记完成',feedback:'登记胜任反馈',visit:'登记试用回访'};
  const labels={new:'待安排带教',planned:'待完成培训',finished:'培训完成 · 待反馈',feedback:'带教反馈已登记',visited:'已回访'};
  const ability=r=>r.assessment?.ability==='independent'?'可以独立上岗':'需继续练习';
  const line=(label,value)=>'<div><dt>'+label+'</dt><dd>'+esc(value)+'</dd></div>';

  function evidence(r){
    return '<dl class="devFacts">'+line('岗位带教',r.day+' · '+r.course+' · '+r.mentor)+
      (hr()?line('资料依据',r.reference):'')+
      (r.completion?line('培训完成',r.completion.day+(hr()?' · '+r.completion.note:'')):'')+
      (r.assessment?line('胜任反馈',r.assessment.day+' · '+ability(r)+(hr()?' · '+r.assessment.feedback:'')):'')+
      (r.visit?line('试用回访',r.visit.day+(hr()?' · '+r.visit.conclusion:''))+(hr()?line('下一步',r.visit.nextStep):''):'')+
      (hr()?followEvidence(r):'')+'</dl>';
  }

  window.developmentHistory=p=>{
    if(!hr())return '';
    if(!active().some(x=>x.employee===p.employee))return '';
    const r=tasks().find(x=>x.employee===p.employee);
    return archiveActions(p)+(r?'<details class="devHistory"><summary>岗位带教与试用回访 · '+labels[r.stage]+'</summary>'+
      '<small>'+esc(r.id)+' · '+esc(r.role)+' · 转正审批未接入</small>'+evidence(r)+'</details>':'');
  };

  window.developmentPanel=mode=>{
    if(!['hr','boss'].includes(roleView.role))return '';
    const visit=mode==='relations', byEmployee=new Map(tasks().map(r=>[r.employee,r]));
    if(!hr())return overview(visit);
    const rows=[], people=active();
    for(const p of people){
      const r=byEmployee.get(p.employee);
      if(visit?!r?.assessment:!r&&p.joined.slice(0,7)<analyticsMonths[0])continue;
      const stage=r?.stage||'new';
      const action=visit?(r.visit?'':'visit'):({new:'plan',planned:'finish',finished:'feedback'})[stage];
      const status=visit?(r.visit?(r.followPending?'已回访 · 待复查':'已回访 · 复查办结'):'待回访'):r?.assessment?ability(r):labels[stage];
      const role=r?.role||positionAt(p,roleView.month)||'岗位待核实';
      const dept=r?.department||departmentAt(p,roleView.month)||'部门待核实';
      const summary=visit?r.course+' · '+r.mentor+' 反馈 · '+ability(r):
        r?r.course+' · 带教人 '+r.mentor+' · '+r.day:'入职 '+p.joined+' · 尚未安排首次带教';
      const html='<article data-dev-follow="'+(visit&&!!r.followPending)+'" data-dev-number="'+esc(p.number)+'" data-dev-id="'+esc(p.employee)+'" data-dev-state="'+(action?'pending':'done')+'">'+
        '<div class="devMain"><div class="devTitle"><b>'+esc(p.name)+' · '+esc(p.number)+'</b><span>'+status+'</span></div>'+
        '<small>'+esc(dept)+' · '+esc(role)+'</small><p>'+esc(summary)+'</p>'+
        (r?'<details><summary>'+(visit?'回访依据与记录':'培训与反馈记录')+'</summary>'+evidence(r)+'</details>':'')+
        '</div><div class="devButtons">'+(hr()&&action?'<button type="button" class="primary" data-dev-action="'+action+'">'+actionNames[action]+'</button>':'')+
        (visit&&r.visit?((r.followPending?learnButton('followup',r.id,true):'')+(!r.regular?learnButton('regular',r.id):'<small>已登记转正原单</small>')):'')+
        '<button type="button" class="link" data-dev-action="profile">查看档案 ›</button></div></article>';
      rows.push({html,done:!action});
    }
    rows.sort((a,b)=>Number(a.done)-Number(b.done));
    const done=rows.filter(x=>x.done).length;
    const tip=visit?'沿用带教意见登记首次回访。转正审批未接入，仍需按原流程办理。':
      '培训完成后写入档案，另行登记带教人的胜任判断。资料按名称或编号引用，知识库未接入。';
    const canPlan=hr()&&!visit&&people.some(p=>!byEmployee.has(p.employee));
    const counts=[['all','全部',rows.length],['pending',visit?'待回访':'待办',rows.length-done],['done',visit?'已回访':'已办',done]];
    if(visit&&flowState.development.followPending)counts.push(['recheck','需复查',flowState.development.followPending]);
    return '<section id="devPanel" class="panel"><div class="devHeader"><div><h2>'+(visit?'试用回访':'岗位带教')+
      '</h2><p>'+tip+'</p></div>'+(canPlan?btn('devPlan','安排带教','primary'):'')+'</div>'+
      '<div class="devFilters">'+counts.map(([key,label,n])=>'<button type="button" data-dev-filter="'+key+
      '" aria-pressed="'+(key==='all')+'">'+label+' '+n+'</button>').join('')+'</div>'+
      rows.map(r=>r.html).join('')+'<p class="devEmpty" '+(rows.length?'hidden':'')+'>暂无符合条件的记录。'+
      (visit?'带教人提供胜任反馈后，员工会进入回访待办。':'')+'</p></section>'+extraPanel(visit,people);
  };

  window.bindDevelopment=mode=>{
    const panel=$('devPanel');
    if(!panel||!hr())return;
    bindWork(panel);
    if($('devWork'))bindWork($('devWork'));
    panel.onclick=event=>{
      const b=event.target.closest('button');
      if(!b)return;
      const filter=b.dataset.devFilter;
      if(filter){
        panel.querySelectorAll('[data-dev-filter]').forEach(t=>t.setAttribute('aria-pressed',String(t===b)));
        panel.querySelectorAll('article').forEach(r=>r.hidden=filter==='recheck'?r.dataset.devFollow!=='true':filter!=='all'&&r.dataset.devState!==filter);
        panel.querySelector('.devEmpty').hidden=!!panel.querySelector('article:not([hidden])');
        return;
      }
      const id=b.closest('article')?.dataset.devId;
      const kind=b.id==='devPlan'?'plan':b.dataset.devAction;
      if(kind==='profile')return openHR('employees',id,true);
      if(hr()&&actionNames[kind]&&((kind==='visit')===(mode==='relations')))edit(kind,id);
    };
  };

  const learnLabels={plan:'指派课程',retry:'安排复训',complete:'记录完成',assess:'登记验收',
    followup:'跟进复查',regular:'登记转正原单',contract:'登记合同',renew:'跟进续签'};
  const courseStages={planned:'待培训',overdue:'逾期未完成',completed:'待验收',passed:'验收通过',
    retry:'需复训',reassigned:'已安排复训'};
  const contractStages={registered:'已登记',due:'30 天内到期',expired:'到期未更新',tracking:'续签跟进中',renewed:'续签已登记',closed:'已结束'};
  const courses=()=>flowState.development?.courses||[];
  const contracts=()=>flowState.development?.contracts||[];
  const learnButton=(kind,id='',primary=false)=>'<button type="button" data-learn="'+kind+'" data-record="'+esc(id)+
    '" class="'+(primary?'primary':'')+'">'+learnLabels[kind]+'</button>';
  const entry=r=>r.day+' · '+r.reference;
  function followEvidence(r){
    return (r.history||[]).map(e=>line(e.status==='closed'?'复查办结':'继续复查',entry(e)+' · '+e.conclusion+' · '+e.nextStep)).join('')+
      (r.regular?line('转正原单',entry(r.regular)):'');
  }
  function courseEvidence(r){
    const prior=courses().find(x=>x.id===r.previous);
    return '<dl class="devFacts">'+line('课程',r.id+' · '+r.course+' · '+r.role)+line('指派',entry(r)+' · '+r.mentor)+
      line('完成期限',r.due)+(prior?line('复训依据',prior.id+' · '+prior.assessment.feedback):'')+
      (r.completion?line('完成记录',entry(r.completion)+' · '+r.completion.note):'')+
      (r.assessment?line('验收反馈',entry(r.assessment)+' · '+ability(r)+' · '+r.assessment.feedback):'')+'</dl>';
  }
  function contractEvidence(r){
    return '<dl class="devFacts">'+line('原合同',entry(r)+' · 到期 '+r.until)+
      r.history.map(e=>line(contractStages[e.status],entry(e)+' · '+e.note+(e.until?' · 新到期日 '+e.until:''))).join('')+'</dl>';
  }

  function overview(visit){
    const d=flowState.development;
    const statuses=visit?contractStages:courseStages, counts=visit?d.contractCounts:d.courseCounts;
    const summary=visit?[['待回访',d.visitPending],['需复查',d.followPending],['已登记转正原单',d.regularCount],['合同待跟进',d.contractPending]]:
      [['新人待安排',d.unplanned],['首轮带教在办',d.coachPending],['课程与复训待办',d.coursePending]];
    const grid=values=>'<div class="learnCounts">'+values.map(([label,n])=>'<div><small>'+label+'</small><b>'+(n||0)+'</b></div>').join('')+'</div>';
    return '<section class="panel" id="devPanel"><h2>'+(visit?'试用与合同进度':'带教与培训进度')+'</h2>'+grid(summary)+
      '<h3>'+(visit?'合同状态':'课程状态')+'</h3>'+grid(Object.entries(statuses).map(([key,label])=>[label,counts?.[key]]))+
      '<small>按所选月末统计，仅含已登记的事项。'+(visit?'到期提醒为 30 天内，续签与转正均以原单为准。':'待办包含需复训或待验收的课程。')+'</small></section>';
  }

  function extraPanel(visit,people){
    const records=visit?contracts():courses();
    const byId=new Map(people.map(p=>[p.employee,p]));
    const rows=[];
    for(const r of records){
      const p=byId.get(r.employee);
      if(!p)continue;
      const title=visit?'合同至 '+r.expires:(r.kind==='retrain'?'复训':'课程')+' · '+r.course;
      const detail=visit?'登记 '+r.day+' · '+r.reference:r.mentor+' 负责 · '+r.due+' 前完成';
      const action=visit?(r.stage!=='closed'?'renew':''):({planned:'complete',overdue:'complete',completed:'assess',retry:'retry'})[r.stage];
      const pending=visit?r.pending:!!action;
      const label=visit?contractStages[r.stage]:courseStages[r.stage];
      const html='<article data-learn-number="'+esc(p.number)+'" data-dev-state="'+(pending?'pending':'done')+'">'+
        '<div class="devMain"><div class="devTitle"><b>'+esc(p.name)+' · '+esc(p.number)+'</b><span>'+esc(label)+'</span></div>'+
        '<p>'+esc(title)+'</p><small>'+esc(detail)+'</small><details><summary>查看凭据与进度</summary>'+
        (visit?contractEvidence(r):courseEvidence(r))+'</details></div><div class="devButtons">'+
        (action?learnButton(action,r.id,true):'')+'<button type="button" class="link" data-learn-profile="'+esc(r.employee)+
        '">查看档案 ›</button></div></article>';
      rows.push({html,pending});
    }
    const available=visit?people.some(p=>!records.some(r=>r.employee===p.employee&&r.stage!=='closed')):people.length;
    const pending=rows.filter(x=>x.pending).length;
    const desc=visit?'按所选月末列出已到期、30 天内到期或续签在办的合同。仅记录凭据，不办理签约或离职。':
      '按人逐次指派，可从上次验收反馈安排复训。完成后同步员工培训档案，验收结果单独保留。';
    return '<section class="panel" id="devWork"><div class="devHeader"><div><h2>'+(visit?'合同与续签':'课程与复训')+
      ' · '+pending+' 项待办</h2><p>'+desc+'</p></div>'+(available?learnButton(visit?'contract':'plan','',true):'')+
      '</div>'+(rows.length?'<div class="devFilters"><button type="button" id="learnPending" aria-pressed="false">仅看待办</button></div>':'')+
      rows.sort((a,b)=>Number(b.pending)-Number(a.pending)).map(r=>r.html).join('')+
      '<p class="devEmpty" '+(rows.length?'hidden':'')+'>暂无'+(visit?'合同':'课程')+'记录。</p></section>';
  }

  function archiveActions(p){
    const coursesHere=courses().filter(c=>c.employee===p.employee);
    const contractsHere=contracts().filter(c=>c.employee===p.employee);
    const add=(kind,label)=>'<button type="button" data-learn-archive="'+kind+'" data-person="'+esc(p.employee)+'">'+label+'</button>';
    return '<div class="learnLinks">'+add('training','指派课程')+add('relations',contractsHere.some(r=>r.stage!=='closed')?'跟进合同':'登记合同')+'</div>'+
      (coursesHere.length||contractsHere.length?'<details class="learnHistory"><summary>课程与合同记录 · '+
      (coursesHere.length+contractsHere.length)+' 条</summary>'+coursesHere.map(courseEvidence).join('')+
      contractsHere.map(contractEvidence).join('')+'</details>':'');
  }

  document.addEventListener('click',async event=>{
    const b=event.target.closest('[data-learn-archive]');
    if(!b||!hr())return;
    deskModule=b.dataset.learnArchive;
    const id=b.dataset.person;
    await openHR('desk',null,true);
    if(!hr()||!$('devWork'))return;
    const existing=contracts().find(r=>r.employee===id&&r.stage!=='closed');
    openWork(deskModule==='training'?'plan':existing?'renew':'contract',deskModule==='training'?null:existing?.id,id);
  });

  function bindWork(root){
    root.addEventListener('click',event=>{
      const b=event.target.closest('button');
      if(!b||!hr())return;
      if(b.id==='learnPending'){
        const only=b.getAttribute('aria-pressed')!=='true';
        b.setAttribute('aria-pressed',String(only));
        b.textContent=only?'查看全部':'仅看待办';
        root.querySelectorAll('[data-dev-state="done"]').forEach(x=>x.hidden=only);
        const empty=root.querySelector('.devEmpty');
        empty.textContent='暂无待办。';
        empty.hidden=!!root.querySelector('article:not([hidden])');
      }
      if(b.dataset.learnProfile)return openHR('employees',b.dataset.learnProfile,true);
      if(b.dataset.learn)openWork(b.dataset.learn,b.dataset.record);
    });
  }

  function openWork(kind,id,personId){
    const month=roleView.month;
    const plan=kind==='plan'||kind==='retry', relation=['followup','regular'].includes(kind);
    const source=relation?tasks():kind==='renew'?contracts():courses();
    const r=id?source.find(x=>x.id===id):null;
    if(!plan&&!r&&kind!=='contract')return;
    const people=active().filter(p=>r?p.employee===r.employee:
      kind!=='contract'||!contracts().some(c=>c.employee===p.employee&&c.stage!=='closed'));
    if(!people.length)return;
    const selected=people.find(p=>p.employee===personId)||people[0];
    const input=(name,title,n=100,type='text')=>'<label class="span">'+title+
      (type==='memo'?'<textarea name="'+name+'" required maxlength="'+n+'" rows="2"></textarea>':
        '<input name="'+name+'" required maxlength="'+n+'" type="'+type+'">')+'</label>';
    const select=(name,title,values)=>'<label class="span">'+title+'<select required name="'+name+'"><option value="">请选择</option>'+
      values.map(([v,t])=>'<option value="'+esc(v)+'">'+esc(t)+'</option>').join('')+'</select></label>';
    let fields=(!r?select('employee','员工',people.map(p=>[p.employee,p.name+' · '+p.number+' · '+positionAt(p,month)])):'')+
      input('day',kind==='regular'?'原单生效日':'记录日期',10,'date');
    if(plan)fields+=(r?'':select('kind','类别',[['course','课程'],['retrain','复训']]))+
      input('course','课程名称',60)+input('mentor','培训负责人',32)+input('due','完成期限',10,'date');
    if(kind==='complete')fields+=input('note','完成情况',300,'memo')+'<small id="learnReuse" class="span"></small>';
    if(kind==='assess')fields+=select('ability','验收结果',[['independent','验收通过'],['practice','需复训']])+input('feedback','验收反馈',300,'memo');
    if(kind==='followup')fields+=input('conclusion','复查结论',300,'memo')+
      select('status','后续状态',[['continue','继续跟进'],['closed','复查办结']])+input('nextStep','下一步或办结说明',300,'memo');
    if(kind==='renew')fields+=select('status','续签状态',[['tracking','跟进中'],['renewed','已取得续签原单'],['closed','已结束跟进']])+
      input('note','进度或原单说明',300,'memo');
    if(['contract','renew'].includes(kind))fields+=input('until',kind==='renew'?'续签后到期日':'合同到期日',10,'date');
    fields+=input('reference',({contract:'原合同编号',regular:'已办转正原单编号',renew:'跟进凭据或续签原单编号'})[kind]||'依据或原始凭据编号');
    const evidenceHTML=r?(relation?evidence(r):kind==='renew'?contractEvidence(r):courseEvidence(r)):'';
    dialog(learnLabels[kind],'<form id="flowForm" class="devForm"><div class="formIntro">'+
      (r?esc(selected.name)+' · '+esc(selected.number)+' · ':'')+esc(month)+' · 仅登记已核实的事实，不代替审批或签约。</div>'+
      evidenceHTML+'<div class="formFields">'+fields+'</div><p id="formError" role="alert"></p><div class="formActions">'+
      btn('cancelDev','取消')+btn('fillDemo','填入虚构示例','link')+
      '<button class="primary" type="submit">保存记录</button></div></form>');
    const form=$('flowForm'), field=name=>form.elements.namedItem(name), day=field('day'), error=$('formError');
    $('dialog').addEventListener('close',()=>form.remove(),{once:true});
    const latest=kind==='regular'?r.visit.day:r?.history?.at(-1)?.day||r?.visit?.day||r?.assessment?.day||r?.completion?.day||r?.day;
    const refresh=()=>{
      const p=field('employee')?people.find(x=>x.employee===field('employee').value):selected;
      const since=latest||p?.joined;
      day.min=since?.slice(0,7)===month?since:month+'-01';
      day.max=monthEnd(month);
      day.value=day.min;
      if(kind==='contract')field('until').min=p?.joined||'';
    };
    if(field('employee')){
      field('employee').value=selected.employee;
      field('employee').onchange=refresh;
    }
    refresh();
    if(kind==='retry'){
      field('course').value=r.course.slice(0,55)+' · 复训';
      field('mentor').value=r.mentor;
    }
    if(kind==='renew'){
      const update=()=>{
        const renewed=field('status').value==='renewed';
        field('until').disabled=!renewed;
        field('until').closest('label').hidden=!renewed;
      };
      field('status').onchange=update;
      update();
    }
    if(kind==='complete'){
      day.onchange=()=>{
        const old=selected.training?.find(t=>t.day===day.value&&t.course===r.course);
        const note=field('note');
        if(note.readOnly||old)note.value=old?.note||'';
        note.readOnly=!!old;
        $('learnReuse').textContent=old?'沿用同日同课程的原记录。':'完成后写入培训档案。';
      };
      day.onchange();
    }
    $('cancelDev').onclick=()=>$('dialog').close();
    $('fillDemo').onclick=()=>{
      const sample={plan:{kind:'course',course:'异常订单核对',mentor:'程安',due:day.max},
        retry:{due:day.max},complete:{note:'已完成案例练习并提交记录。'},
        assess:{ability:'practice',feedback:'已掌握核验步骤，需复训练习例外情况。'},
        followup:{status:'closed',conclusion:'已核对跟进记录。',nextStep:'交带教人按周回顾。'},
        regular:{},contract:{until:day.max},renew:{status:'tracking',note:'已收集续签意向，等待原单。'}}[kind];
      for(const [key,value] of Object.entries({...sample,reference:'示例-'+kind+'-'+day.value})){
        if(!field(key).readOnly)field(key).value=value;
      }
      if(kind==='renew')field('status').onchange();
    };
    form.onsubmit=async event=>{
      event.preventDefault();
      if(!hr()||form.dataset.busy)return;
      const payload={...Object.fromEntries(new FormData(form)),action:'dev_'+(plan?'plan':kind),month};
      if(r){
        payload.employee=r.employee;
        if(kind==='retry'){payload.kind='retrain';payload.previous=r.id}
        else payload.id=r.id;
        if(kind==='followup'||kind==='renew')payload.version=r.version;
      }
      error.textContent='';
      form.dataset.busy='1';
      const inputs=Array.from(form.elements).filter(el=>!el.disabled);
      inputs.forEach(el=>el.disabled=true);
      try{await saveModule(payload,learnLabels[kind]+'已保存')}
      catch(e){
        error.textContent=e.message;
        delete form.dataset.busy;
        inputs.forEach(el=>el.disabled=false);
      }
    };
  }

  function edit(kind,id){
    const month=roleView.month, plan=kind==='plan', visit=kind==='visit';
    const task=tasks().find(r=>r.employee===id);
    const people=active().filter(p=>plan?!tasks().some(r=>r.employee===p.employee):p.employee===id);
    if(!people.length||(!plan&&!task))return;
    const selected=people.find(p=>p.employee===id)||people[0];
    const option=p=>'<option value="'+esc(p.employee)+'" '+(p===selected?'selected':'')+'>'+esc(p.name)+' · '+esc(p.number)+'</option>';
    const end=monthEnd(month);
    const control=(name,label,max,memo=false)=>'<label class="span">'+label+
      (memo?'<textarea required rows="2" name="'+name+'" maxlength="'+max+'"></textarea>':
      '<input required name="'+name+'" maxlength="'+max+'">')+'</label>';
    let fields=plan?'<label class="span">培训对象<select name="employee">'+people.map(option).join('')+'</select></label>':'';
    fields+='<label class="span">'+({plan:'安排日期',finish:'完成日期',feedback:'带教反馈日期',visit:'回访日期'})[kind]+
      '<input type="date" name="day" max="'+end+'" required></label>';
    if(plan)fields+=control('course','岗位培训内容',60)+control('mentor','带教人',32)+control('reference','学习资料名称或编号',100);
    if(kind==='finish')fields+=control('note','培训完成记录',300,true)+'<small class="span" id="devSaved"></small>';
    if(kind==='feedback')fields+='<label class="span">带教人的胜任判断<select required name="ability"><option value="">请选择</option>'+
      '<option value="independent">可以独立上岗</option><option value="practice">需继续练习</option></select></label>'+
      control('feedback','带教反馈原意',300,true);
    if(visit)fields+=control('conclusion','回访结论',300,true)+control('nextStep','下一步安排（含跟进人和时间）',300,true);
    dialog(actionNames[kind],'<form id="flowForm" class="devForm"><div id="devIntro" class="formIntro"></div>'+
      (task?evidence(task):'')+'<div class="formFields">'+fields+'</div><p id="formError" role="alert"></p>'+
      '<div class="formActions">'+btn('cancelDev','取消')+btn('fillDemo','填入虚构示例','link')+
      '<button class="primary" type="submit">确认'+actionNames[kind]+'</button></div></form>');
    const form=$('flowForm'), f=form.elements, day=f.namedItem('day');
    $('dialog').addEventListener('close',()=>form.remove(),{once:true});
    const controlByName=name=>f.namedItem(name);
    const person=()=>plan?people.find(p=>p.employee===controlByName('employee').value):selected;
    const refresh=()=>{
      const p=person();
      const earliest=task?.assessment?.day||task?.completion?.day||task?.day||p.joined;
      day.min=earliest.slice(0,7)===month?earliest:month+'-01';
      day.value=day.min;
      $('devIntro').textContent=p.name+' · '+p.number+' · '+(task?.role||positionAt(p,month)||'岗位待核实')+
        ' · 入职 '+p.joined+(visit?'。仅记录回访，不发起转正审批。':'');
    };
    refresh();
    if(plan)controlByName('employee').onchange=refresh;
    if(kind==='finish'){
      const note=controlByName('note');
      day.onchange=()=>{
        const old=selected.training?.find(t=>t.day===day.value&&t.course===task.course);
        if(old||note.readOnly)note.value=old?.note||'';
        note.readOnly=!!old;
        $('devSaved').textContent=old?'沿用档案中同日同课程的记录，不重复登记。':'完成后自动写入员工培训记录。';
      };
      day.onchange();
    }
    $('cancelDev').onclick=()=>$('dialog').close();
    $('fillDemo').onclick=()=>{
      const sample={plan:{course:'订单录入与退单操作',mentor:'程安',reference:'示例制度 · 订单操作手册 第 3 节'},
        finish:{note:'已完成常规订单录入和退单操作练习。'},
        feedback:{ability:'practice',feedback:'可以独立录入常规订单，退单流程仍需协助。'},
        visit:{conclusion:'员工反馈常规订单可以独立处理，已与带教人核对退单操作。',nextStep:'程安在下周五复查两笔退单练习。'}}[kind];
      for(const [name,value] of Object.entries(sample))if(!controlByName(name).readOnly)controlByName(name).value=value;
    };
    form.onsubmit=async event=>{
      event.preventDefault();
      if(form.dataset.busy||!hr())return;
      const payload={...Object.fromEntries(new FormData(form)),month,employee:person().employee,
        action:plan?'coach_plan':visit?'probation_visit':'coach_finish'};
      if(task)payload.id=task.id;
      if(!plan&&!visit)payload.step=kind;
      form.dataset.busy='1';
      const error=$('formError');
      error.textContent='';
      for(const el of f)el.disabled=true;
      try{
        await saveModule(payload,actionNames[kind]+'已保存');
      }catch(e){
        error.textContent=e.message;
        delete form.dataset.busy;
        for(const el of f)el.disabled=false;
      }
    };
  }
})();

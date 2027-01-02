'use strict';
(()=>{
  // Nearest-neighbour classifier over local TF-IDF character n-grams.
  const examples={
    brief:'老板需要优先关注什么|管理层关注哪些风险|人力总览|工作简报|最急的事|人事有什么异常|今天有什么待办|哪些交办到期了|卡在哪里|还有什么要跟进',
    headcount:'有多少在岗员工|有几个人在职|员工总人数|本月新入职的都有谁|新增人员|人员名单|部门资料不全|员工档案|什么岗位|什么时候来的|人员信息|谁负责考核|考核人是谁|入职日期',
    gap:'哪里还缺人|哪个岗位缺人|人员缺口有多大|编制还差几个人|哪个部门需要补人|人员配置|岗位空缺|补员申请|缺编|核编',
    hiring:'哪些候选人还需要面试|哪些人还没到岗|招聘还有几个在办|有谁待入职|简历初筛|面试名单|简历里有回款经验吗|候选人证据|面试应该问什么|岗位招聘|人员录用情况',
    training:'培训待办有哪些|员工培训记录|我的培训|新人带教|有没有学过课程|复训|学习情况|完成了哪些课程',
    relations:'谁需要试用回访|合同到期|员工关系|复查跟进|调岗交接|续签提醒|试用期|转正|离岗',
    pay:'奖金还差多少|有多少笔激励差额|工资台账有问题吗|分项和合计对不上|薪酬异常|薪资核对|调薪进度|社保福利|提成',
    table:'月报什么地方需要处理|表格复核|月报待核查|月报缺了什么数据|哪几行有问题|源表有异常吗|表格为什么被拦截|excel核对',
    progress:'本月考评完成率是多少|绩效复核进度|还剩几个没审核|哪些人还差复核|谁还没复核|待发布|待录实绩|谁没有设目标|考评异常|各主管完成度|考核做到哪一步|绩效已发布|疑问未解决|待审批名单',
    score:'绩效为什么是这个分数|我的绩效|团队绩效|绩效均分|平均成绩多少|得分怎么来的|打了几分|评分依据|目标和实绩|绩效来源|月度考评详情|打分规则|考核结果|业绩怎么样',
    trends:'比上个月怎么样|环比|最近分数有没有变化|上月对比|谁的绩效下降了|绩效趋势|上涨多少|成绩有提高吗|为什么扣分|和上期相比|下降了几分',
    collections:'本月回款达成率|回款怎么样|收款是多少|回款目标|实际到账多少|回款完成率|还差多少回款|谁回款没达标',
    sales:'销售额是多少|销售目标完成了吗|完成了多少销售额|销售达成率|销售实绩|哪些人业绩不达标|销售差额',
    ledger:'经营分析|经营数据|销售台账|区域回款|哪个区域销售额最高|品类汇总|哪个区域卖得好|销售原表|区域经营明细'
  };
  const clean=s=>String(s).normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
  function features(text){
    const s=clean(text).replace(/帮我|麻烦|请问|请帮忙|看看|告诉我|一下|这个月|当月|本月|我们|的|吗|呢|了|是多少|有哪些|怎么样/g,'');
    const keys=new Set();
    for(let k=1;k<=3;k++)for(let j=0;j<=s.length-k;j++)keys.add(s.slice(j,j+k));
    return [...keys];
  }
  function train(samples){
    const freq=new Map();
    const docs=samples.map(([intent,text])=>{
      const keys=features(text);
      for(const k of keys)freq.set(k,(freq.get(k)||0)+1);
      return {intent,keys};
    });
    function vector(keys){
      const vec=new Map();let norm=0;
      for(const k of keys){
        if(!freq.has(k))continue;
        const weight=Math.log(1+docs.length/freq.get(k))*(k.length===1?.45:1);
        norm+=weight**2;vec.set(k,weight);
      }
      for(const [k,v] of vec)vec.set(k,v/Math.sqrt(norm));
      return vec;
    }
    for(const d of docs)d.vector=vector(d.keys);
    return text=>{
      const q=vector(features(text));
      const ranked=docs.map(d=>{
        let score=0;
        for(const [k,v] of d.vector)score+=(q.get(k)||0)*v;
        return {intent:d.intent,score};
      }).sort((a,b)=>b.score-a.score);
      const totals=new Map();
      ranked.slice(0,5).forEach(({intent,score},i)=>totals.set(intent,(totals.get(intent)||0)+score/(1+i*.7)));
      return {intent:[...totals].sort((a,b)=>b[1]-a[1])[0]?.[0],score:ranked[0]?.score||0};
    };
  }
  const classify=train(Object.entries(examples).flatMap(([k,v])=>v.split('|').map(q=>[k,q])));
  const restricted={hiring:['hr','boss'],table:['hr'],pay:['boss','hr'],relations:['hr','boss'],gap:['hr','boss'],ledger:['hr','boss']};
  const identify=p=>p.name+' · '+p.number;
  const amt=n=>Number(n).toLocaleString('zh-CN',{minimumFractionDigits:2,maximumFractionDigits:2});
  const ready=r=>['reviewed','published'].includes(r.stage);
  const monthShift=(m,n)=>analyticsMonths[analyticsMonths.indexOf(m)+n];
  const roleLabel={hr:'HR',manager:'主管 · 分管范围',employee:'员工 · 仅本人',boss:'管理层'};
  const promptMap={
    hr:['哪些人还差复核','月报有哪些异常','简历初筛与面试','哪些激励有差额','哪些岗位缺人','本月回款达成率','新人带教'],
    boss:['老板需要优先关注什么','本月考评完成率','哪个岗位缺人','各区域销售额','激励核对','合同到期'],
    employee:['我的绩效','我的回款达成率','我的绩效趋势','我的培训','我的档案'],
    manager:['团队绩效','哪些人还差复核','本月回款达成率','绩效趋势','团队档案']
  };
  const $cp=id=>document.getElementById(id);
  let panel,session;
  function personRows(state,m,role){
    const saved=new Map(state.reviews.filter(r=>r.month===m).map(r=>[r.employee,r]));
    return state.people.filter(p=>visibleDuring(p,m)).map(p=>{
      const own=p.results?.find(x=>x.month===m);
      const r=role==='employee'?(own?.published?{...own.versions.at(-1),stage:'published'}:null):
        p.legacy&&m==='2026-11'?p.legacyReview:saved.get(p.employee);
      const bad=measurement(r,'pay').invalid||measurement(r,'sales').invalid||measureNumber(r?.score)>100;
      return {p,r,owner:ownerAt(p,m),department:departmentAt(p,m),eligible:p.eligibleMonths?.[m],score:bad?null:measureNumber(r?.score),stage:bad?'missing':r?.stage||'new'};
    });
  }
  function readQuestion(s,q){
    const name=clean(q),explicit=q.match(/(?:(20\d{2})\s*[年/.－-]\s*(\d{1,2})|(\d{1,2})\s*月)/);
    const prev=/上个?月|上期/.test(q)&&!/环比|对比|趋势|变化|相比|比上|下降|增长/.test(q);
    const month=explicit?analyticsMonths.find(m=>m.endsWith('-'+String(+(explicit[2]||explicit[3])).padStart(2,'0'))&&(!explicit[1]||m.startsWith(explicit[1]))):
      prev?monthShift(s.base,-1):/下个?月/.test(q)?monthShift(s.base,1):s.base;
    if(!month||/半年|季度|全年|去年|年度|上周|上上月/.test(q))return {error:'可查月份为 '+analyticsMonths[0]+' 至 '+analyticsMonths.at(-1)+'。半年、年度请到档案核对独立结果。'};
    if(/帮我(提交|确认|更改|发放|删除)|淘汰|辞退|解雇|裁员|自动(筛|审批|复核|发薪|评定|录用)|应该(辞退|录用)|录用谁|推荐人选|解聘/.test(q))
      return {error:'只提供证据与复核线索，决定和提交须人工办理。'};
    const people=personRows(s.state,month,s.role);
    const candidates=s.role==='hr'?s.state.candidates:[];
    const byCode=v=>v&&new RegExp('(?:^|[^a-z0-9])'+String(v).replace(/[.*+?^${}()|[\]\\]/g,'\\$&')+'(?![a-z0-9])','i').test(q);
    const named=people.filter(({p})=>name.includes(clean(p.name))||byCode(p.number)||byCode(p.code));
    const applicants=candidates.filter(c=>name.includes(clean(c.name))||byCode(c.requestRef));
    const owner=[...new Set(people.map(x=>x.owner))].find(t=>t&&q.includes(t));
    const department=people.map(x=>x.department).find(t=>t&&q.includes(t));
    let query=q;
    for(const v of [...named.map(x=>x.p.name),...applicants.map(c=>c.name),owner,department])if(v)query=query.replaceAll(v,'');
    const result=classify(query);
    const group=/全员|团队|公司|人员名单|哪些|谁还|哪些人|总体|整体|总览|所有人|平均|完成率|几个|几人|多少人|各部门|各主管|全体|整个/.test(q);
    let intent=result.score>=.43?result.intent:'';
    const follow=/^(那|还|再)?([他她]个人|[他她其]|[上下]个?月|本月|这个月|这位|上期|本期|原因|为什么|怎么回事|来源|证据|依据|明细|下步|详情|具体|名单|还有谁)[呢吗啊的？?！! ]*$/.test(q)||/^[他她]的/.test(q);
    if(follow&&!/回款|绩效|销售|工资|培训/.test(q))intent=s.last?.intent;
    if(/待办|优先|交办|风险|先看什么|总览|简报|要跟进|有哪些异常/.test(q))intent='brief';
    if(/在岗|在职|档案|人数|入职|考核人|通讯录|人员情况|人员信息/.test(q))intent='headcount';
    if(/用人|缺人|补员|缺口|编制|缺编|空缺/.test(q))intent='gap';
    if(/绩效|考评|考核(?!人)|分数|几分|均分|工作表现|评分|得分/.test(q))intent='score';
    if(/销售额|销售目标|销售实绩|销售达成/.test(q))intent='sales';
    if(/回款|收款|到账/.test(q))intent='collections';
    if(/环比|下降|下滑|变化|趋势|增长|对比|相比|比上个?月/.test(q))intent='trends';
    if(/完成率|复核|待发|发布|异议|没发|疑问|待录|待定目标|绩效进度|考评进度/.test(q)&&!['sales','collections'].includes(intent))intent='progress';
    if(/培训|带教|课程|复训/.test(q))intent='training';
    if(/回访|复查|合同|员工关系|转正|续签|交接/.test(q))intent='relations';
    if(/月报|表格|excel/i.test(q))intent='table';
    if(/经营|区域|品类|销售台账|销售实绩单/.test(q))intent='ledger';
    if(/候选|应聘|简历|面试|初筛|招聘|到岗|录用|待入职/.test(q))intent='hiring';
    if(/激励|奖金|工资|薪资|薪酬|发薪|调薪/.test(q))intent='pay';
    if(/最低|最高|排行|名次/.test(q)&&intent!=='ledger')return {error:'不同岗位方案不直接合并排名。请到绩效看板筛选同一方案后再核实人员分布。'};
    if(!intent&&named.length)intent='score';
    if(!intent&&applicants.length)intent='hiring';
    if(!intent||/天气|写诗|笑话|星座|股票|彩票|密码|聊天记录/.test(q))
      return {error:'没有找到能可靠回答这个问题的记录。试试下方问题，或输入工号加业务关键词。'};
    if(restricted[intent]&&!restricted[intent].includes(s.role)||s.role==='employee'&&/其他人|员工名单|全公司|全员|团队/.test(q))
      return {error:'当前视角没有查询这类资料的权限。'};
    if(s.role==='boss'&&intent==='hiring'&&/简历|证据|候选人姓名|面试记录|面试意见/.test(q))return {error:'当前权限仅能查询招聘阶段人数，候选人材料只对 HR 开放。'};
    const withoutDate=explicit?q.replace(explicit[0],''):q;
    if((/(工号|编号)\s*[A-Za-z0-9]/.test(withoutDate)||/(^|\D)\d{4}(?!\d)/.test(withoutDate))&&!named.length&&!applicants.length)
      return {error:'未在该月份的可见记录中找到对应编号，请核对月份、工号及视角。'};
    const subject=withoutDate.replace(/^(请|帮我|查查|查一下|查询|请问|看一下|看看|查看|查下|查|那|本月|上月|上个月|当前|员工|候选人|\s)+/g,'').match(/^([\u3400-\u9fff]{2,4})的(?:员工档案|绩效|简历|考评|得分|培训|回款|工资|奖金|薪酬)/);
    if(subject&&!named.length&&!applicants.length&&!owner&&!department&&!/团队|全员|公司|所有人|今年|本月|个人|当月|本人|自己|部门|这位|该员工|别人/.test(subject[1]))
      return {error:'当前月份及权限内没有找到对应人员，请核对姓名或改用工号。'};
    const individual=['headcount','score','trends','collections','sales','progress','training','pay','hiring'].includes(intent);
    const single=follow||/她|他|该员工|此人/.test(q);
    const current=individual&&!group&&!named.length&&!applicants.length&&!owner&&!department?(single?s.last?.key||s.focus:s.focus):null;
    const isHiring=intent==='hiring';
    const matches=isHiring?applicants:named.map(x=>x.p);
    if(matches.length>1)return {choose:matches,intent,month};
    let key=(isHiring?applicants[0]?.id:named[0]?.p.employee)||current;
    if(s.role==='employee')key=s.state.people[0]?.employee;
    if(!key&&isHiring&&named.length)key=named[0].p.candidate;
    if(key&&isHiring&&!candidates.some(c=>c.id===key)){
      key=people.find(x=>x.p.employee===key)?.p.candidate;
      if(!key)return {error:'当前员工没有关联的可见招聘申请。'};
    }
    if(!isHiring&&key&&!people.some(x=>x.p.employee===key)){
      key=candidates.find(c=>c.id===key)?.employee;
      if(!key||!people.some(x=>x.p.employee===key))return {error:(prev?'上月':'该月')+'没有此人的可见在岗记录，不按零分处理。'};
    }
    if(applicants.length&&!named.length&&!isHiring)return {error:'当前查询对象没有对应的可见员工记录，请先核对候选人阶段。'};
    return {intent,key,owner,department,month,people,q};
  }
  function answer(s,x){
    const {intent,month,key,owner,department,q,people}=x;
    const {state:a,role}=s;
    const hr=role==='hr',self=role==='employee';
    const out={title:'',note:'',source:'',rows:[],hints:[]};
    const add=(label,value,to)=>out.rows.push({label,value,to});
    const done=(title,note,source,hints=[])=>Object.assign(out,{title,note,source,hints});
    const moduleLink=name=>({module:name}), goto=(page,id)=>({page,id,month});
    const openPerson=(row,page='reviews')=>self?goto('desk'):goto(page,row.p.employee);
    const selected=people.find(x=>x.p.employee===key);
    const loaded=a.rosterMonths?.includes(month)||people.some(x=>typeof x.eligible==='boolean');
    const scope=people.filter(x=>(!owner||x.owner===owner)&&(!department||x.department===department));
    const rows=selected?[selected]:rosterRows(scope,'auto',loaded);
    const source=month+' · '+[owner,department,selected?identify(selected.p):loaded?'应考名单':'在岗样本'].filter(Boolean).join(' · ');
    const complete=rows.filter(ready).length;
    const recorded=rows.some(x=>x.r);
    const next=['本月回款达成率','绩效趋势'];
    const performance=['score','progress','sales','collections','trends'].includes(intent);
    if(!performance&&!['table','headcount'].includes(intent)&&month!==roleView.month){
      add('切换到 '+month,'按该月的在岗人员及业务范围重新查询',goto('desk'));
      return done('需要切换工作月份','当前范围只包含 '+roleView.month+' 的业务明细。','当前工作月份 · '+roleView.month);
    }
    if(intent==='table'){
      if(!data?.rows)return done('尚未载入月报','先打开表格复核并导入该月工作簿。','本页工作簿');
      const flagged=data.rows.filter(x=>x.issues?.length);
      for(const r of flagged){
        const line=[r.peopleRow?'人员映射 '+r.peopleRow+' 行':'',r.salesRows?.length?'经营 '+r.salesRows.join('、')+' 行':''].filter(Boolean).join(' · ');
        add([r.name,r.emp,r.code].filter(Boolean).join(' · ')||'未匹配行',r.issues.join('、')+(line?' · '+line:''),{sheet:r.key,batch:data.batch});
      }
      return done('当前月报有 '+flagged.length+' 条待核查',data.month+' · '+data.rows.length+' 条。'+(data.month!==roleView.month?'与工作月份不同。':'')+'先按源行核对，再更正重验。','表格复核 · '+data.origin+' · 仅限当前预览');
    }
    if(intent==='ledger'){
      const b=a.ledger;
      if(!b?.rows?.length){
        if(hr&&month!=='2026-11')add('销售实绩联动','核对目标与来源，确认前不会写入。',goto('reviews'));
        return done('本月没有已保存的销售实绩单','不会用模拟经营数据补算绩效。可先由 HR 核对工号、目标和回款后再导入。','销售实绩单 · '+month);
      }
      const agg=new Map(),group=/品类/.test(q)?'category':'region';
      for(const r of b.rows){
        const k=r[group]||'未归类',item=agg.get(k)||{sales:0,paid:0,target:0,eligible:0};
        item.sales+=Number(r.sales);item.paid+=Number(r.paid);
        if(Number(r.target)>0){item.target+=Number(r.target);item.eligible+=Number(r.sales)}
        agg.set(k,item);
      }
      for(const [k,r] of [...agg].sort((x,y)=>y[1].sales-x[1].sales)){
        add(k,'销售 '+amt(r.sales)+' 元 · 回款 '+amt(r.paid)+' 元 · 有目标部分销售达成 '+metricPercent(r.target?r.eligible/r.target*100:null),{...goto(hr?'reviews':'operations'),region:group==='region'?k:''});
      }
      const linked=b.progress.filter(r=>r.stage!=='detached');
      for(const p of b.progress){
        const r=people.find(x=>x.p.employee===p.employee);
        if(r)add(identify(r.p),p.stage==='detached'?'考评与实绩单不一致，请核对':stageName(p.stage)+(p.disputed?' · 反馈待核实':''),openPerson(r));
      }
      return done('已关联 '+linked.length+' / '+b.progress.length+' 人','按'+(group==='region'?'区域':'品类')+'汇总当月销售与回款。未设置目标的行不计入达成率。',month+' · 销售实绩单第 '+b.version+' 版 · '+b.reference+' · '+b.rows.length+' 行',['哪些人还差复核','本月回款达成率']);
    }
    if(intent==='gap'){
      const t=a.staffing;
      for(const r of t.plans.filter(x=>x.gap))add(r.department+' · '+r.role,`编制 ${r.capacity} · 在岗 ${r.actual} · 缺 ${r.gap} 人 · 待到岗 ${r.waiting} 人`,moduleLink('staffing'));
      return done(t.gap==null?'尚未核编':'已登记岗位缺 '+t.gap+' 人','待到岗人员不计入在岗。尚未核编的岗位不估算空缺。',month+' · 人力资源规划',['招聘还有几个在办','本月新入职的都有谁']);
    }
    if(intent==='hiring'){
      const c=hr&&a.candidates.find(c=>c.id===key);
      if(c){
        const resume=c.resume||'';
        const text=resume.split(/[。！？；\r\n]/).map(t=>t.trim()).filter(Boolean);
        const match=text.length?train(text.map((line,i)=>[i,line]))(q):null;
        const sentence=match?.score>.11?text[match.intent]:text[0];
        add('简历摘录',sentence?('“'+sentence.slice(0,180)+(sentence.length>180?'…':'')+'”'):'没有可核对的简历正文',goto('hiring',c.id));
        if(c.screen)add('初筛记录',c.screen,goto('hiring',c.id));
        if(c.interview)add('面试记录',c.interview,goto('hiring',c.id));
        for(const item of c.questions||[])add(item.question,item.answer||'待核实'+(item.evidence?' · 引文 “'+item.evidence+'”':''),goto('hiring',c.id));
        const prompt=/回款|渠道|销售/.test(resume)?'可追问负责范围、本人承担的回款环节及可核实的业务凭据。':'可追问最近一次同类任务中的本人职责、操作步骤及结果凭据。';
        return done(c.name+' · '+phases[c.stage],(c.questions||[]).filter(x=>!x.answer).length+' 项提问暂无答复。'+prompt+'简历自述仍需核实。','当前候选人记录 · '+c.role+' · '+(c.requestRef||'无申请号'));
      }
      if(hr)for(const item of a.recruitmentCases||[]){
        const candidate=a.candidates.find(c=>c.id===item.id);
        if(candidate)add(candidate.name+' · '+(candidate.requestRef||'无申请号'),phases[item.stage]+' · '+candidate.role,goto('hiring',item.id));
      }
      const stages=Object.entries(a.recruitment);
      if(!hr)add('补员申请','查看各岗位已到岗和待到岗人数',moduleLink('hiring'));
      return done('月末在办 '+stages.reduce((n,[,v])=>n+v,0)+' 人',stages.map(([k,v])=>phases[k]+' '+v+' 人').join('，')+'。',month+' · 招聘与配置 · 打开记录查看最新进度');
    }
    if(intent==='pay'){
      const i=a.incentives;
      if(key&&!hr)return done('权限受限','个人激励明细仅 HR 可核对。','薪酬福利');
      const list=(i.rows||[]).filter(x=>!key||x.employee===key);
      for(const r of list.filter(x=>key||x.stage!=='confirmed'))add(identify(r),'考评 v'+r.reviewVersion+' · '+r.source+' · 分项 '+r.subtotal+' 元，合计 '+r.total+' 元，待解释 '+(r.remaining||'0.00')+' 元。'+(r.staleReason||''),moduleLink('incentives'));
      if(!key)add('薪酬核对进度','激励差额 '+i.unexplained+' 笔 · 依据变化 '+i.stale+' 笔 · 工资待核 '+a.pay.pending+' 笔',moduleLink('incentives'));
      return done(key?`${list.length} 笔激励记录`:`薪酬待核 ${i.pending+a.pay.pending} 笔`,hr?'请核对有效考评版本、凭证和分项合计。这里只列已登记记录。':'仅展示核对进度，个人金额由 HR 核实。',month+' · 薪酬福利');
    }
    if(intent==='training'||intent==='relations'){
      const t=a.development;
      if(intent==='relations'){
        add('跟进项目',`回访 ${t.visitPending} 人 · 复查 ${t.followPending} 人 · 合同 ${t.contractPending} 项 · 交接 ${a.moves.pending} 项`,moduleLink('relations'));
        for(const r of (t.contracts||[]).filter(r=>r.pending)){
          const p=people.find(x=>x.p.employee===r.employee);
          if(p)add(identify(p.p),'合同到期日 '+r.expires,moduleLink('relations'));
        }
        return done('员工关系待办 '+(t.relationPending+a.moves.pending)+' 项','同一人可能涉及多项业务。',month+' · 员工关系');
      }
      if(t&&!selected){
        add('带教与课程',`待安排 ${t.unplanned} 人 · 已安排待完成或反馈 ${t.coachPending} 人 · 课程待办 ${t.coursePending} 项`,moduleLink('training'));
        return done('培训待办 '+t.trainingPending+' 人','带教与课程按人员去重，完成课程后仍可能待验收。',month+' · 培训与开发');
      }
      for(const x of selected?[selected]:scope)for(const r of x.p.training.filter(r=>r.day.slice(0,7)<=month))add(identify(x.p),r.day+' · '+r.course,openPerson(x,'employees'));
      return done(out.rows.length+' 条培训记录','仅列截至该月已归档的记录。缺少记录不能判断是否参加。',source+' · 培训');
    }
    if(intent==='headcount'){
      const join=/新入职|新增/.test(q),missing=/不全|未核|待核|无部门/.test(q);
      const list=selected?[selected]:scope.filter(r=>(!join||r.p.joined.startsWith(month))&&(!missing||!r.department));
      for(const r of list)add(identify(r.p),[r.department||'部门待核实',positionAt(r.p,month),r.p.joined+' 入职',r.owner?'考核人 '+r.owner:''].filter(Boolean).join(' · '),openPerson(r,'employees'));
      return done((join?'本月入职':missing?'部门待核实':'可见在岗')+' '+list.length+' 人','按入职、离岗和当月可见范围统计。',month+' · '+roleLabel[role]+' · 员工档案');
    }
    if(intent==='brief'&&a.work){
      const tasks=a.work;
      for(const t of [...tasks.items.filter(t=>t.stage!=='closed'),...tasks.options]){
        add(t.label,t.count+' '+t.unit+(t.due?' · '+t.due+' 前 · '+(t.handler||'待接收'):' · 待跟进'),t.module==='employees'?goto('employees'):moduleLink(t.module));
      }
      if(tasks.previous.length)add('往月未验收',tasks.previous.length+' 项',goto('inbox'));
      return done('已复核 '+complete+' / '+rows.length+' 人',out.rows.length?'先看有截止日期的交办，再处理影响发布与核算的事项。':'暂无待跟进事项。',source+' · 交办、复核与异常',['哪些人还差复核','激励核对','哪个岗位缺人']);
    }
    return analyze();
    function analyze(){
      if(!rows.length)return done('未找到可见的考评对象','该月没有符合权限与名单范围的记录，未按零分处理。',source);
      if(intent==='trends'){
        const prior=monthShift(month,-1);
        if(!prior)return done('没有可对比的上月','当前月份已是数据起点。',source);
        const before=new Map(personRows(a,prior,role).map(x=>[x.p.employee,x]));
        let n=0,down=0;
        for(const row of rows){
          const old=before.get(row.p.employee);
          const limit=comparisonLimit(old?.r,row.r);
          if(limit){add(identify(row.p),limit,openPerson(row));continue}
          n++;const delta=row.score-old.score;if(delta<0)down++;
          add(identify(row.p),`${old.score} → ${row.score} 分 · ${delta>0?'+':''}${metricFixed(delta)} 分`,openPerson(row));
        }
        return done(`${n} 人可对比，${down} 人下降`,'只对比两月均已复核且方案相同的记录，不凭分数推断原因。',source+' · 对比 '+prior);
      }
      if(selected||self){
        const row=selected||rows[0],{r,p,stage,score}=row;
        if(!r)return done(identify(p),self?'本月没有可见的已发布结果。':'该月没有已保存考评，请先核对适用方案及目标。',source);
        if(!self&&r.owner)add('考核人',r.owner+' · '+stageName(stage)+(r.disputed?' · 疑问待答复':''),openPerson(row));
        if(r.kind!=='external')for(const [k,name] of [['sales','销售'],['pay','回款']]){
          const m=measurement(r,k);
          if(m.target===null&&m.actual===null&&!m.invalid)continue;
          const text=m.invalid?'指标无效，请核实来源':m.raw==null?'实绩待补':`实际达成 ${metricPercent(m.raw)}`+(m.progress==null?'':' · 计分进度 '+metricPercent(m.progress));
          add(name+' · '+text,'实绩 '+metricAmount(m.actual)+' / 目标 '+metricAmount(m.target),openPerson(row));
        }
        for(const item of r.criteria||[])add(item.label,`${item.score} 分 · 权重 ${item.weight}%`,openPerson(row));
        add('查阅对应版本',`${r.rule||'规则待核'} · 第 ${r.version} 版`+(hr&&r.source?' · '+r.source:''),openPerson(row));
        if(a.ledger&&a.ledger.month===month&&a.ledger.progress?.some(x=>x.employee===p.employee&&x.stage!=='detached')){
          const refs=a.ledger.rows.filter(x=>x.employee===p.number);
          add('关联销售实绩单 v'+a.ledger.version,a.ledger.reference+' · '+refs.map(x=>x.id).join('、'),openPerson(row));
        }
        const weights=(r.rule||'').match(/销售\s*([\d.]+)%\s*[·/]\s*回款\s*([\d.]+)%/);
        const sales=measurement(r,'sales'),pay=measurement(r,'pay');
        let note=stageName(stage)+'。'+(r.kind==='external'?'使用已登记岗位结果。':'实绩与目标取自该版本，不从计分进度反推。');
        if(weights&&+weights[1]+ +weights[2]===100&&sales.progress!=null&&pay.progress!=null&&score!=null){
          const points=metricFixed((sales.progress*weights[1]+pay.progress*weights[2])/100);
          note=stageName(stage)+'。按计分进度复算，销售 '+sales.progress+' × '+weights[1]+'% ＋ 回款 '+pay.progress+' × '+weights[2]+'% ＝ '+points+' 分。'+(metricFixed(score)===points?'与该版得分一致。':'与记录不同，请核对版本和精度。');
        }
        return done(identify(p)+' · '+(score==null?'暂无有效分数':metricFixed(score)+' 分'),note,month+' · '+roleLabel[role]+' · '+(self?'本人已发布结果':'月度考评'),['上个月呢','该员工绩效趋势']);
      }
      if(['collections','sales'].includes(intent)){
        const key=intent==='sales'?'sales':'pay',title=intent==='sales'?'销售':'回款';
        let total=0,actual=0,n=0,low=0;
        for(const row of rows){
          const m=measurement(row.r,key);
          if(!row.r||row.r.kind==='external'||m.invalid||m.raw==null)continue;
          n++;actual+=m.actual;total+=m.target;
          if(m.actual<m.target)low++;
          if(/不达标|没达标|未达标|未完成/.test(q)&&m.actual>=m.target)continue;
          add(identify(row.p),metricPercent(m.raw)+' · '+amt(m.actual)+' / '+amt(m.target)+' 元',openPerson(row));
        }
        return done(n?title+'达成率 '+metricPercent(actual/total*100):'没有可对照的'+title+'实绩',
          n?`已录 ${amt(actual)} 元 / 目标 ${amt(total)} 元。${n} 人有有效数据，其中 ${low} 人低于目标。其余 ${rows.length-n} 人不参与计算。`:'不将缺少目标或实绩的记录计为零。',source+' · 已保存考评，未封顶');
      }
      if(intent==='score'){
        const valid=rows.filter(x=>x.score!=null);
        for(const x of valid)add(identify(x.p),metricFixed(x.score)+' 分 · '+stageName(x.stage),openPerson(x));
        return done(valid.length?'绩效均分 '+metricFixed(boardAverage(valid,'score'))+' 分':'暂无有效分数',`${valid.length} / ${rows.length} 人有分，含草稿。不同方案不能直接排名。`,source+' · '+roleLabel[role],next);
      }
      const wanted=/已发布/.test(q)?'published':/待发布/.test(q)?'reviewed':/待录/.test(q)?'planned':/目标/.test(q)?'new':/待复核|还差复核|需要复核|待审核/.test(q)?'scored':'';
      const disputed=/异议|疑问/.test(q),unreleased=/没(有)?发|未发布/.test(q);
      const list=rows.filter(x=>disputed?x.r?.disputed:unreleased?x.stage!=='published':wanted?x.stage===wanted:!ready(x)||x.r?.disputed);
      for(const row of list)add(identify(row.p),stageName(row.stage)+' · '+(row.owner||'考核人待核实')+(row.r?.disputed?' · 有疑问':''),openPerson(row));
      if(disputed||unreleased)return done((disputed?'有待处理疑问':'未发布')+' '+list.length+' 人','包含范围仅限当前可查看的当月考评对象。',source);
      return done(wanted?stageName(wanted)+' '+list.length+' 人':'已复核 '+complete+' / '+rows.length+' 人'+(recorded?' · '+metricPercent(100*complete/rows.length):''),
        (wanted?'仅列该阶段。':'已发布计入已复核，下列为未复核或有待处理疑问的记录。')+(loaded?'':'未确认应考名单，待补项不代表漏考。'),source+' · '+roleLabel[role],next);
    }
  }
  const chip=(text,attr)=>`<button type="button" ${attr}>${esc(text)}</button>`;
  async function ask(q){
    const s=session;
    if(!s||!q||s.token!==viewToken||switching||s.wait)return;
    const root=$cp('cpAnswer'),send=$cp('cpSend');
    s.wait=send.disabled=true;
    root.removeAttribute('data-question');root.textContent='核对最新记录…';s.links=[];
    try{
      const state=await flowApi({action:'read'});
      if(session!==s||s.token!==viewToken||switching||!panel.open)return;
      s.state=state;
      const x=readQuestion(s,q);
      let answerCard;
      if(x.error)answerCard={title:'查询提示',note:x.error,rows:[]};
      else if(x.choose)answerCard={title:'找到多条记录',note:'请按工号或申请号打开相应记录再问。',rows:x.choose.map(p=>({label:p.name,value:[p.number,p.requestRef,p.role].filter(Boolean).join(' · '),to:{page:p.id?'hiring':'employees',id:p.id||p.employee,month:x.month}}))};
      else{answerCard=answer(s,x);s.last={intent:x.intent,key:x.key}}
      const {title,note,source,rows,hints}=answerCard;
      const facts=rows.map(({label,value,to},i)=>{
        s.links.push(to);
        return `<button type="button" data-cp-go="${i}"><span><b>${esc(label)}</b><small>${esc(value)}</small></span>${svg('next',15)}</button>`;
      });
      const extra=facts.length>5?`<details><summary>其余 ${facts.length-5} 条依据</summary>${facts.slice(5).join('')}</details>`:'';
      root.innerHTML=`<div class="cpPrompt">${esc(q)}</div><h3>${esc(title)}</h3><p>${esc(note)}</p>`+
        (source?`<div class="cpSource">${esc(source)}</div>`:'')+
        (facts.length?`<section class="cpFacts">${facts.slice(0,5).join('')}${extra}</section>`:'')+
        (hints?.length?'<div class="cpChips"><span>追问</span>'+hints.map(v=>chip(v,'data-cp-ask')).join('')+'</div>':'');
      root.dataset.question=q;
      $cp('cpScroll').scrollTop=0;
      $cp('cpQuery').value='';
    }catch(err){
      if(session!==s)return;
      root.textContent='未能核对最新记录，请重新打开助手。';console.error(err);
    }finally{s.wait=send.disabled=false}
  }
  async function jump(link){
    if(!link||session?.token!==viewToken||switching||sending||busy)return;
    const s=session;
    panel.close();
    if(link.module){
      await openHR('desk');
      if(s.token===viewToken&&flowState&&viewId==='desk'&&hasModules())changeModule(link.module);
    }else if(link.sheet!=null&&data?.batch===link.batch&&roleView.role==='hr'){
      selectPage('home');filter='all';selected=link.sheet;$cp('search').value='';render();
      $cp('detail')?.scrollIntoView({block:'nearest'});
    }else if(link.page&&permitted(link.page)){
      if(link.month!==roleView.month)await changeMonth(link.month,link.page,link.id);
      else{
        if(['employees','reviews'].includes(link.page)&&link.id)monthById[link.id]=link.month;
        await openHR(link.page,link.id);
      }
      if(link.page==='reviews'&&!link.id)$cp('ledgerImport')?.click();
      if(link.page==='operations'&&viewId==='operations'&&flowState){
        if(link.region)paintFusionOperations(link.region);
        else $cp('siReveal')?.click();
      }
    }
  }
  function show(){
    if(switching||busy||sending||!viewToken){toast('请等待当前操作完成');return}
    if(panel?.open)return;
    const role=roleView.role;
    const current=chosen[viewId];
    const applicant=viewId==='hiring'&&role==='hr'&&flowState?.candidates.find(c=>c.id===current);
    const selected=['employees','reviews'].includes(viewId)&&flowState?.people.find(p=>p.employee===current);
    const focus=applicant?.id||selected?.employee;
    const base=selected?period(selected):roleView.month;
    session={role,token:viewToken,base,focus};
    const init=applicant?'这位候选人的面试依据':selected?'当前员工的绩效来源':viewId==='home'?'月报待核查':viewId==='operations'?'区域销售台账':role==='hr'?'工作简报':promptMap[role][0];
    const p=panel=document.createElement('dialog');
    p.id='hrAssistant';p.setAttribute('aria-labelledby','cpTitle');
    const starters=applicant?['面试应该问什么','招聘还有几个在办']:selected?['当前员工的绩效来源','绩效趋势','回款达成率','培训记录','员工档案']:promptMap[role];
    p.innerHTML=`<div class="cpTop"><div><strong id="cpTitle">工作台助手</strong><small>${esc(base)} · ${esc(roleLabel[role])}${focus?' · '+esc(applicant?.name||selected.name):''}</small></div>${chip('关闭','id="cpClose"')}</div>
      <div id="cpScroll"><div id="cpAnswer" aria-live="polite"></div>
      <div class="cpChips">${starters.map(x=>chip(x,'data-cp-ask')).join('')}</div></div>
      <form id="cpForm"><input type="text" required autofocus maxlength="110" id="cpQuery" autocomplete="off" placeholder="输入问题，也可加姓名或工号" aria-label="查询工作台记录"><button class="primary" id="cpSend" type="submit">查询</button></form>
      <small class="cpFoot">本地文本分类与规则核对 · 只读 · 不上传提问</small>`;
    document.body.append(p);
    p.addEventListener('close',()=>{p.remove();if(panel===p){session=panel=null}},{once:true});
    p.querySelector('form').onsubmit=e=>{e.preventDefault();ask($cp('cpQuery').value.trim())};
    p.onclick=e=>{
      const b=e.target.closest('button');
      if(!b)return;
      if(b.id==='cpClose')p.close();
      if(b.hasAttribute('data-cp-ask'))ask(b.textContent);
      if(b.hasAttribute('data-cp-go'))jump(session?.links?.[Number(b.dataset.cpGo)]);
    };
    p.showModal();ask(init);
  }
  $cp('askHR')?.addEventListener('click',show);
  window.addEventListener('hashchange',()=>panel?.close());
  window.addEventListener('pagehide',()=>panel?.close());
})();

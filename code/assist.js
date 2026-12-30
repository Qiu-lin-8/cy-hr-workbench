'use strict';

// Literal matching only. A highlighted phrase does not validate a judgment.
const hrAssist=(()=>{
  const canHire=()=>typeof roleView!=='undefined' && roleView.role==='hr';
  const writable=c=>canHire()&&['applied','screened'].includes(c.stage);
  const saved=c=>Array.isArray(c.questions)?c.questions:[];
  const context=el=>flowState.candidates.find(c=>c.id===el.closest('[data-assist-id]')?.dataset.assistId);
  const notes=c=>(c.aiNote||'').split(/[。！？；\r\n]+/u).map(s=>s.trim()).filter(Boolean);
  const button=(kind,title,extra='')=>'<button type="button" data-assist="'+kind+'" '+extra+'>'+esc(title)+'</button>';
  const shell=(c,html)=>'<section class="asReview" data-assist-id="'+esc(c.id)+'">'+html+'</section>';

  function locate(c,judgment){
    const resume=c.resume||'';
    const refs=[...judgment.matchAll(/[“「『"‘]([^”」』"’]+)[”」』"’]/gu)].map(a=>a[1].trim()).filter(Boolean);
    const match=refs.find(v=>resume.includes(v));
    if(refs.length)return {quote:match||'',label:match?'找到所引文字':'引文与简历不一致'};
    if(resume.includes(judgment))return {quote:judgment,label:'找到相同原文'};
    const manual=saved(c).find(q=>q.judgment===judgment&&q.evidence)?.evidence;
    if(manual&&resume.includes(manual))return {quote:manual,label:'清单引用'};
    if(notes(c).length===1&&c.evidence&&resume.includes(c.evidence))return {quote:c.evidence,label:'初筛引用'};
    // Only a continuous shared phrase is highlighted. Do not equate it with quoted evidence.
    for(let size=Math.min(24,judgment.length);size>=4;size--){
      for(let i=0;i<=judgment.length-size;i++){
        const value=judgment.slice(i,i+size);
        if(/^[\p{L}\p{N}]+$/u.test(value)&&resume.includes(value))return {quote:value,label:'相同片段，需核实'};
      }
    }
    return {quote:'',label:'未找到直接引文'};
  }
  function focusClaim(c,index){
    const claim=notes(c)[index]||'';
    const resume=c.resume||'';
    const {quote,label}=claim?locate(c,claim):{quote:'',label:''};
    const start=quote?resume.indexOf(quote):-1;
    const highlight=start<0?esc(resume):esc(resume.slice(0,start))+'<mark>'+esc(quote)+'</mark>'+esc(resume.slice(start+quote.length));
    return '<div class="asSource"><b>简历摘要</b>'+(claim?'<small>'+esc(label)+'</small>':'')+
      '<p>'+(highlight||'暂无简历原文')+'</p></div>';
  }
  function candidate(c){
    if(!canHire())return '';
    const list=notes(c), questions=saved(c);
    const claims=list.map((line,i)=>button('claim',line,'data-idx="'+i+'" aria-pressed="'+(i===0)+'"')).join('');
    return shell(c,'<div class="asHeading"><b>原工具分析 · 人工录入</b><small>本地规则 · 模型未接入</small></div>'+
      (list.length?'<p class="asHint">选择一条判断，核对简历中的相同文字。匹配仅供定位，结论请人工核实。</p>'+
        '<div class="asClaims">'+claims+'</div>':'<p class="asHint">未录入外部分析，可直接按简历准备面试。</p>')+
      '<div class="asFocus" aria-live="polite">'+focusClaim(c,0)+'</div>'+
      '<div class="asHeading"><b>面试问题清单 · '+questions.length+'</b>'+
      (writable(c)?button('questions',questions.length?'管理问题':'添加问题'):'')+'</div>'+
      (questions.length?'<ol class="asQuestions">'+questions.map(q=>'<li><b>'+esc(q.question)+'</b>'+
        (q.judgment?'<small>原分析　'+esc(q.judgment)+'</small>':'')+
        (q.evidence?'<small>简历原文　'+esc(q.evidence)+'</small>':'')+
        '<p>'+esc(q.answer||'尚未记录答复')+'</p></li>').join('')+'</ol>':
        '<p class="asHint">暂无提问记录。</p>')+
      (list.length&&writable(c)?button('fromClaim','将选中判断加入提问清单','class="asAdd"'):''));
  }
  function questionRow(q){
    return '<div class="asQuestion"><div class="asHeading"><b>面试问题</b>'+button('remove','移除')+'</div>'+
      (q.judgment?'<small class="asJudgment">'+esc(q.judgment)+'</small>':'')+
      '<label>要核实的事项<textarea class="asPrompt" maxlength="180" required rows="2">'+esc(q.question)+'</textarea></label>'+
      '<label>简历引文（选填，须与原文一致）<textarea class="asQuote" rows="2" maxlength="300">'+esc(q.evidence)+'</textarea></label></div>';
  }
  function form(action,item){
    if(!canHire())return '';
    const questions=saved(item);
    if(action==='questions'){
      return shell(item,'<p class="asHint">确认后保存，最多 6 条。没有原文依据时请将引文留空，面试时再核实。</p>'+
        '<div class="asSource"><b>简历摘要</b><p>'+esc(item.resume)+'</p></div>'+
        '<div class="asItems">'+questions.map(questionRow).join('')+'</div>'+button('add','＋ 新增问题'));
    }
    if(action==='interview'&&questions.length){
      return shell(item,'<div class="asHeading"><b>逐项面试核实</b><small>共 '+questions.length+' 项</small></div>'+
        questions.map((q,i)=>'<label>'+(i+1)+'. '+esc(q.question)+
          (q.evidence?'<small>简历原文　'+esc(q.evidence)+'</small>':'')+
          '<textarea class="asAnswer" rows="2" maxlength="400" required placeholder="记录实际答复，未核实请说明原因"></textarea></label>').join(''));
    }
    return '';
  }
  function payload(action,item,form,payload){
    if(action!=='questions'&&action!=='interview')return;
    payload.questionVersion=item.questionVersion||0;
    if(action==='questions'){
      const seen=new Set();
      payload.questions=[...form.querySelectorAll('.asQuestion')].map(el=>{
        const question=el.querySelector('.asPrompt').value.trim();
        const evidence=el.querySelector('.asQuote').value.trim();
        const judgment=el.querySelector('.asJudgment')?.textContent||'';
        if(!question||seen.has(question))throw Error('请填写问题并去除重复项');
        if(evidence&&!item.resume.includes(evidence))throw Error('请按简历原文摘录，缺少依据可留空');
        seen.add(question);
        return {question,judgment,evidence};
      });
    }else if(saved(item).length){
      const answers=form.querySelectorAll('.asAnswer');
      payload.answers=saved(item).map((q,i)=>{
        const answer=answers[i]?.value.trim();
        if(!answer)throw Error('请记录每项答复或未核实原因');
        return {question:q.question,answer};
      });
    }
  }

  function addQuestion(section,q){
    const list=section.querySelector('.asItems');
    if(list.children.length>=6){toast('每人最多保留 6 个问题');return}
    list.insertAdjacentHTML('beforeend',questionRow(q));
    list.lastElementChild.querySelector('.asPrompt').focus();
  }
  document.addEventListener('click',event=>{
    const hit=event.target.closest('button[data-assist]');
    if(!hit||!canHire())return;
    const c=context(hit);
    if(!c)return;
    const root=hit.closest('.asReview'), action=hit.dataset.assist;
    if(action==='claim'){
      root.querySelectorAll('[data-idx]').forEach(b=>b.setAttribute('aria-pressed',String(hit===b)));
      root.querySelector('.asFocus').innerHTML=focusClaim(c,Number(hit.dataset.idx));
      return;
    }
    if(!writable(c))return;
    if(action==='remove'){
      hit.closest('.asQuestion').remove();
      root.querySelector('[data-assist="add"]').focus();
    }else if(action==='add')addQuestion(root,{question:'',evidence:''});
    else if(action==='fromClaim'||action==='questions'){
      const claim=notes(c)[Number(root.querySelector('[aria-pressed="true"]')?.dataset.idx)];
      const q={question:'',evidence:''};
      if(action==='fromClaim'&&claim){
        if(saved(c).some(x=>x.judgment===claim)){toast('该判断已在清单中，可点「管理问题」修改');return}
        if(saved(c).length>=6){toast('请先整理现有 6 个问题');return}
        q.judgment=claim;
        const match=locate(c,claim);
        if(match.quote.length<=300&&!match.label.includes('需核实'))q.evidence=match.quote;
        q.question='请结合具体经历说明「'+claim.slice(0,130)+'」涉及的个人职责和实际结果。';
      }
      edit('questions',c);
      const section=$('flowForm')?.querySelector('.asReview');
      if(section&&(q.judgment||!saved(c).length))addQuestion(section,q);
    }
  });
  return {candidate,form,payload};
})();

function candidateAssist(c){return hrAssist.candidate(c)}
function assistForm(action,item){return hrAssist.form(action,item)}
function assistPayload(action,item,form,payload){hrAssist.payload(action,item,form,payload)}

function summaryPanel(p,m){
  if(!['hr','manager','boss'].includes(roleView.role))return '';
  const r=reviewAt(p,m);
  const has=n=>n!==null&&n!==undefined&&String(n).trim()!==''&&Number.isFinite(Number(n));
  const fmt=n=>Number(n).toLocaleString('zh-CN',{maximumFractionDigits:2});
  const version=r?.version!=null?'第 '+r.version+' 版':'无版本记录';
  const title='<div class="asHeading"><b>考评摘要</b><small>本地规则 · 模型未接入</small></div>';
  if(!r)return '<section class="asReview">'+title+'<p class="asHint">'+esc(m)+' 暂无月考记录，待核实当月目标。</p></section>';
  const stage={planned:'待录实绩',draft:'草稿',scored:'待复核',reviewed:'已复核',published:'已发布'}[r.stage]||'待核实';
  const missing=[];
  const detail=(key,content,month=m)=>'<button type="button" data-as-metric="'+key+'" data-as-month="'+esc(month)+'">'+
    '<span>'+esc(content)+'</span><small>查依据 ›</small></button>';
  let body='';
  for(const [index,key,label] of [[0,'sales','销售'],[1,'pay','回款']]){
    const actual=r[key+'Actual'],target=r[key+'Target'];
    const hasA=has(actual)&&Number(actual)>=0,hasT=has(target)&&Number(target)>0;
    let line=label+'　';
    if(hasA&&hasT){
      const rate=Number(actual)/Number(target)*100;
      line+=fmt(actual)+' / '+fmt(target)+' 元，达成 '+fmt(rate)+'%'+(rate>100?'，按 100% 计分':'');
    }else{
      if(!hasT)missing.push(label+'目标');
      if(!hasA)missing.push(label+'实绩');
      if(has(r.rates?.[index]))line+='仅有计分进度 '+fmt(r.rates[index])+'%，无法还原原始金额';
      else line+=(hasT?'目标 '+fmt(target)+' 元':'目标待核实')+'，'+(hasA?'实绩 '+fmt(actual)+' 元':'实绩待补');
    }
    body+=detail(key,line);
  }
  if(!r.source)missing.push('来源凭据');
  const scored=has(r.score);
  body+=detail('score',scored?'总分　'+Number(r.score).toFixed(2)+' 分':'总分　暂未计分');
  if(m==='2026-12'&&scored&&String(p.joined||'').slice(0,7)<m){
    const prev=reviewAt(p,'2026-11');
    if(has(prev?.score)){
      const delta=Number((Number(r.score)-Number(prev.score)).toFixed(2));
      body+=detail('score','对照 11 月'+(prev.version?'第 '+prev.version+' 版':'记录')+'（'+Number(prev.score).toFixed(2)+
          ' 分），本月'+(delta===0?'持平':(delta>0?'高 ':'低 ')+fmt(Math.abs(delta))+' 分'),'2026-11');
    }
  }
  const summary=r.summary;
  const stale=summary&&(summary.stale||String(summary.version)!==String(r.version));
  const confirmed=summary?.confirmedAt&&!stale;
  const status=stale?'旧版摘要已失效，请重新核对。':confirmed?'已确认 · '+summary.by+' · '+summary.confirmedAt:
    '请逐条核对凭据。摘要确认不代替考评复核或发布。';
  const canConfirm=['hr','manager'].includes(roleView.role)&&scored&&r.source&&!confirmed&&r.stage!=='planned';
  return '<section class="asReview asMonthly" data-as-employee="'+esc(p.employee)+'" data-month="'+esc(m)+'" data-version="'+esc(r.version??'')+'">'+
    title+'<p class="asHint">'+esc(m)+' · '+esc(version)+' · '+stage+'</p><div class="asMetrics">'+body+'</div>'+
    (r.source?'<p class="asHint">依据　'+esc(r.source)+'</p>':'')+
    (missing.length?'<p class="asWarn">待核实　'+esc(missing.join('、'))+'。暂不判断原因。</p>':'')+
    '<div class="asHeading"><small>'+esc(status)+'</small>'+(canConfirm?'<button type="button" data-as-confirm>确认摘要</button>':'')+'</div></section>';
}

document.addEventListener('click',async e=>{
  const hit=e.target.closest('[data-as-metric],[data-as-confirm]');
  if(!hit||!['hr','manager','boss'].includes(roleView.role))return;
  const panel=hit.closest('.asMonthly');
  const p=flowState.people.find(x=>x.employee===panel.dataset.asEmployee),m=panel.dataset.month;
  if(!p)return;
  const r=reviewAt(p,m);
  if(!r||String(r.version??'')!==panel.dataset.version){toast('数据已更新，请刷新后再核对');return}
  if(hit.hasAttribute('data-as-metric'))return metricDetail(p,hit.dataset.asMonth,hit.dataset.asMetric);
  if(!['hr','manager'].includes(roleView.role))return;
  hit.disabled=true;
  try{await confirmSummary(p,m,r)}
  catch(error){toast(error.message||'确认失败，请刷新重试')}
  finally{if(hit.isConnected)hit.disabled=false}
});

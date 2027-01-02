'use strict';

// Literal matching only. A highlighted phrase does not validate a judgment.
const hrAssist=(()=>{
  const canHire=()=>typeof roleView!=='undefined' && roleView.role==='hr';
  const writable=c=>canHire()&&!c.requestClosed&&['applied','screened'].includes(c.stage);
  const saved=c=>Array.isArray(c.questions)?c.questions:[];
  const context=el=>flowState.candidates.find(c=>c.id===el.closest('[data-assist-id]')?.dataset.assistId);
  // Keep punctuation inside citations, including a quoted full sentence.
  function notes(c){
    const text=c.aiNote||'',pairs={'“':'”','「':'」','『':'』','‘':'’','"':'"',"'":"'"};
    const result=[];
    let start=0,refs=[];
    for(let i=0;i<=text.length;i++){
      const ch=text[i];
      if(i===text.length||/[。！？；\r\n]/u.test(ch)){
        const line=text.slice(start,i).trim();
        if(line)result.push({line,refs});
        start=i+1;refs=[];continue;
      }
      if(ch==="'"&&/[a-z]/i.test(text[i-1]||'')&&/[a-z]/i.test(text[i+1]||''))continue;
      if(pairs[ch]){
        const end=text.indexOf(pairs[ch],i+1);
        if(end!==-1){
          const value=text.slice(i+1,end).trim();
          refs.push({value,valid:!!value});
          i=end;continue;
        }
      }
      if(pairs[ch]||'”」』’'.includes(ch))refs.push({value:ch,valid:false});
    }
    return result;
  }
  const button=(kind,title,extra='')=>'<button type="button" data-assist="'+kind+'" '+extra+'>'+esc(title)+'</button>';
  const shell=(c,html)=>'<section class="asReview" data-assist-id="'+esc(c.id)+'">'+html+'</section>';

  function fragment(resume,judgment){
    for(let size=Math.min(24,judgment.length);size>=4;size--){
      for(let i=0;i<=judgment.length-size;i++){
        const value=judgment.slice(i,i+size);
        if(/^[\p{L}\p{N}]+$/u.test(value)&&resume.includes(value))return value;
      }
    }
    return '';
  }
  function locate(c,{line,refs}){
    const resume=c.resume||'';
    if(refs.length){
      const hits=refs.map(({value,valid})=>{
        if(!valid)return {value,phrase:'',state:'invalid',label:'引号不完整或内容为空'};
        if(resume.includes(value))return {value,phrase:value,state:'exact',label:'原文一致'};
        const phrase=fragment(resume,value);
        return {value,phrase,state:phrase?'partial':'missing',label:phrase?'部分匹配，仅找到「'+phrase+'」':'未找到原文'};
      });
      const count=hits.filter(h=>h.state==='exact').length;
      const label=hits.length===1?(count?'找到所引文字':'引文与简历不一致'):
        '逐条核对 · '+count+' / '+hits.length+' 条完整匹配';
      // The backend accepts one contiguous excerpt, so never join or silently pick one of several.
      return {label,hits,quote:hits.length===1&&count===1?hits[0].value:'',unverified:count!==hits.length};
    }
    if(resume.includes(line))return {quote:line,label:'找到相同原文'};
    const manual=saved(c).find(q=>q.judgment===line&&q.evidence)?.evidence;
    if(manual&&resume.includes(manual))return {quote:manual,label:'清单引用'};
    if(notes(c).length===1&&c.evidence&&resume.includes(c.evidence))return {quote:c.evidence,label:'初筛引用'};
    const phrase=fragment(resume,line);
    return {quote:'',unverified:true,label:phrase?'相同片段，需核实':'未找到直接引文',hits:[{phrase,state:'partial'}]};
  }
  function highlight(resume,hits){
    const spans=hits.flatMap(({phrase,state},i)=>{
      if(!phrase)return [];
      const start=resume.indexOf(phrase);
      return [{start,end:start+phrase.length,state,index:i+1}];
    });
    // Boundaries keep overlapping references from duplicating or dropping resume text.
    const edges=[...new Set([0,...spans.flatMap(s=>[s.start,s.end]),resume.length])].sort((a,b)=>a-b);
    return edges.slice(1).map((end,i)=>{
      const start=edges[i],text=esc(resume.slice(start,end));
      const active=spans.filter(s=>s.start<=start&&s.end>=end);
      if(!active.length)return text;
      const state=active.some(s=>s.state==='exact')?'exact':'partial';
      return '<mark data-match="'+state+'" title="对应第 '+active.map(s=>s.index).join('、')+' 项">'+text+'</mark>';
    }).join('');
  }
  function focusClaim(c,index){
    const claim=notes(c)[index];
    const resume=c.resume||'';
    const {quote,label,hits}=claim?locate(c,claim):{};
    const text=highlight(resume,hits||(quote?[{phrase:quote,state:'exact'}]:[]));
    const checks=claim?.refs.length?'<ol class="asRefs">'+hits.map(hit=>
      '<li data-ref-state="'+hit.state+'">「'+esc(hit.value)+'」<strong>'+esc(hit.label)+'</strong></li>').join('')+'</ol>':'';
    return '<div class="asSource"><b>简历摘要</b>'+(claim?'<small>'+esc(label)+'</small>':'')+
      '<p>'+(text||'暂无简历原文')+'</p>'+checks+'</div>';
  }
  function candidate(c){
    if(!canHire())return '';
    const list=notes(c), questions=saved(c);
    const claims=list.map(({line},i)=>button('claim',line,'data-idx="'+i+'" aria-pressed="'+(i===0)+'"')).join('');
    return shell(c,'<div class="asHeading"><b>原工具分析 · 人工录入</b><small>本地规则 · 模型未接入</small></div>'+
      (list.length?'<p class="asHint">选择一条判断，核对简历中的相同文字。匹配仅供定位，结论请人工核实。</p>'+
        '<div class="asClaims">'+claims+'</div>':'<p class="asHint">未录入外部分析，可直接按简历准备面试。</p>')+
      '<div class="asFocus" aria-live="polite">'+focusClaim(c,0)+'</div>'+
      (writable(c)&&typeof hrInterview!=='undefined'?hrInterview.intro(c):'')+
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
      (q.hint?'<p class="asWarn">'+esc(q.hint)+'</p>':'')+
      '<label>要核实的事项<textarea class="asPrompt" maxlength="180" required rows="2">'+esc(q.question)+'</textarea></label>'+
      '<label>简历引文（选填，须与原文一致）<textarea class="asQuote" rows="2" maxlength="300">'+esc(q.evidence)+'</textarea></label></div>';
  }
  function form(action,item){
    if(!canHire())return '';
    const questions=saved(item);
    if(action==='questions'){
      return shell(item,'<p class="asHint">确认后保存，最多 6 条。没有原文依据时请将引文留空，面试时再核实。</p>'+
        '<div class="asSource"><b>简历摘要</b><p>'+esc(item.resume)+'</p></div>'+
        (typeof hrInterview==='undefined'?'':hrInterview.prompts(item))+
        '<div class="asItems">'+questions.map(questionRow).join('')+'</div>'+button('add','＋ 新增问题'));
    }
    if(action==='interview'){
      const guide=typeof hrInterview==='undefined'?'':hrInterview.panel(item);
      if(!questions.length)return guide?shell(item,guide):'';
      return shell(item,guide+'<div class="asHeading"><b>逐项面试核实</b><small>共 '+questions.length+' 项</small></div>'+
        questions.map((q,i)=>'<label>'+(i+1)+'. '+esc(q.question)+
          (q.evidence?'<small>简历原文　'+esc(q.evidence)+'</small>':'')+
          '<textarea class="asAnswer" rows="2" maxlength="400" required placeholder="记录实际答复，未核实请说明原因"></textarea></label>').join(''));
    }
    return '';
  }
  function payload(action,item,form,payload){
    if(action!=='questions'&&action!=='interview')return;
    if(action==='interview'&&typeof hrInterview!=='undefined')hrInterview.append(form,payload);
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
    if(action==='guide'){
      edit('questions',c);
      return;
    }
    if(action==='suggest'){
      const q=hrInterview.suggestion(c,Number(hit.dataset.idx));
      if(!q)return;
      const fields=[...root.querySelectorAll('.asPrompt')];
      const existing=fields.find(el=>el.value.trim()===q.question);
      if(existing){existing.focus();return}
      const blank=fields.find(el=>!el.value.trim()&&!el.closest('.asQuestion').querySelector('.asQuote').value.trim()&&!el.closest('.asQuestion').querySelector('.asJudgment'));
      if(blank){
        blank.value=q.question;
        blank.closest('.asQuestion').querySelector('.asQuote').value=q.evidence;
        blank.focus();
      }else addQuestion(root,q);
      return;
    }
    if(action==='remove'){
      hit.closest('.asQuestion').remove();
      root.querySelector('[data-assist="add"]').focus();
    }else if(action==='add')addQuestion(root,{question:'',evidence:''});
    else if(action==='fromClaim'||action==='questions'){
      const selected=notes(c)[Number(root.querySelector('[aria-pressed="true"]')?.dataset.idx)];
      const claim=selected?.line;
      const q={question:'',evidence:''};
      if(action==='fromClaim'&&claim){
        if(saved(c).some(x=>x.judgment===claim)){toast('该判断已在清单中，可点「管理问题」修改');return}
        if(saved(c).length>=6){toast('请先整理现有 6 个问题');return}
        q.judgment=claim;
        const match=locate(c,selected);
        if(match.unverified){
          q.hint='原分析仍有内容待核实。请自行填写问题，按简历原文摘录依据，无法核实可留空。';
        }else{
          if(match.quote.length<=300)q.evidence=match.quote;
          if(!q.evidence)q.hint='请从简历中人工选择一段连续原文，最多 300 字。';
          q.question='请结合具体经历说明「'+claim.slice(0,130)+'」涉及的个人职责和实际结果。';
        }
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
  if(scored){
    const {previous,old,delta,reason}=monthComparison(p,m);
    if(reason)body+='<p class="asHint">月度对比 · '+esc(reason)+'</p>';
    else body+=detail('score','对照 '+previous+(old.version?' 第 '+old.version+' 版':' 记录')+'（'+Number(old.score).toFixed(2)+
      ' 分），本月'+(delta===0?'持平':(delta>0?'高 ':'低 ')+fmt(Math.abs(delta))+' 分'),previous);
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

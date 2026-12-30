'use strict';
// Measurements stay local to this tab. Only numeric values and the timer start are stored.
window.efficiencyDialog = (() => {
  const key = 'hr065.efficiency.1';
  const labels = {manual:'原人工', desk:'工作台'};
  const extras = {copy:'跨表复制次数', check:'逐条处理数', missed:'漏检数', gap:'未解释差异'};
  const names = Object.keys(labels);
  const fields = ['manual', 'desk', 'batches', ...Object.keys(extras).flatMap(k=>names.map(n=>k+n))];
  let timer, state = {}, storageOK = true;
  try {
    const item = JSON.parse(sessionStorage.getItem(key) || '{}');
    for (const field of fields) {
      if (typeof item[field] === 'string' && /^\d+(?:\.\d+)?$/.test(item[field])) state[field] = item[field];
    }
    if (names.includes(item.running) && Number.isSafeInteger(item.start) && item.start>0 && item.start<=Date.now()) {
      state.running = item.running;
      state.start = item.start;
    }
  } catch { storageOK = false }
  function store() {
    try { sessionStorage.setItem(key, JSON.stringify(state)) }
    catch { storageOK = false }
  }
  const format = n=>n.toLocaleString('zh-CN',{maximumFractionDigits:Math.abs(n)<0.01?7:Math.abs(n)<1?4:2});
  const input = (id,title,placeholder='选填') =>
    '<input id="eff-'+id+'" type="number" aria-label="'+esc(title)+'" min="'+(id==='batches'?1:0)+'" '+
    (names.includes(id)?'step="any" inputmode="decimal"':'step="1" inputmode="numeric"')+
    ' max="999999" placeholder="'+esc(placeholder)+'" value="'+esc(state[id]??'')+'">';
  const elapsed = ()=>Math.max(0,Date.now()-state.start);
  const clock = ()=>{
    const s = Math.floor(elapsed()/1000);
    return [Math.floor(s/3600),Math.floor(s/60)%60,s%60].map(v=>String(v).padStart(2,'0')).join(':');
  };
  function render() {
    const root = $('efficiency');
    if (!root || !$('dialog').open) { clearInterval(timer); return }
    const active = state.running;
    for (const side of names) {
      const running = active===side;
      const toggle = $('eff-start-'+side);
      toggle.disabled = Boolean(active && !running);
      toggle.classList.toggle('running',running);
      toggle.textContent = running ? '结束计时' : '开始计时';
      toggle.setAttribute('aria-label', labels[side]+toggle.textContent);
      $('eff-'+side).disabled = running;
    }
    $('eff-clock').textContent = active ? labels[active]+'计时中　'+clock()+'　关闭弹窗后继续计时' :
      '可直接填入分钟数，或分别计时。结束计时后自动填入。';
    $('eff-local').textContent = storageOK ? '仅保存到本标签页，不上传测量值。' : '当前浏览器无法存储，刷新后将丢失测量值。';
    const get = id => {
      const el = $('eff-'+id);
      return el.value!=='' && el.validity.valid ? el.valueAsNumber : null;
    };
    const required = ['manual','desk','batches'];
    const invalid = fields.filter(id=>!$('eff-'+id).validity.valid);
    $('eff-warning').textContent = !invalid.length?'': '请填写有效数值。用时不能为负，批次须为正整数，选填项须为非负整数。上限均为 999999。';
    const times = names.map(id=>id===active?null:get(id)), batches = get('batches');
    const maximum = Math.max(...times,1e-6);
    names.forEach((id,i)=>{
      const bar=$('eff-bar-'+id);
      bar.max=maximum;
      bar.value=times[i]??0;
      $('eff-val-'+id).textContent = times[i]===null?'—':format(times[i])+' 分';
    });
    const ready = !active && required.every(id=>get(id)!==null);
    const delta = ready ? Math.round((times[0]-times[1])*1e8)/1e8 : null;
    const display = $('eff-result');
    display.classList.toggle('loss',ready && delta<0);
    $('eff-hours').textContent = ready ? format(delta*batches/60) : '—';
    $('eff-summary').textContent = !ready ? '两种用时与每月批次填齐后估算' :
      delta===0?'两种方式用时相同':'每批'+(delta>0?'节省 ':'多用 ')+format(Math.abs(delta))+' 分钟 × '+batches+' 批';
    const gaps = ['misseddesk','gapdesk'].some(id=>get(id)>0);
    $('eff-quality').textContent = gaps ? '工作台仍有漏检或未解释差异，需先核对质量。' : '';
  }
  function toggleTimer(side) {
    if (state.running && state.running!==side) return;
    if (state.running===side) {
      state[side] = String(Number((elapsed()/60000).toFixed(5)));
      $('eff-'+side).value=state[side];
      delete state.running;
      delete state.start;
    } else {
      state.running=side;
      state.start=Date.now();
    }
    store(); startDisplay();
  }
  function startDisplay() {
    clearInterval(timer);
    render();
    if (state.running) timer=setInterval(()=>{
      if (!$('eff-clock') || !$('dialog').open) {clearInterval(timer); return}
      $('eff-clock').textContent = labels[state.running]+'计时中　'+clock()+'　关闭弹窗后继续计时';
    },500);
  }
  return function efficiencyDialog() {
    const measures = names.map(id=>
      '<div class="effMeasure"><label for="eff-'+id+'">'+labels[id]+'用时（分钟）</label>'+
      '<div>'+input(id,labels[id]+'用时（分钟）','未测量')+
      '<button type="button" id="eff-start-'+id+'">开始计时</button></div></div>'
    ).join('');
    const bars=names.map(id=>'<div class="effBar"><span>'+labels[id]+'</span>'+
      '<progress id="eff-bar-'+id+'" aria-label="'+labels[id]+'用时" value="0"></progress>'+
      '<b id="eff-val-'+id+'"></b></div>').join('');
    const extraRows = Object.entries(extras).map(([k,t])=>'<div class="effExtra"><span>'+t+'</span>'+
      names.map(n=>input(k+n,labels[n]+t)).join('')+'</div>').join('');
    dialog('效率对照','<section id="efficiency"><p>由同一人使用同一批数据，分别从收到表格计时到交出核对清单。</p>'+
      '<div class="effMeasures">'+measures+'</div><p id="eff-clock"></p>'+
      '<label class="effBatches">每月处理批次'+input('batches','每月处理批次','批次')+'</label>'+
      '<p role="alert" id="eff-warning"></p><div id="eff-result">'+
      '<div class="effResultHead"><div>每月净节省工时<strong><span id="eff-hours">—</span> 小时</strong></div>'+
      '<small id="eff-summary"></small></div>'+bars+'<p id="eff-quality"></p></div>'+
      '<details><summary>操作次数与核对质量（选填）</summary>'+
      '<div class="effExtra"><span>同一批数据</span><span>原人工</span><span>工作台</span></div>'+extraRows+'</details>'+
      '<div class="effBottom"><small id="eff-local"></small><button class="plain" id="eff-clear" type="button">清除记录</button></div></section>');
    for (const id of fields) {
      $('eff-'+id).oninput=e=>{
        const el=e.target;
        if (el.value!=='' && el.validity.valid) state[id]=String(el.valueAsNumber);
        else delete state[id];
        store(); render();
      };
    }
    for (const id of names) $('eff-start-'+id).onclick=()=>toggleTimer(id);
    $('eff-clear').onclick=()=>{
      state={};
      try { sessionStorage.removeItem(key) } catch { storageOK=false }
      for (const id of fields) $('eff-'+id).value='';
      startDisplay();
    };
    $('dialog').addEventListener('close',()=>clearInterval(timer),{once:true});
    startDisplay();
  };
})();

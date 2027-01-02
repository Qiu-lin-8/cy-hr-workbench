'use strict';

// The coverage scale describes a quoted answer, not the applicant. Nothing here changes hiring decisions.
const hrInterview=(()=>{
  const banks=[
    [/销售|渠道|营销|业务员|区域经理|导购/,[
      ['渠道开发',/经销商|渠道|门店|网点|新客/,'最近开拓的一家经销商，从接洽到首单你做了哪些事？','团队签约了几家？其中由你独立负责的有几家，如何核对？'],
      ['目标管理',/销售额|销量|目标|达成|动销|促销/,'举例说明某个品类销量落后时，你如何拆解缺口、调整计划？','请说明目标、实际销量和比较周期，如何排除退货影响？'],
      ['回款跟进',/回款|逾期|账期|应收|催收/,'最近一次经销商逾期时，你如何核对账龄并安排回款？','欠款金额、到账时间和你能提供的对账依据分别是什么？']
    ]],
    [/财务|会计|出纳|核算/,[
      ['账款核对',/回款|对账|应收|流水/,'到账金额与应收单不一致时，你怎样逐笔核销？','折扣与冲销依据如何核对？'],
      ['月结处理',/月结|结账|账期|结算/,'遇到跨月退货时，你怎样处理已结期间的账务？','谁来复核，如何保留原始记录？'],
      ['费用审核',/费用|报销|发票|凭证/,'请讲一次发现重复报销的经过。','哪些字段能定位到同一笔费用？']
    ]],
    [/仓|物流|配送|库管/,[
      ['库存盘点',/盘点|库存|差异/,'一次盘点发现账实不符，你如何定位差异？','复盘时会核对哪些单据？'],
      ['出入库',/出库|入库|收货|发货/,'遇到同型号不同批次的货，你怎样安排上架与发货？','怎样追溯到收货批次？'],
      ['履约异常',/配送|签收|破损|退货/,'门店反馈破损拒收时，你如何协调处理？','处理结果和责任如何记录？']
    ]],
    [/人力|人事|招聘|HR/i,[
      ['招聘交付',/招聘|简历|面试/,'部门临时增加补员需求，你如何推进招聘？','怎么确定录用标准和到岗日期？'],
      ['档案管理',/入职|档案|合同/,'入职时发现合同和审批信息不一致，你如何处理？','哪些资料需要本人和部门确认？'],
      ['考核复核',/绩效|考核|奖金/,'遇到员工对绩效结果有异议，你如何复核？','谁负责确认原始业务数据？']
    ]],
    [/.*/,[
      ['任务交付',/负责|交付|任务|项目/,'请举例说明你如何完成一项关键任务。','个人负责哪一步，结果如何验收？'],
      ['协作沟通',/协作|协调|团队|沟通/,'请讲一次需要跨部门协作的经历。','出现分歧时如何确定责任人和时限？'],
      ['问题复盘',/问题|异常|改进|复盘/,'请说明一次异常处理的过程。','如何确认问题没有再次发生？']
    ]]
  ];
  const rows=c=>banks.find(([match])=>match.test(c.role||''))[1];
  const intro=c=>'<div class="ivIntro"><div><b>岗位面试辅助</b><small>'+rows(c).map(r=>r[0]).join(' · ')+'</small></div>'+
    '<button type="button" data-assist="guide">准备岗位提纲</button></div>';
  function prompts(c){
    return '<div class="ivGuide"><b>选择要问的问题</b><p class="asHint">示例题可修改。找到相关简历原文时，会一并带入供你核对。</p>'+
      rows(c).map(([name,,q,ask],i)=>'<div class="ivPrompt"><div><b>'+name+'</b><p>'+q+'</p><small>追问　'+ask+'</small></div>'+
        '<button type="button" data-assist="suggest" data-idx="'+i+'" aria-label="加入'+name+'问题">＋ 加入</button></div>').join('')+'</div>';
  }
  function suggestion(c,i){
    const row=rows(c)[i];
    if(!row)return;
    const [,match,q,ask]=row;
    const evidence=(c.resume||'').split(/[。；\r\n]/).map(s=>s.trim()).find(s=>s.length<=300&&match.test(s))||'';
    return {question:q+' 追问：'+ask,evidence};
  }

  const mediaControls=()=>'<div class="ivMedia"><b>面试音频与转写</b>'+
    '<p class="asHint">可在本机试听或进行中文转写。点转写后，音频分段发送给本机服务，处理后不留存，不连接第三方。收起辅助面板会清除音频和未采用的转写，请先下载需要保留的内容。</p>'+
    '<label class="ivConfirm"><input type="checkbox" class="ivConsent">已征得候选人同意并有权处理以下材料</label>'+
    '<div class="ivActions"><button type="button" data-media="record">开始录音</button>'+
    '<button type="button" data-media="audio">选择本地音频</button>'+
    '<button type="button" data-media="text">导入转写文件</button></div>'+
    '<input type="file" class="ivMusic" accept="audio/*,.webm,.m4a" hidden>'+
    '<input type="file" class="ivFile" accept=".txt,.srt,.vtt" hidden>'+
    '<small>音频 ≤ 50 MB，单次录音限 60 分钟。文字支持 UTF-8 的 TXT、SRT 和 VTT，导入将追加至下方。</small>'+
    '<p class="ivMediaStatus" role="status"></p><div class="ivPlayer"></div></div>';
  let active=null;
  function dispose(){
    if(!active)return;
    const s=active;active=null;
    s.transcribing?.abort();
    s.watch.disconnect();
    clearInterval(s.timer);
    s.dialog.removeEventListener('close',dispose);
    if(s.rec?.state==='recording')s.rec.stop();
    s.stream?.getTracks().forEach(t=>t.stop());
    s.box.querySelector('audio')?.pause();
    if(s.url)URL.revokeObjectURL(s.url);
    s.player.replaceChildren();
    s.btn.textContent='开始录音';
    s.btn.disabled=false;
    s.tell('');
  }
  window.addEventListener('pagehide',dispose);
  function session(box){
    if(active?.box===box)return active;
    dispose();
    const dialog=box.closest('dialog');
    const s={box,dialog,player:box.querySelector('.ivPlayer'),btn:box.querySelector('[data-media=record]'),
      tell:message=>{box.querySelector('.ivMediaStatus').textContent=message}};
    s.watch=new MutationObserver(()=>{
      if(!dialog.open||!box.isConnected||!box.closest('.ivPanel')?.open)dispose();
    });
    s.watch.observe(dialog,{childList:true,subtree:true,attributes:true,attributeFilter:['open']});
    dialog.addEventListener('close',dispose,{once:true});
    active=s;
    return s;
  }
  function playback(s,file,name){
    if(s!==active)return;
    if(!file.size){s.tell('没有可试听的数据，请重新选择文件或录音。');return}
    if(s.url)URL.revokeObjectURL(s.url);
    s.url=URL.createObjectURL(file);
    const audio=document.createElement('audio'),download=document.createElement('a');
    audio.controls=true;
    audio.onerror=()=>{if(s===active&&audio.isConnected)s.tell('浏览器无法播放该格式。可下载后使用本机播放器。')};
    audio.src=s.url;
    download.href=s.url;download.download=name;download.textContent='保存到本机';
    const remove=document.createElement('button');
    remove.type='button';remove.textContent='清除音频';
    remove.onclick=dispose;
    s.player.replaceChildren(audio,download,remove);
    s.tell(name+' · '+Math.ceil(file.size/1024)+' KB');
    setupTranscription(s,file,audio);
  }
  const rate=16000;
  const timestamp=seconds=>[Math.floor(seconds/60),Math.floor(seconds%60)].map(v=>String(v).padStart(2,'0')).join(':');

  // Prefer pauses over hard cuts in the last few seconds of a window.
  function segmentEnd(pcm,start){
    if(pcm.length-start<=rate*24)return pcm.length;
    let best=start+rate*21,minimum=Infinity;
    for(let t=start+rate*22;t>=start+rate*15;t-=800){
      let energy=0;
      for(let j=t-1600;j<t+1600;j+=8)energy+=Math.abs(pcm[j]);
      if(energy<minimum){minimum=energy;best=t}
    }
    return best;
  }
  async function decodeClip(file){
    const ctx=new OfflineAudioContext(1,1,rate);
    const audio=await ctx.decodeAudioData(await file.arrayBuffer());
    if(audio.sampleRate!==rate||audio.duration<0.1||audio.duration>3601)throw Error('转写限 0.1 秒至 60 分钟，建议按面试主题分段。');
    const samples=audio.getChannelData(0);
    for(let i=1;i<audio.numberOfChannels;i++){
      const next=audio.getChannelData(i);
      for(let j=0;j<samples.length;j++)samples[j]+=next[j];
    }
    if(audio.numberOfChannels>1)for(let j=0;j<samples.length;j++)samples[j]/=audio.numberOfChannels;
    return samples;
  }
  function segmentPcm(samples,from,to){
    const pcm=new Int16Array(to-from);
    for(let i=from;i<to;i++)pcm[i-from]=Math.min(32767,Math.max(-32768,Math.round(samples[i]*32768)));
    return pcm.buffer;
  }
  function addSegment(s,audio,list,from,to,words){
    const stamp=timestamp(from);
    const section=document.createElement('article');
    section.className='ivSnippet';
    section.innerHTML='<div><button type="button" class="ivSeek">▶ '+stamp+' – '+timestamp(to)+'</button>'+
      '<button type="button" class="ivUse">核实后加入答复</button></div>'+
      '<textarea maxlength="6000" rows="3" aria-label="'+stamp+' 转写草稿"></textarea><small></small>';
    const draft=section.querySelector('textarea'),hint=section.querySelector('small');
    draft.value=words;
    const candidate=flowState.candidates.find(c=>c.id===s.box.closest('.ivPanel').dataset.iv);
    function topics(){
      const matches=candidate?rows(candidate).filter(([,re])=>re.test(draft.value)).map(r=>r[0]):[];
      hint.textContent=matches.length?'可能涉及 · '+matches.join('、'):'请确认说话人、数字和业务名词';
    }
    topics();draft.oninput=topics;
    section.querySelector('.ivSeek').onclick=async()=>{
      if(active!==s)return;
      try{
        audio.currentTime=from;
        audio.ontimeupdate=()=>{if(audio.currentTime>=to){audio.pause();audio.ontimeupdate=null}};
        await audio.play();
      }catch{hint.textContent='请在上方播放器手动定位后试听。'}
    };
    const use=section.querySelector('.ivUse');
    use.onclick=()=>{
      if(active!==s||roleView.role!=='hr'||!authorized(s.box))return;
      const field=s.box.closest('.ivPanel').querySelector('.ivText');
      if(!draft.value.trim()){hint.textContent='请先核实并填写该段答复。';return}
      const next=[field.value,'['+stamp+'] '+draft.value.trim()].filter(Boolean).join('\n');
      if(next.length>field.maxLength){hint.textContent='答复将超过 6000 字，请节选后再添加。';return}
      field.value=next;field.dispatchEvent(new Event('input',{bubbles:true}));
      use.disabled=true;use.textContent='已加入答复';draft.readOnly=true;
      hint.textContent='可在下方答复框内继续修改。';
    };
    list.append(section);
  }

  async function setupTranscription(s,file,audio){
    const pane=document.createElement('div');
    pane.className='ivAsr';pane.innerHTML='<small role="status">检查本机转写环境…</small>';
    s.player.append(pane);
    const valid=()=>s===active&&pane.isConnected&&s.box.querySelector('.ivConsent').checked&&roleView.role==='hr';
    const request=async(path,body,signal)=>{
      const headers={'X-HR-Demo':'1'};
      if(body)headers['X-ASR-Consent']='1';
      const response=await demoFetch('/asr-'+path,{method:'POST',headers,body,signal});
      const data=await response.json();
      if(!response.ok)throw Error(data.message||'本机转写服务不可用。');
      return data;
    };
    try{
      const status=await request('status');
      if(!valid())return;
      if(!status.available||!window.OfflineAudioContext){
        pane.firstChild.textContent=status.available?'此浏览器无法解码音频，可导入转写文件。':status.message;
        return;
      }
    }catch{if(valid())pane.firstChild.textContent='本机转写不可用，可导入转写文件。';return}
    pane.innerHTML='<div><button type="button" class="ivStart primary">本机中文转写</button>'+
      '<button type="button" class="ivExport" hidden>导出转写 TXT</button></div>'+
      '<small>SenseVoice · 不区分说话人。请回听、删去面试官提问，再手动加入候选人答复。</small>'+
      '<progress hidden class="ivProgress" aria-label="转写进度"></progress><small class="ivState" role="status"></small><div class="ivSegments"></div>';
    const start=pane.querySelector('.ivStart'),save=pane.querySelector('.ivExport'),progress=pane.querySelector('.ivProgress');
    const info=pane.querySelector('.ivState'),list=pane.querySelector('.ivSegments');
    let offset=0;
    save.onclick=()=>{
      if(!valid())return;
      const lines=[...list.children].map(el=>'['+el.dataset.stamp+'] '+el.querySelector('textarea').value).join('\n');
      const a=document.createElement('a');
      const url=URL.createObjectURL(new Blob(['\uFEFF',lines],{type:'text/plain;charset=utf-8'}));
      a.download='面试转写草稿-'+Date.now()+'.txt';a.href=url;a.click();
      setTimeout(()=>URL.revokeObjectURL(url),3000);
    };
    start.onclick=async()=>{
      if(!valid())return;
      if(s.transcribing){s.transcribing.abort();return}
      const task=s.transcribing=new AbortController();
      start.textContent='取消转写';
      info.textContent='正在本机解码，首次启动模型可能需要一些时间…';
      try{
        if(audio.duration>3601&&Number.isFinite(audio.duration))throw Error('请将音频拆分为 60 分钟以内再试。');
        const samples=await decodeClip(file);
        if(!valid())return;
        progress.hidden=false;progress.max=samples.length;progress.value=offset;
        while(offset<samples.length){
          if(task.signal.aborted||!valid())throw new Error('转写已取消。');
          const end=segmentEnd(samples,offset);
          info.textContent='转写中 · '+timestamp(offset/rate)+' / '+timestamp(samples.length/rate);
          const result=await request('transcribe',segmentPcm(samples,offset,end),task.signal);
          if(task.signal.aborted||!valid())throw new Error('转写已取消。');
          if(result.text){
            addSegment(s,audio,list,offset/rate,end/rate,result.text);
            list.lastChild.dataset.stamp=timestamp(offset/rate);save.hidden=false;
          }
          progress.value=offset=end;
        }
        start.hidden=true;
        info.textContent=list.children.length?'已识别 '+list.children.length+' 段 · 请核对原音，未自动写入面试记录。':'未识别到有效语音，请检查音量或换一份音频。';
      }catch(err){
        if(valid())info.textContent=task.signal.aborted?'转写已取消，已完成的片段仍可编辑。':
          err.name==='EncodingError'?'浏览器无法解码此音频，请改用 WAV 或 MP3。':err.message||'转写失败，可导入已有文本。';
      }finally{
        s.transcribing=null;
        start.textContent=offset?'继续转写':'本机中文转写';
      }
    };
  }
  async function record(s){
    if(s.busy){
      if(s.rec?.state==='recording'){s.btn.disabled=true;s.rec.stop();s.stream.getTracks().forEach(t=>t.stop())}
      else dispose();
      return;
    }
    if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder){s.tell('浏览器暂不支持录音，请使用本地音频。');return}
    s.busy=true;
    s.tell('等待麦克风授权…');s.btn.textContent='取消请求';
    try{
      const stream=await navigator.mediaDevices.getUserMedia({audio:true});
      if(s!==active){stream.getTracks().forEach(t=>t.stop());return}
      s.stream=stream;
      const rec=s.rec=new MediaRecorder(stream);
      const chunks=[];
      const started=Date.now();
      rec.ondataavailable=e=>{if(s===active&&e.data.size)chunks.push(e.data)};
      rec.onerror=()=>{if(s===active){dispose();s.tell('本次录音失败，请检查设备。')}};
      rec.onstop=()=>{
        stream.getTracks().forEach(t=>t.stop());
        if(s!==active)return;
        clearInterval(s.timer);s.busy=false;
        s.btn.disabled=false;s.btn.textContent='开始录音';
        const type=rec.mimeType||chunks[0]?.type||'audio/webm';
        const ext=type.includes('mp4')?'m4a':type.includes('ogg')?'ogg':'webm';
        playback(s,new Blob(chunks,{type}),'面试录音-'+started+'.'+ext);
      };
      rec.start(1000);
      s.btn.textContent='停止录音';
      s.tell('正在录音 · 0 秒');
      s.timer=setInterval(()=>{
        const elapsed=Math.floor((Date.now()-started)/1000);
        s.tell('正在录音 · '+elapsed+' 秒');
        if(elapsed>=3600&&rec.state==='recording')rec.stop();
      },1000);
    }catch{
      if(s===active){dispose();s.tell('录音未开启。请确认麦克风权限或选择本地音频。')}
    }
  }
  function transcript(raw,ext){
    if(raw.includes('\0'))throw Error('请使用 UTF-8 文字文件。');
    const clean=raw.replace(/\r\n?/g,'\n').trim();
    if(ext==='txt')return clean;
    const cues=[];
    for(const block of clean.split(/\n[ \t]*\n/)){
      const lines=block.split('\n');
      if(/^(NOTE|STYLE|REGION)\b/.test(lines[0]))continue;
      const i=lines.findIndex(t=>t.includes('-->'));
      const t=lines[i]?.match(/^\s*((?:\d+:)?\d{2}:\d{2}[.,]\d{3})\s+-->\s+(?:\d+:)?\d{2}:\d{2}[.,]\d{3}/);
      if(!t)continue;
      const words=lines.slice(i+1).join(' ').replace(/<v ([^>]+)>/gi,'$1：').replace(/<[^>]+>/g,'').trim();
      if(words)cues.push('['+t[1].replace(',','.')+'] '+words);
    }
    return cues.join('\n');
  }
  function authorized(box){
    if(box.querySelector('.ivConsent').checked)return true;
    box.querySelector('.ivMediaStatus').textContent='请先确认已获得候选人同意。';
    return false;
  }
  document.addEventListener('click',e=>{
    const hit=e.target.closest('button[data-media]');
    if(!hit||roleView.role!=='hr')return;
    const box=hit.closest('.ivMedia');
    if(!authorized(box))return;
    const s=session(box),key=hit.dataset.media;
    if(s.busy&&key!=='record'){s.tell('请先停止录音或取消麦克风请求。');return}
    if(s.url&&key!=='text'){s.tell('请先保存需要保留的音频，再点击清除音频。');return}
    if(key==='record')record(s);
    else box.querySelector(key==='audio'?'.ivMusic':'.ivFile').click();
  });
  document.addEventListener('change',async e=>{
    const el=e.target,box=el.closest('.ivMedia');
    if(!box||roleView.role!=='hr')return;
    if(el.matches('.ivConsent')){if(!el.checked)dispose();box.querySelector('.ivMediaStatus').textContent='';return}
    if(!el.matches('.ivMusic,.ivFile'))return;
    const file=el.files?.[0];el.value='';
    if(!file||!authorized(box))return;
    const s=session(box);
    if(s.busy)return;
    if(el.matches('.ivMusic')){
      if(file.size>50*1024*1024||!(/\.(webm|m4a|mp3|wav|flac|aac|ogg|opus)$/i.test(file.name)||file.type.startsWith('audio/'))){
        s.tell('请选择 50 MB 以内的音频文件。');return;
      }
      playback(s,file,file.name);
      return;
    }
    const ext=file.name.split('.').pop().toLowerCase();
    if(file.size>512*1024||!['txt','srt','vtt'].includes(ext)){s.tell('请选择 512 KB 以内的 TXT、SRT 或 VTT。');return}
    try{
      const raw=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
      if(active!==s)return;
      const words=transcript(raw,ext);
      if(!words){s.tell('未找到可导入的转写，原文字已保留。');return}
      const input=box.closest('.ivPanel').querySelector('.ivText');
      const next=[input.value,words].filter(Boolean).join('\n');
      if(next.length>input.maxLength){s.tell('合计超过 6000 字，请先节选重点。原文字已保留。');return}
      input.value=next;input.dispatchEvent(new Event('input',{bubbles:true}));
      s.tell('已追加 '+words.length+' 字，请核对下方转写。');
    }catch{if(s===active)s.tell('请检查文件是否为有效 UTF-8 文本。原文字已保留。')}
  });

  function panel(c){
    return '<details class="ivPanel" data-iv="'+esc(c.id)+'"><summary>面试辅助 · 转写与独立评分 <small>选用</small></summary>'+
      '<p class="asHint">语音转写使用本机模型，答复核对采用本地规则。只核对证据完整性，不评定胜任力，不自动录用或淘汰。</p>'+mediaControls()+
      '<div class="asHeading"><b>1　核对答复</b><button type="button" data-iv-action="example">试用虚构答复</button></div>'+
      '<label>粘贴已获同意的脱敏转写（最多 6000 字）<textarea class="ivText" maxlength="6000" rows="4" placeholder="每行一段候选人答复，可带时间戳。也可直接使用下方已填的逐项答复。"></textarea></label>'+
      '<small>转写仅在本次表单内处理。未选入摘要的转写不保存。</small><small class="ivMessage" role="status"></small>'+
      '<div class="asHeading"><b>2　面试官先独立评分</b></div>'+
      '<p class="asHint">每项 1–5 分。提到主题得 1 分，另有个人职责、行动、业务数量、核对凭据各加 1 分。缺少证据可不评。</p>'+
      rows(c).map(([name,,q,ask])=>'<div class="ivPrompt"><div><b>'+name+'</b><p>'+q+'</p><small>追问　'+ask+'</small></div>'+
        '<select class="ivRating" aria-label="'+name+'证据完整度"><option value="">未评</option>'+[1,2,3,4,5].map(n=>'<option value="'+n+'">'+n+' 分</option>').join('')+'</select></div>').join('')+
      '<button type="button" class="asAdd" data-iv-action="compare">对照本地参考与原话</button>'+
      '<div class="ivOutput" aria-live="polite"></div></details>';
  }
  const markers=[
    ['个人职责',/本人|个人负责|独立|我(?!们)/],
    ['行动',/跟进|开发|签约|制定|推动|协调|复核|核对|对账|处理|盘点|验证|完成|安排|催收|拆解|审核|跟踪|收回|发货|联系|调整|整理|追踪/],
    ['业务数量',/\d+(?:\.\d+)?\s*(?:万|元|家|间|个|笔|台|件|天|单|人|%|％|次|户|套|箱)/],
    ['核对凭据',/台账|对账单|合同|凭证|记录|发票|报表|清单|流水|回单|签收单|月报|系统截图|工单/]
  ];
  // Only a single source sentence can supply all four markers; do not combine unrelated answers.
  function quotes(text){
    return text.split(/[\r\n]+/u).map(s=>s.trim())
      .filter(s=>s&&!/(?:面试官|主持人|HR|提问|问)\s*[:：]/i.test(s))
      .flatMap(s=>s.split(/(?<=[。！？!?])/u)).map(s=>s.trim())
      .filter(s=>s&&!/[?？]$/.test(s)).map(s=>s.replace(/[。！!]$/,''));
  }
  function evaluate(lines,match){
    const candidates=lines.filter(s=>match.test(s));
    if(!candidates.length)return {hint:'未找到相关原话'};
    const positive=candidates.filter(s=>!/(?:没有|没做|没负责|没开发|从未|不曾|不负责|未曾|未核实|并非|未参与|未负责|未开发|未独立|没参与|不涉及|无经验|不清楚|不了解|不知道|无法)/.test(s));
    if(!positive.length)return {hint:'含否定或待核实表述，交由人工核对',quote:candidates[0]};
    return positive.map(quote=>{
      const hits=markers.filter(([,pattern])=>pattern.test(quote)).map(([key])=>key);
      return {quote,hits,score:1+hits.length};
    }).sort((a,b)=>b.score-a.score)[0];
  }
  function countCheck(c,lines){
    const count=/(?:独立|本人|个人|我(?!们))[^。！？；\n\d]{0,12}(\d+)\s*家/;
    const before=(c.resume||'').match(count);
    const after=lines.map(s=>s.match(count)).find(m=>m&&before&&Number(m[1])!==Number(before[1]));
    if(!after)return '';
    return '个人数量待核实。简历「'+before[0]+'」，答复「'+after[0]+'」。请追问时间范围、对象和团队分工。';
  }
  function compare(c,form){
    const panel=form.querySelector('.ivPanel');
    const ratings=[...panel.querySelectorAll('.ivRating')].map(el=>el.value);
    const lines=quotes([...form.querySelectorAll('.ivText,.asAnswer')].map(el=>el.value).join('\n'));
    if(!lines.length||!ratings.some(Boolean))return {error:'请先填写候选人答复，并独立评至少一项。'};
    const warning=countCheck(c,lines);
    const summary=['【面试证据核对 · 本地规则示例 · 满分 5】'];
    if(warning)summary.push(warning);
    const html=rows(c).map(([name,match,,ask],i)=>{
      const human=ratings[i];
      const ref=human?evaluate(lines,match):{hint:'未评，不参与对照'};
      const diff=ref.score?Math.abs(Number(human)-ref.score):null;
      const label=name+'　人工 '+(human||'未评')+' / 参考 '+(ref.score||'—')+(diff===null?'':' · 相差 '+diff+' 分');
      const reason=ref.hint||['主题',...ref.hits].join('、');
      const follow=human&&(!ref.score||diff>=2);
      const clip=ref.quote?'「'+Array.from(ref.quote).slice(0,84).join('')+(Array.from(ref.quote).length>84?'…':'')+'」':'';
      summary.push(label+(follow?' · 待核实':'')+'。'+reason+clip);
      return '<div class="ivResult"><b>'+label+'</b><small>'+reason+'</small>'+
        (ref.quote?'<p>「'+esc(ref.quote)+'」</p>':'')+(follow?'<p class="asWarn">建议追问　'+ask+'</p>':'')+'</div>';
    }).join('');
    return {summary:summary.join('\n'),html:'<div class="asHeading"><b>3　复核差异</b><small>相差 2 分起提示追问</small></div>'+
      '<p class="asHint">按单句匹配，取命中项最多的一句。关键词可能误判，凭据是否真实请另行核实。</p>'+
      (warning?'<p class="asWarn">'+esc(warning)+'</p>':'')+html};
  }

  function render(panel,result){
    const target=panel.querySelector('.ivOutput');
    target.innerHTML=result.error?'<p class="asWarn">'+esc(result.error)+'</p>':
      result.html+'<details><summary>查看将附入面试意见的摘要</summary><p class="ivNote">'+esc(result.summary)+'</p></details>'+
      '<label class="ivConfirm"><input type="checkbox" class="ivInclude">已核实，随面试意见保存摘要及引文</label>'+
      '<small>未勾选则仅保存原有面试意见与逐项答复。</small>';
    target.scrollIntoView({block:'nearest'});
  }
  function example(c){
    const name=rows(c)[0][0];
    return ({
      渠道开发:'[00:12] 团队开发了12家经销商，本人负责4家，签约记录可查。\n[00:42] 我按品类拆解销量目标。\n[01:26] 我每周跟进逾期回款。',
      账款核对:'我核对了4笔回款，留有银行流水。\n我整理了结账凭证。\n我复核了报销金额。',
      库存盘点:'我盘点了8台样机，台账已核对。\n我安排出库。\n我跟进了门店配送。',
      招聘交付:'我安排了6人面试，保留招聘记录。\n我核对了入职清单。\n我复核了绩效。',
      任务交付:'我负责交付，完成了4个项目，保留验收记录。\n我协调了团队分工。\n我跟踪了异常处理。'
    })[name];
  }
  document.addEventListener('click',e=>{
    const hit=e.target.closest('[data-iv-action]');
    if(!hit||roleView.role!=='hr')return;
    const panel=hit.closest('.ivPanel'),form=panel.closest('form');
    const c=flowState.candidates.find(item=>item.id===panel.dataset.iv);
    if(!c||c.stage!=='screened'||c.requestClosed)return;
    if(hit.dataset.ivAction==='example'){
      const input=panel.querySelector('.ivText');
      if(!input.value.trim()){
        input.value=example(c);
        input.dispatchEvent(new Event('input',{bubbles:true}));
      }else panel.querySelector('.ivMessage').textContent='已保留填写的答复。清空转写后可填入示例。';
      input.focus();
    }else render(panel,compare(c,form));
  });
  document.addEventListener('input',e=>{
    if(!e.target.matches('.ivText,.ivRating,.asAnswer'))return;
    if(e.target.matches('.ivText'))e.target.closest('.ivPanel').querySelector('.ivMessage').textContent='';
    const target=e.target.closest('form')?.querySelector('.ivOutput');
    if(target?.childElementCount)target.innerHTML='<p class="asHint">答复或评分已变更，请重新对照。</p>';
  });
  function append(form,payload){
    if(active?.transcribing)throw Error('请先等待本机转写完成或取消转写。');
    if(active?.busy)throw Error('保存前请先停止录音或取消麦克风请求。');
    const panel=form.querySelector('.ivPanel');
    if(!panel?.querySelector('.ivInclude')?.checked)return;
    const c=flowState.candidates.find(item=>item.id===panel.dataset.iv);
    if(roleView.role!=='hr'||!c||c.id!==payload.id)throw Error('请重新核对当前面试人员');
    const result=compare(c,form);
    if(!result.summary||panel.querySelector('.ivNote')?.textContent!==result.summary)throw Error('请重新对照面试答复');
    const note=payload.note.trim()+'\n'+result.summary;
    if(note.length>800)throw Error('面试意见与摘要合计超过 800 字，请精简或取消附入摘要');
    if(/[<>\0]/.test(note))throw Error('面试记录含有尖括号或空字符，请核对原文');
    payload.note=note;
  }
  return {intro,prompts,suggestion,panel,append};
})();

'use strict';

const resumeBatch=(()=>{
  const isHR=()=>roleView.role==='hr'&&viewId==='hiring';
  function card(c){
    if(!isHR())return '';
    const text=c.resumeOriginal||c.resume||'';
    const label=c.resumeFile?'查看原始简历 ›':text?'查看简历 / 补传原件 ›':'上传原始简历 ›';
    return '<section class="rbCard"><div class="row"><strong>候选人简历</strong>'+
      btn('seeResume',label,'link')+'</div><p>'+esc(text||'暂无简历，请向招聘经办人核实原始材料。')+'</p>'+
      '<small>'+esc(c.source||'来源未登记')+' · '+(c.resumeFile?'原件已保存 · '+esc(c.resumeFile.name):'原件未上传')+'</small></section>';
  }
  async function send(path,payload){
    const response=await demoFetch(path,{method:'POST',headers:{'X-HR-Demo':'1'},body:JSON.stringify(payload)});
    const result=await response.json();
    if(!response.ok)throw Error(result.message||'简历操作失败');
    return result;
  }
  function encode(file){
    return new Promise((resolve,reject)=>{
      const reader=new FileReader();
      reader.onload=()=>resolve(String(reader.result).split(',',2)[1]);
      reader.onerror=()=>reject(Error('无法读取原始简历'));
      reader.readAsDataURL(file);
    });
  }
  async function saveOriginal(file,payload){
    if(!/\.(txt|docx|pdf)$/i.test(file.name)||!file.size||file.size>2097152)throw Error('请选择 2 MB 内的 TXT、DOCX 或 PDF 简历');
    const result=await send('/resume-save',{...payload,filename:file.name,content:await encode(file)});
    signalRecordChange();
    return result;
  }
  async function detail(c){
    if(!isHR())return;
    const file=c.resumeFile;
    dialog(c.name+' · 候选人简历','<div class="rbFull"><span>'+esc([c.role,c.source,c.email].filter(Boolean).join(' · '))+'</span>'+
      '<section class="rbOriginal">'+(file?'<div class="row"><h3>原始简历</h3><span id="rbOriginalInfo">'+esc(file.name)+' · '+Math.ceil(file.size/1024)+' KB</span></div><div id="rbOriginalLinks" class="rbOriginalLinks">正在读取原文件…</div><div id="rbOriginalContent"></div>':
      '<div class="row"><h3>原始简历</h3><span>尚未上传</span></div><p>可补传此候选人的原始文件，保存后可随时在这里查看。</p><input type="file" id="rbOriginalPick" accept=".txt,.docx,.pdf"><button type="button" id="rbOriginalSave" class="primary">保存原件</button><p id="rbOriginalStatus" role="status"></p>')+'</section>'+
      (c.resumeOriginal?'<h3>已核对简历文本</h3><p>'+esc(c.resumeOriginal)+'</p>':'')+
      (c.resume!==c.resumeOriginal?'<h3>简历摘要</h3><p>'+esc(c.resume)+'</p>':'')+'</div>');
    const viewer=$('body').querySelector('.rbFull'),modal=$('dialog'),token=viewToken;
    let url='';
    const active=()=>viewer.isConnected&&modal.open&&isHR()&&token===viewToken;
    modal.addEventListener('close',()=>{if(url)URL.revokeObjectURL(url);viewer.remove()},{once:true});
    if(!file){
      $('rbOriginalSave').onclick=async()=>{
        if(sending||!active())return;
        const pick=$('rbOriginalPick'),status=$('rbOriginalStatus'),save=$('rbOriginalSave'),selected=pick.files[0];
        if(!selected){status.textContent='请先选择原始简历文件';return}
        sending=true;save.disabled=pick.disabled=$('close').disabled=true;
        try{
          const state=await saveOriginal(selected,{action:'attach',id:c.id});
          if(!active())return;
          flowState=state;
          paint();
          const updated=state.candidates.find(x=>x.id===c.id);
          detail(updated);
          toast('原始简历已保存');
        }catch(e){if(active())status.textContent=e.message}
        finally{sending=false;save.disabled=pick.disabled=$('close').disabled=false}
      };
      return;
    }
    try{
      const original=await send('/resume-original',{id:c.id});
      if(!active())return;
      const bytes=Uint8Array.from(atob(original.content),x=>x.charCodeAt(0));
      const mime={pdf:'application/pdf',docx:'application/vnd.openxmlformats-officedocument.wordprocessingml.document',txt:'text/plain'}[original.kind];
      url=URL.createObjectURL(new Blob([bytes],{type:mime}));
      const links=$('rbOriginalLinks');
      links.replaceChildren();
      if(original.kind==='pdf'){
        const open=document.createElement('a');
        open.href=url;open.target='_blank';open.rel='noopener';open.textContent='打开原始 PDF';
        links.append(open);
      }
      const download=document.createElement('a');
      download.href=url;download.download=original.name;download.textContent='下载原始文件';
      links.append(download);
      const content=$('rbOriginalContent');
      if(original.kind==='pdf'){
        const frame=document.createElement('iframe');
        frame.src=url;frame.title='原始 PDF 简历';frame.className='rbPdf';
        content.append(frame);
      }
      const heading=document.createElement('h3');
      heading.textContent=original.kind==='docx'?'原件文字预览（下载可查看原排版）':'原件文字预览';
      const body=document.createElement('p');
      body.textContent=original.text;
      content.append(heading,body);
    }catch(e){if(active())$('rbOriginalLinks').textContent=e.message}
  }

  const normalize=s=>s.trim().toLowerCase().replace(/\s+/g,'');
  function status(row,rows){
    if(row.error)return row.error;
    if(row.id)return '已登记';
    const email=row.email.trim().toLowerCase();
    if(!row.name.trim()||row.name.length>30)return '请核对姓名';
    if(!/^[a-z0-9][a-z0-9._+-]{0,60}@example\.(com|org)$/.test(email))return '请使用虚构邮箱 @example.org 或 @example.com';
    if(!row.resume.trim()||row.resume.length>1500)return '请填写摘要，最多 1500 字';
    if(!row.text.trim()||row.text.length>6000)return '请核对简历正文，最多 6000 字';
    if(!row.source.trim())return '请补充来源';
    if(/[<>\0]/.test(row.name+row.resume+row.text+row.source))return '请移除尖括号或空字符';
    const existing=flowState.candidates;
    const previous=rows.slice(0,rows.indexOf(row)).filter(r=>r.selected&&!r.error);
    if(existing.some(c=>c.email?.toLowerCase()===email))return '邮箱已登记，请查看原候选人';
    if(previous.some(r=>r.email.trim().toLowerCase()===email))return '与本批前一份简历邮箱重复';
    const sameName=c=>normalize(c.name)===normalize(row.name);
    if([...existing,...previous].some(c=>sameName(c)&&normalize(c.resumeOriginal||c.text||c.resume||'')===normalize(row.text)))return '姓名和正文重复，请核对';
    if(!row.confirmName&&[...existing,...previous].some(sameName))return '同名，请确认是否为不同人员';
    return row.failure||'';
  }
  async function extract(file){
    if(!/\.(txt|docx|pdf)$/i.test(file.name))throw Error('仅支持 TXT、DOCX 或文字版 PDF');
    if(!file.size||file.size>2097152)throw Error('单份文件应为 1 字节至 2 MB');
    const response=await demoFetch('/resume-preview',{method:'POST',headers:{'X-HR-Demo':'1'},body:file});
    const data=await response.json();
    if(!response.ok)throw Error(data.message||'解析失败');
    return data;
  }

  // A closed work-skills list keeps age, gender and other personal traits out of the rubric.
  const skills={
    '渠道拓展':['渠道开发','经销商开发','开发经销商','新开门店','拓展渠道'],
    '回款跟进':['回款','应收账款','应收款','催收'],
    '门店运营':['门店运营','陈列','促销','终端维护'],
    '客户维护':['客户维护','客户回访','客户关系','客户拜访'],
    '团队带教':['带教','团队管理','培训','辅导新人'],
    '对账结算':['对账','结算','发票','核销'],
    '目标管理':['销售目标','目标分解','达成率','目标拆解'],
    '数据分析':['数据分析','报表','数据透视','经营分析'],
    '库存管理':['盘点','库存','仓储','出入库'],
    '人事招聘':['招聘','面试','人才寻访','简历筛选'],
    '考勤薪酬':['绩效','薪酬','考勤','工资核算'],
    '售后服务':['退换货','维修','工单','售后']
  };

  function excerpt(text,skill){
    const lines=text.split(/\r?\n/);
    for(const [lineNo,line] of lines.entries()){
      const found=skills[skill].map(term=>({term,index:line.indexOf(term)}))
        .filter(x=>x.index>=0).sort((a,b)=>a.index-b.index)[0];
      if(!found)continue;
      const {term,index}=found,end=index+term.length;
      const start=Math.max(0,index-20),stop=Math.min(line.length,end+20);
      return '<small>第 '+(lineNo+1)+' 行</small>'+(start?'…':'')+esc(line.slice(start,index))+
        '<mark>'+esc(term)+'</mark>'+esc(line.slice(end,stop))+(stop<line.length?'…':'');
    }
    return '';
  }

  function comparison(plans,ready){
    const group=$('rbGroup'),settings=$('rbStandards'),results=$('rbMatrix'),rules=new Map();
    const role=job=>job===''?'销售代表（演示）':plans[Number(job)].role;
    const roles=[...new Set(['销售代表（演示）',...plans.map(p=>p.role)])];
    group.innerHTML=roles.map(r=>'<option>'+esc(r)+'</option>').join('');
    function rubric(){
      const job=group.value;
      if(!rules.has(job)){
        const names=/人事|招聘|人力/.test(job)?['人事招聘','考勤薪酬','团队带教']:
          /财务|会计|出纳/.test(job)?['对账结算','回款跟进','数据分析']:
          /主管|经理/.test(job)?['团队带教','目标管理','渠道拓展']:['渠道拓展','回款跟进','门店运营'];
        rules.set(job,names.map((name,i)=>({name,weight:[40,35,25][i]})));
      }
      return rules.get(job);
    }
    function render(){
      const groupRows=ready().filter(r=>role(r.job)===group.value);
      const criteria=rubric(),sum=criteria.reduce((n,c)=>n+c.weight,0);
      $('rbSum').textContent='合计 '+sum+'%';
      $('rbCount').textContent=groupRows.length+' 份待登记';
      if(new Set(criteria.map(c=>c.name)).size!==criteria.length){
        results.textContent='维度重复，请选择不同的工作要求。';return;
      }
      if(criteria.some(c=>!Number.isInteger(c.weight)||c.weight<1)||sum!==100){
        results.textContent='各项权重须为正整数，合计 100% 后显示对照。';return;
      }
      if(!groupRows.length){
        results.textContent='本岗位暂无可对照的简历。仅显示勾选且通过登记校验的记录。';return;
      }
      const headings=criteria.map(({name,weight})=>'<th scope="row">'+esc(name)+'<small>权重 '+weight+'%</small></th>');
      const columns=groupRows.map(r=>criteria.map(c=>excerpt(r.text,c.name)));
      const evidence=headings.map((heading,i)=>'<tr>'+heading+columns.map(col=>
        '<td>'+(col[i]||'<span class="rbMissing">未提及 · 待追问</span>')+'</td>').join('')+'</tr>').join('');
      results.innerHTML='<table aria-label="简历岗位要求覆盖度对照"><thead><tr><th scope="col">岗位要求</th>'+
        groupRows.map(r=>'<th scope="col">'+esc(r.name)+'<small>'+esc(r.file)+'</small></th>').join('')+
        '</tr></thead><tbody>'+evidence+'<tr><th scope="row">文本覆盖度</th>'+
        columns.map(col=>'<td><b>'+criteria.reduce((n,c,i)=>n+(col[i]?c.weight:0),0)+'%</b> · '+col.filter(Boolean).length+' / '+criteria.length+' 项</td>').join('')+'</tr></tbody></table>';
    }
    function editRules(){
      const criteria=rubric();
      settings.innerHTML=criteria.map(({name,weight},i)=>
        '<div><select aria-label="维度 '+(i+1)+'">'+Object.keys(skills).map(s=>'<option'+(s===name?' selected':'')+'>'+esc(s)+'</option>').join('')+
        '</select><input aria-label="权重 '+(i+1)+'" type="number" min="1" max="100" step="1" value="'+weight+'">%<small>'+esc(skills[name].join(' / '))+'</small></div>').join('');
      [...settings.children].forEach((el,i)=>{
        el.querySelector('select').onchange=e=>{
          criteria[i].name=e.target.value;
          el.querySelector('small').textContent=skills[e.target.value].join(' / ');render();
        };
        el.querySelector('input').oninput=e=>{criteria[i].weight=Number(e.target.value);render()};
      });
      $('rbSize').textContent=criteria.length===3?'＋ 第四项':'移除第四项';
      render();
    }
    group.onchange=editRules;
    bind('rbSize',()=>{
      const criteria=rubric();
      if(criteria.length===3){
        criteria.push({name:Object.keys(skills).find(s=>!criteria.some(c=>c.name===s)),weight:25});
        criteria.forEach(c=>c.weight=25);
      }else{
        criteria.pop();
        criteria.forEach((c,i)=>c.weight=[40,35,25][i]);
      }
      editRules();
    });
    editRules();
    return render;
  }

  function open(){
    if(sending||!isHR())return;
    const plans=(flowState.staffing?.requests||[]).filter(p=>p.canRecruit);
    const options='<option value="">销售代表（演示） · 无申请号</option>'+plans.map((p,i)=>
      '<option value="'+i+'">'+esc([p.department,p.role,p.requestRef].join(' · '))+'</option>').join('');
    dialog('批量导入简历','<div id="rbRoot">'+
      '<p class="explain">请选择虚构简历，每份文件限一人。支持 TXT、DOCX、文字版 PDF，每批 10 份，每份 2 MB。登记后将保存原始文件和核对后的文字，原件仅 HR 可查看。</p>'+
      '<div class="rbTools"><button id="rbChoose" type="button">＋ 选择文件</button>'+
      '<input id="rbFiles" type="file" hidden multiple accept=".pdf,.txt,.docx">'+
      btn('rbDemo','试用 3 份示例','link')+'</div>'+
      '<details id="rbCompare"><summary>按岗位对照简历证据 <small id="rbCount"></small></summary>'+
        '<p>本批本地规则 · 按导入顺序查看。正文提及任一列出的词即累计该项权重。否定或团队经历也可能命中，请逐条核实。覆盖度只反映文字提及情况，不评价个人能力，不影响登记或录用。</p>'+
        '<div class="rbTools"><label>岗位 <select id="rbGroup"></select></label>'+
        btn('rbSize','＋ 第四项','link')+'<b id="rbSum"></b></div>'+
        '<div id="rbStandards"></div><small class="rbScrollHint">左右滑动对比同岗简历</small>'+
        '<div id="rbMatrix" role="region" aria-label="岗位要求简历对照" tabindex="0"></div></details>'+
      '<div id="rbRows"></div><div class="rbFoot"><span id="rbReport" role="status">选好后可逐份核对岗位和摘要。</span>'+
      btn('rbDone','关闭')+btn('rbCommit','登记所选','primary')+'</div></div>');
    const modal=$('dialog'),root=$('rbRoot'),report=$('rbReport'),rows=[];
    const live=()=>modal.open&&root.isConnected&&isHR();
    let parsing=false;
    const close=()=>{if(!sending)modal.close()};
    modal.oncancel=e=>{if(sending)e.preventDefault()};
    modal.addEventListener('close',()=>{
      if(root.isConnected)root.remove();
    },{once:true});
    const display=(r,i)=>{
      const entry=document.createElement('details');
      entry.className='rbRow';
      entry.innerHTML='<summary><input type="checkbox" aria-label="选择第 '+(i+1)+' 份" data-key="selected" checked>'+
        '<span class="rbFile">'+esc(r.file)+'</span><span class="rbFlag"></span></summary>'+
        '<div class="rbFields"><label>姓名<input maxlength="30" data-key="name"></label>'+
        '<label>演示邮箱<input data-key="email" maxlength="95" type="email"></label>'+
        '<label>招聘岗位与原申请号<select data-key="job">'+options+'</select></label>'+
        '<label>应聘来源<input maxlength="35" data-key="source"></label>'+
        '<label class="rbSpan">简历摘要 · 初筛与提问依据，最多 1500 字'+
        (r.text?.length>1500?'（已预填前 1500 字，全文另存）':'')+
        '<textarea rows="3" maxlength="1500" data-key="resume"></textarea></label>'+
        '<details class="rbSpan"><summary>核对提取的全文 · 最多 6000 字</summary>'+
        '<textarea aria-label="简历文本" data-key="text" rows="8" maxlength="6000"></textarea></details>'+
        '<label class="rbSame rbSpan" hidden><input type="checkbox" data-key="confirmName"> 已核实同名人员为不同人</label></div>';
      r.el=entry;
      for(const input of entry.querySelectorAll('[data-key]')){
        const key=input.dataset.key;
        if(input.type!=='checkbox')input.value=r[key]||'';
        else input.checked=!!r[key];
        input.oninput=()=>{
          r[key]=input.type==='checkbox'?input.checked:input.value;
          if(['name','email'].includes(key)){
            r.confirmName=false;entry.querySelector('[data-key=confirmName]').checked=false;
          }
          r.failure='';
          refresh();
        };
      }
      if(r.error){
        entry.querySelector('.rbFields').textContent=r.error;
        entry.querySelector('input').disabled=true;
      }
      $('rbRows').append(entry);
    };
    function ready(){return rows.filter(r=>r.selected&&!r.id&&!status(r,rows))}
    const compare=comparison(plans,ready);
    function refresh(){
      if(!live())return;
      compare();
      for(const r of rows){
        const message=status(r,rows);
        r.el.querySelector('.rbFlag').textContent=message||(r.selected?'可登记':'已跳过');
        r.el.classList.toggle('rbIssue',!!message&&!r.id);
        const same=r.el.querySelector('.rbSame');
        if(same)same.hidden=!r.confirmName&&!message.startsWith('同名');
        for(const input of r.el.querySelectorAll('select,textarea,input'))input.disabled=!!(sending||parsing||r.id||r.error);
      }
      const n=ready().length,registered=rows.filter(r=>r.id).length;
      if(rows.length)report.textContent='共 '+rows.length+' 份 · 可登记 '+n+' 份 · 已登记 '+registered+' 份';
      $('rbCommit').disabled=!n||sending||parsing;
      $('rbCommit').textContent=sending?'登记中…':'登记所选（'+n+'）';
      $('rbDemo').disabled=$('rbChoose').disabled=sending||parsing||rows.length>=10;
      $('rbDone').disabled=$('close').disabled=sending;
      $('rbDone').textContent=registered?'返回名单':'关闭';
    }
    async function add(files){
      if(!files.length||parsing||sending)return;
      if(files.length+rows.length>10){report.textContent='本批最多 10 份，请减少选择数量';return}
      parsing=true;
      refresh();
      for(const file of files){
        report.textContent='正在读取 '+file.name;
        const r={file:file.name,originalFile:file,selected:true,source:'文件导入',job:''};
        try{
          Object.assign(r,await extract(file));
          r.resume=r.text.slice(0,1500).replace(/[\uD800-\uDBFF]$/,'');
        }catch(e){r.error=e.message;r.selected=false}
        if(!live())return;
        display(r,rows.length);
        rows.push(r);
      }
      parsing=false;
      refresh();
      const first=rows.find(r=>!r.id&&!r.error);
      if(first)first.el.open=true;
    }
    bind('rbChoose',()=>$('rbFiles').click());
    $('rbFiles').onchange=e=>{add([...e.target.files]);e.target.value=''};
    bind('rbDemo',()=>{
      const seed=Date.now();
      const sample=(name,id,experience)=>new File(['姓名：'+name+'\n邮箱：demo.'+id+'.'+seed+'@example.org\n'+experience],name+'-'+id+'.txt',{type:'text/plain'});
      add([sample('方清',1,'负责渠道开发与经销商培训，跟进门店回款。'),sample('方清',1,'同一邮箱重复投递。'),sample('徐辰',2,'独立维护郑州片区门店，负责月度对账及促销执行。')]);
    });
    bind('rbDone',close);
    bind('rbCommit',async()=>{
      if(sending||parsing||!live())return;
      const queue=ready();
      if(!queue.length)return;
      sending=true;
      refresh();
      let last='';
      try{
        for(const r of queue){
          const plan=r.job===''?null:plans[Number(r.job)];
          const payload={action:'apply',name:r.name.trim(),email:r.email.trim().toLowerCase(),resume:r.resume.trim(),source:r.source.trim(),resumeOriginal:r.text.trim()};
          if(plan)Object.assign(payload,{planId:plan.id,role:plan.role,department:plan.department,requestRef:plan.requestRef});
          try{
            const state=await saveOriginal(r.originalFile,{action:'apply',candidate:payload});
            flowState=state;
            r.id=last=state.result.id;
            r.el.open=false;
            refresh();
          }catch(e){
            r.failure=e.message==='Failed to fetch'?'连接中断，请刷新名单核实':e.message;
            r.el.open=true;
            if(e.message==='Failed to fetch')break;
          }
        }
      }finally{
        sending=false;
        refresh();
        if(last){
          chosen.hiring=last;query='';tab='all';
          paint();
        }
      }
      if(!rows.some(r=>!r.id&&(r.selected||r.error))){
        close();toast('已登记 '+rows.filter(r=>r.id).length+' 人，进入待初筛名单');
      }else report.textContent+='。未登记的条目可展开修改或跳过。';
    });
    refresh();
  }
  return {card,detail,open};
})();

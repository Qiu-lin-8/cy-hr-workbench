'use strict';

(()=>{
  const hr=()=>roleView.role==='hr';
  const amount=n=>n==null?'—':esc(n);
  const delta=n=>n==null?'待补依据':(Number(n)>0?'+':'')+amount(n);
  const notes=comments=>comments.map(c=>'<p class="bsNote"><b>'+esc(c.cell)+' · '+esc(c.label)+
    '</b>　批注摘录　'+esc(c.note)+'</p>').join('');

  function check(title,item){
    const diff=item.delta!=null&&item.delta!=='0.00';
    const rows=item.parts?.map(p=>'<li><span>'+esc(p.cell)+' · '+esc(p.label)+'</span><b>'+
      (p.amount==null?'未取得数值':amount(p.amount))+'</b></li>').join('');
    return '<section class="bsCheck"><b>'+title+' · '+esc(item.cell)+'</b>'+
      '<small>依据 '+esc(item.source)+'</small>'+
      (item.parts?'':'<small>考核工资 '+amount(item.base)+' × 得分 '+amount(item.score)+' ÷ 100'+
        (item.above100?'，按原分核算':'')+'</small>')+
      '<div class="bsFigures"><span>原表<b>'+amount(item.original)+'</b></span><span>'+
      (item.partial?'可见小计':'核算值')+'<b>'+amount(item.calculated)+'</b></span>'+
      '<span class="'+(diff?'bsWarn':'')+'">差额<b>'+delta(item.delta)+'</b></span></div>'+
      (item.partial&&item.calculated!=null?'<small class="bsWarn">'+
        (item.delta==='0.00'?'已列项与合计相符，仍需核实空缺项。':'仅对照已列数值，明细不完整。')+'</small>':'')+
      (rows?'<ul>'+rows+'</ul>':'')+'</section>';
  }

  function result(data){
    const stats=[['明细行',data.total],['待核行',data.pending],['差额项',data.differences],['超百分项',data.above100]];
    return '<h3 tabindex="-1">'+esc(data.sheet)+'</h3><div class="bsStats">'+stats.map(([k,n])=>
      '<span>'+k+'<b>'+esc(n)+'</b></span>').join('')+'</div>'+
      '<p>金额单位为元，核算值四舍五入至分。差额为原表减核算值。未填分项不补零，分项不全时只对照可见小计。得分按原值核算，不设 100 分上限。</p>'+
      (data.skipped.length?'<p>跳过合计行 '+data.skipped.map(esc).join('、')+'。</p>':'')+
      (data.headerComments.length?'<p class="bsWarn">表头存在批注，请核对列名和适用范围。</p>'+notes(data.headerComments):'')+
      '<div class="bsTools"><span>共 '+esc(data.comments)+' 条批注 · 差额待核实</span>'+
      (data.pending?'<button type="button" id="bonusFilter" aria-pressed="false">只看待核</button>':'')+
      (data.differences?'<button type="button" id="bonusDiff" aria-pressed="false">只看有差额</button>':'')+'</div>'+
      data.rows.map((row,i)=>{
        const pending=row.issues.length>0;
        return '<details class="bsRow" data-bonus-row="'+esc(row.row)+'" data-pending="'+pending+'" data-diff="'+(row.differences>0)+'" '+(i===0?'open':'')+'>'+
          '<summary><b>第 '+esc(row.row)+' 行 · '+esc(row.role||'岗位缺失')+'</b>　<span class="'+(pending?'bsWarn':'')+'">'+
          (pending?'待核':'本行数值相符')+'</span><small>'+esc(row.salary.cell)+' 工资差额 '+delta(row.salary.delta)+
          '　'+esc(row.incentive.cell)+' 激励差额 '+delta(row.incentive.delta)+(row.differences?'　差额 '+row.differences+' 项':'')+'</small></summary>'+
          (pending?'<ul class="bsIssues">'+row.issues.map(v=>'<li>'+esc(v)+'</li>').join('')+'</ul>':'')+
          notes(row.comments)+check('本月激励合计',row.incentive)+check('工资合计',row.salary)+
          row.wages.map(w=>check('考核应发',w)).join('')+
          (!row.wages.length?'<p>三组考核均未填写，本行未计入考核应发项。</p>':'')+'</details>';
      }).join('');
  }

  window.bonusImportButton=()=>hr()?btn('bonusImport','核对营销激励原表'):'';
  window.bindBonusImport=()=>{
    if(!hr()||!$('bonusImport'))return;
    $('bonusImport').onclick=()=>{
      if(!hr())return;
      dialog('营销激励原表核对','<section id="bonusPanel">'+
        '<p>仅限授权脱敏的 .xlsx 文件。按岗位和原表行核对，缺少工号和期间时无法关联个人。原值仅本窗口可见。核实月份后可另存待查行号，不挂个人档案，不发薪。</p>'+
        '<small>请保留「营销人员考核工资表」及两行表头。只读原值，公式不执行，有缓存时会提示复核。批注展示前 80 字。</small>'+
        '<div class="bsButtons">'+btn('bonusTemplate','下载虚构样表')+btn('bonusPick','选择 Excel 核对','primary')+
        '<input id="bonusFile" type="file" accept=".xlsx" hidden></div><p id="bonusError" role="alert"></p>'+
        '<section id="bonusResults" aria-live="polite"></section></section>');
      const modal=$('dialog'),panel=$('bonusPanel'),pick=$('bonusPick'),file=$('bonusFile');
      const error=$('bonusError'),out=$('bonusResults'),download=$('bonusTemplate');
      const controller=new AbortController();
      const active=()=>hr()&&modal.open&&panel.isConnected&&!controller.signal.aborted;
      modal.addEventListener('close',()=>{controller.abort();panel.remove()},{once:true});
      async function request(path,body){
        const response=await demoFetch('/bonus-'+path,{method:body?'POST':'GET',headers:{'X-HR-Demo':'1'},
          body,signal:controller.signal});
        if(!response.ok)throw Error((await response.json()).message||'暂时无法核对，请稍后重试');
        return body?response.json():response.blob();
      }
      download.onclick=async()=>{
        download.disabled=true;
        error.textContent='';
        try{
          const blob=await request('template');
          if(!active())return;
          const a=document.createElement('a');
          a.href=URL.createObjectURL(blob);
          a.download='营销激励核对_虚构样表.xlsx';
          a.click();
          setTimeout(()=>URL.revokeObjectURL(a.href),3000);
        }catch(e){if(active())error.textContent=e.message}
        finally{download.disabled=false}
      };
      pick.onclick=()=>file.click();
      file.onchange=async()=>{
        const f=file.files[0];
        file.value='';
        if(!f||!active())return;
        out.replaceChildren();
        error.textContent='';
        if(!f.size||f.size>2097152||!f.name.toLowerCase().endsWith('.xlsx')){
          error.textContent='请选择 2 MB 以内的非空 .xlsx 文件';
          return;
        }
        pick.disabled=true;
        pick.textContent='正在核对…';
        try{
          const data=await request('check',f);
          if(!active())return;
          out.innerHTML=result(data);
          if(data.ticket&&window.bindAuditRegister)bindAuditRegister(out,data,request,active);
          out.querySelector('h3').focus();
          const filters=[['bonusFilter','pending','只看待核'],['bonusDiff','diff','只看有差额']];
          for(const [id,key] of filters){
            if(!$(id))continue;
            $(id).onclick=()=>{
              const only=$(id).getAttribute('aria-pressed')!=='true';
              for(const [other,,label] of filters){
                const button=$(other);
                if(!button)continue;
                const on=other===id&&only;
                button.setAttribute('aria-pressed',String(on));
                button.textContent=on?'显示全部':label;
              }
              out.querySelectorAll('.bsRow').forEach(row=>row.hidden=only&&row.dataset[key]!=='true');
              if(only)out.querySelector('.bsRow:not([hidden])').open=true;
            };
          }
        }catch(e){if(active())error.textContent=e.message}
        finally{pick.disabled=false;pick.textContent='重新选择文件'}
      };
    };
  };
})();

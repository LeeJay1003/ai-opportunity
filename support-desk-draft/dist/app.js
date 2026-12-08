const $=s=>document.querySelector(s);
const embedded=Boolean($('#support-workbench'));
const integrated=embedded||location.pathname.startsWith('/support/');
const enc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const unitOrder=['武进区','新北区','天宁区','钟楼区','经开区','溧阳市','金坛区','战客中心'];
let units=[], grids=[], gridDirectory={}, current=null, authView='login';
const cats=['需求对接','解决方案','AI培训','产品演示','测试及部署','其他'];
const products=['灵犀·晓伴政企版','AIGC平台','知识库／智能体','待确认／请协助选型','其他'];
const stages=['待调度','待补充','待接单','待改期','已安排','已完成','无法安排'];
const dateFmt=new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',dateStyle:'medium',timeStyle:'short'});
const dateText=v=>dateFmt.format(new Date(v));
const localTime=v=>v?.replace('T',' ')||'待确认';
let state={people:[],tickets:[],accounts:[]},ticketsLoaded=false,accountsLoaded=false;
const roleLabel={admin:'市公司管理员',requester:'需求方'};
const allowed={admin:['dispatch','apply','mine','people','accounts'],requester:['apply','mine']};
async function api(path, data){
  const headers=embedded?{'X-Desk-Platform':'1'}:{};
  const init=data===undefined?{headers}:{method:'POST',headers:{...headers,'Content-Type':'application/json','X-Desk-Request':'1'},body:JSON.stringify(data)};
  const r=await fetch((embedded?'/support/api/':'api/')+path,init);
  const v=await r.json().catch(()=>({error:'工作台服务暂不可用'}));
  if(!r.ok)throw Object.assign(Error(v.error||'操作未成功'),{status:r.status});return v;
}
async function refresh(){
  [state.people,state.tickets]=await Promise.all([api('people'),api('tickets')]);
  ticketsLoaded=true;
  if(current.role==='admin'&&location.hash==='#accounts'){state.accounts=await api('accounts');accountsLoaded=true;}
}
let timer, filterOrg='', filterGrid='', filterCat='', filterStage='', selected='', editPerson='';
function toast(s){$('#toast').textContent=s;clearTimeout(timer);timer=setTimeout(()=>$('#toast').textContent='',4500)}
function opts(items, selected=''){return items.map(i=>{const [v,t]=Array.isArray(i)?i:[i,i];return '<option value="'+enc(v)+'"'+(v===selected?' selected':'')+'>'+enc(t)+'</option>'}).join('')}
const label=(title,field,wide=false)=>'<label class="field'+(wide?' wide':'')+'"><span>'+title+(/\srequired(?:\s|>)/.test(field)?' <b class="req" aria-hidden="true">*</b>':'')+'</span>'+field+'</label>';
const inp=(n,ph='',type='text',required=true,v='')=>'<input name="'+n+'" type="'+type+'" placeholder="'+enc(ph)+'" value="'+enc(v)+'"'+(required?' required':'')+'>';
const sel=(n,items,ph='请选择',required=true,v='')=>'<select name="'+n+'"'+(required?' required':'')+'>'+opts([['',ph],...items],v)+'</select>';
const area=(n,ph='',required=true,v='')=>'<textarea name="'+n+'" placeholder="'+enc(ph)+'"'+(required?' required':'')+'>'+enc(v)+'</textarea>';
const hero=(tag,title,info)=>embedded?'<div class="page-head"><div><div class="eyebrow">'+tag+'</div><h1>'+title+'</h1><p>'+info+'</p></div></div>':'<section class="hero"><span class="over">'+tag+'</span><h1>'+title+'</h1><p>'+info+'</p></section>';
const person=id=>state.people.find(x=>x.id===id);
const personName=id=>person(id)?.name||'未指定';
const stateName=s=>s==='待接单'?'待重新安排':s;
const status=t=>'<span class="state" data-status="'+enc(t.status)+'">'+enc(stateName(t.status))+'</span>';
async function action(t,d){
  try{await api('tickets/'+encodeURIComponent(t.id)+'/action',{...d,revision:t.revision});await refresh();render();toast('已保存。')}
  catch(e){toast(e.message)}
}
const getTicket=()=>state.tickets.find(t=>t.id===selected);
function apply(){
  return hero('SUPPORT REQUEST','提交支撑需求','填写客户需求和预计时间，由市公司统一安排。')+
  '<form class="desk-application" id="apply-form"><section class="panel"><div class="panel-head"><h2>客户与支撑安排</h2><span>带 * 为必填</span></div><div class="desk-region fields">'+
  label('区县 / 中心',sel('org',units,'请选择区县 / 中心',true,current.org))+label('所属网格',sel('grid',gridDirectory[current.org]||[],'请选择所属网格',true,current.grid))+
  '<p class="wide section-sub" id="grid-hint">网格选项随区县联动，与商机台账使用同一目录。</p></div><div class="fields">'+
  label('客户单位',inp('client','请输入完整单位名称'))+label('支撑类别',sel('cat',cats))+
  '<fieldset class="wide"><legend>支撑产品 <b class="req">*</b>（至少选一项或自行填写）</legend>'+products.map(p=>'<label class="choice"><input type="checkbox" name="products" value="'+enc(p)+'">'+enc(p)+'</label>').join('')+label('自填支撑产品',inp('customProduct','可填写未列出的产品，多个用顿号分隔','text',false))+'</fieldset>'+
  label('预计开始时间',inp('time','','datetime-local'))+label('预计结束时间',inp('end','','datetime-local'))+
  label('时间是否可调整',sel('flex',['时间已定','可协调']))+label('支撑方式',sel('mode',['现场','线上']))+
  '<div class="wide" id="where-field" hidden>'+label('现场详细地址 <b class="req">*</b>',inp('location','请填写地址、楼栋和会议室','text',false))+'</div>'+
  label('客户参加人员',inp('people','例：信息中心负责人 1 人，业务科室 3 人'),true)+
  label('详细需求',area('detail','写明客户背景和待解决的问题'),true)+label('希望达成的结果',area('goal','例：完成实操培训，明确试点范围'),true)+'</div></section>'+
  '<section class="panel"><h2>需求方联系方式</h2><div class="fields">'+label('申请人姓名','<input required readonly value="'+enc(current.name)+'">')+label('申请人联系电话',inp('contact_phone','供支撑人员联系','tel',true,current.phone))+
  label('紧急程度','<select name="priority">'+opts(['普通','加急'])+'</select>')+
  label('期望支撑人员（选填）',sel('preferred',[],'不指定，由市公司安排',false)+'<small id="preference-note">以最终安排为准。</small>')+
  '<div class="wide" id="urgent-field" hidden>'+label('加急原因 <b class="req">*</b>',inp('urgentReason','例：客户会议时间已经确定','text',false))+'</div>'+
  label('背景材料及现场条件（选填）',area('notes','投屏、网络、内网环境或其他说明',false),true)+
  label('背景附件名称（选填）',inp('attachment','先登记文件名，文件请经内部渠道提供','text',false),true)+
  '</div><div class="actions"><button class="btn primary">提交工单</button><span class="section-sub">提交后可在「我的工单」查看安排。</span></div></section></form>';
}
const detailFields=t=>[['区县 / 网格',t.org+' / '+t.grid],['支撑类别',t.cat],['支撑产品',t.products.join('、')],['期望时间',localTime(t.time)+' 至 '+localTime(t.end)],['方式 / 地点',t.mode+' / '+(t.location||'待确认')],['是否可协调',t.flex],['客户参加人员',t.people],['申请人',t.requester+' / '+t.phone],['详细需求',t.detail],['期望结果',t.goal],['紧急程度',t.priority+(t.urgentReason?' · '+t.urgentReason:'')],['期望支撑人员',personName(t.preferred)],['现场条件',t.notes||'未填写'],['附件名称',t.attachment||'无'],['提交时间',dateText(t.created)]];
const dl=entries=>'<dl class="details">'+entries.map(([h,v])=>'<div><dt>'+enc(h)+'</dt><dd>'+enc(v)+'</dd></div>').join('')+'</dl>';
function handling(t,view){
  const a=t.assignment;
  let markup='';
  if(view==='dispatch'&&t.status!=='已完成'){
    const active=state.people.filter(p=>p.active);
    markup+='<form id="dispatch-form" class="rule"><h3>统一派单</h3><div class="fields">'+
    label('处理方式','<select name="action">'+opts([['assign','派单 / 改派'],['supplement','退回补充'],['unavailable','无法安排']])+'</select>')+
    label('实际支撑人',sel('person',active.map(p=>[p.id,p.name+' · '+p.team]),'请选择人员',false,a?.person||t.preferred))+
    label('拟确认开始时间',inp('time','','datetime-local',false,a?.time||t.time))+label('拟确认结束时间',inp('end','','datetime-local',false,a?.end||t.end))+
    label('方式',sel('mode',['现场','线上'],'请选择方式',false,a?.mode||t.mode))+label('地址 / 会议链接',inp('location','','text',false,a?.location||t.location||''))+
    label('本次支撑安排',area('arrangement','说明现场要做什么',false,a?.arrangement),true)+label('申请人需提前准备',area('prep','例：提前准备脱敏样例',false,a?.prep),true)+
    label('备注 / 变更原因',area('reason','退回或无法安排时必填；调整时间或方式时必填',false),true)+'</div><div class="actions"><button class="btn primary">保存调度</button>'+
    '</div><p class="section-sub">保存派单后即标记为已安排，由管理员线下通知支撑人员。</p></form>';
  }
  if(view==='dispatch'&&['已安排','待接单','已完成'].includes(t.status)){
    const c=t.completion||{};
    markup+='<form class="rule" id="complete-form"><h3>记录拜访反馈</h3><div class="fields">'+
      label('实际拜访日期',inp('visit_date','','date',true,c.visit_date))+label('实际参加人员（选填）',inp('attendees','填写参加人员或部门','text',false,c.attendees))+
      label('拜访内容与实际结果',area('result','记录现场沟通、客户反馈和达成事项',true,c.result),true)+
      label('下一步事项（可填无）',inp('next','','text',true,c.next||'无'))+label('下一步责任人（可填无）',inp('owner','','text',true,c.owner||'无'))+
      label('预计完成日期（有后续时必填）',inp('due','','date',false,c.due))+label('成果文件名称（选填）',inp('attachment','仅登记文件名','text',false,c.attachment))+
      '</div><div class="actions"><button class="btn primary">保存拜访记录</button></div></form>';
  }
  if(view==='mine'&&t.status==='待补充'){
    return '<form class="rule" id="supplement-form"><h3>补充后重新提交</h3>'+label('补充说明',area('extra','按支撑中心反馈补充信息'))+'<div class="actions"><button class="btn primary">重新提交</button></div></form>';
  }
  return markup;
}
function ticketDetail(t,view){
  const a=t.assignment;
  const confirmed=['已安排','已完成'].includes(t.status);
  return '<section class="panel" id="ticket-detail"><h2>'+enc(t.client)+' <small>'+enc(t.id)+'</small></h2>'+status(t)+dl(detailFields(t))+
    (t.feedback?'<p class="rule"><b>最新处理说明：</b> '+enc(t.feedback)+'</p>':'')+
    (a&&(view!=='mine'||confirmed)?'<div class="rule"><h3>'+(confirmed?'已确认安排':'拟安排')+'</h3>'+dl([['支撑人',a.name],['部门 / 团队',a.team],...(confirmed||view!=='mine'?[['联系电话',a.phone]]:[]),['支撑时间',localTime(a.time)+' 至 '+localTime(a.end)],['方式及地点',a.mode+' / '+a.location],['支撑内容',a.arrangement],['提前准备',a.prep||'无']])+'</div>':'')+
    (t.completion?'<div class="rule"><h3>拜访反馈</h3>'+dl([['实际拜访日期',t.completion.visit_date||'—'],['实际参加人员',t.completion.attendees||'—'],['拜访内容与实际结果',t.completion.result],['下一步',t.completion.next],['责任人',t.completion.owner],['预计完成',t.completion.due||'无'],['成果附件',t.completion.attachment||'无']])+'</div>':'')+
    handling(t,view)+'<div class="rule"><h3>操作记录</h3><ol class="log">'+t.history.map(e=>'<li>'+enc(dateText(e.at))+' · '+enc(e.text)+'</li>').join('')+'</ol></div></section>';
}
function lists(view){
  const heading={mine:['我的工单','查看自己提交的需求、处理进度和支撑安排。'],dispatch:['后台调度','由市公司管理员统一派单，拜访后在工单中记录结果。']}[view];
  let items=view==='mine'?state.tickets.filter(t=>t.is_mine):[...state.tickets];
  if(view==='dispatch')items=items.filter(t=>(!filterOrg||filterOrg===t.org)&&(!filterGrid||filterGrid===t.grid)&&(!filterCat||filterCat===t.cat)&&(!filterStage||filterStage===t.status)).sort((a,b)=>stages.indexOf(a.status)-stages.indexOf(b.status)||a.time.localeCompare(b.time));
  else items.reverse();
  const tools=view==='dispatch'?'<div class="queues">'+['待调度','待补充','已安排','已完成'].map(k=>'<div class="queue"><small>'+k+'</small><b>'+state.tickets.filter(t=>t.status===k).length+'</b></div>').join('')+'</div><div class="toolbar filters">'+
    sel('filterOrg',units,'全部区县',false,filterOrg)+sel('filterGrid',filterOrg?gridDirectory[filterOrg]:grids,'全部网格',false,filterGrid)+sel('filterCat',cats,'全部类别',false,filterCat)+sel('filterStage',stages.map(s=>[s,stateName(s)]),'全部状态',false,filterStage)+'</div>':'';
  const t=items.find(x=>x.id===selected);
  return hero('协同工单',...heading)+tools+'<section class="panel"><div class="panel-head"><h2>工单列表</h2><span>共 '+items.length+' 条</span></div>'+
    (items.length?'<div class="table-wrap"><table class="desk-ledger"><thead><tr><th>客户单位 / 工单编号</th><th>区县 / 网格</th><th>支撑类别</th><th>预计开始</th><th>状态</th><th>操作</th></tr></thead><tbody>'+
      items.map(i=>'<tr><td><strong>'+enc(i.client)+'</strong><small>'+enc(i.id)+'</small></td><td>'+enc(i.org)+'<small>'+enc(i.grid)+'</small></td><td>'+enc(i.cat)+'</td><td>'+enc(localTime(i.time))+'</td><td>'+status(i)+'</td><td><button class="btn small open-ticket" data-id="'+enc(i.id)+'">查看工单</button></td></tr>').join('')+
      '</tbody></table></div>':'<p class="empty">暂无符合条件的工单。</p>')+
    '</section>'+(t?ticketDetail(t,view):'');
}
function directory(){
  const p=person(editPerson);
  return hero('支撑资源','支撑人员库','由调度管理员维护。停用不会删除历史派单记录。')+'<div class="layout"><section class="panel"><h2>支撑人员</h2>'+
  state.people.map(x=>'<article class="ticket"><div><b>'+enc(x.name)+'</b> <span class="state">'+(x.active?'可安排':'暂不可安排')+'</span><small>'+enc(x.team+' · '+x.skills.join('、'))+'</small><small>'+enc(x.products.join('、')+' · '+x.bio)+'</small></div><button class="btn edit-person" data-id="'+enc(x.id)+'">编辑</button></article>').join('')+
  '</section><form class="panel" id="person-form"><h2>'+(p?'编辑资料':'录入支撑人员')+'</h2><p class="section-sub">人员只用于安排和记录，不需要账号。</p><div class="fields">'+
  label('姓名',inp('name','','text',true,p?.name),true)+label('部门 / 团队',inp('team','','text',true,p?.team),true)+label('联系电话',inp('phone','','tel',true,p?.phone),true)+
  '<fieldset class="wide"><legend>支撑类别</legend>'+cats.map(k=>'<label class="choice"><input type="checkbox" name="skills" value="'+enc(k)+'"'+(p?.skills.includes(k)?' checked':'')+'>'+enc(k)+'</label>').join('')+'</fieldset>'+
  '<fieldset class="wide"><legend>擅长产品</legend>'+products.map(k=>'<label class="choice"><input type="checkbox" name="products" value="'+enc(k)+'"'+(p?.products.includes(k)?' checked':'')+'>'+enc(k)+'</label>').join('')+'</fieldset>'+
  label('擅长方向（选填）',area('bio','简要说明',false,p?.bio),true)+
  '<label class="choice wide"><input type="checkbox" name="active" '+(!p||p.active?'checked':'')+'>可安排支撑</label></div><div class="actions"><button class="btn primary">保存人员</button>'+(p?'<button class="btn" type="button" id="person-new">录入其他人员</button>':'')+'</div></form></div>';
}
function formData(form){const f=new FormData(form);return [f,Object.fromEntries([...f].filter(([,v])=>typeof v==='string').map(([k,v])=>[k,v.trim()]))]}
function bindApply(){
  const form=$('#apply-form');
  const el=n=>form.elements.namedItem(n);
  const updateGrid=preserve=>{
    const org=el('org').value, items=gridDirectory[org]||[];
    const chosen=preserve&&items.includes(el('grid').value)?el('grid').value:'';
    el('grid').innerHTML=opts([['',!org?'请先选择区县 / 中心':items.length?'请选择所属网格':'暂无可用网格'],...items],chosen);
    el('grid').disabled=!items.length;
    $('#grid-hint').textContent=org&&items.length?org+' · '+items.length+' 个可选网格，与商机台账同步':'先选区县或中心，再选择对应网格。';
  };
  el('org').onchange=()=>updateGrid(false);updateGrid(true);
  const toggle=(control,field,id,show)=>{el(control).onchange=()=>{const yes=el(control).value===show;$(id).hidden=!yes;el(field).required=yes;}};
  toggle('mode','location','#where-field','现场');toggle('priority','urgentReason','#urgent-field','加急');
  const preferred=()=>{
    const data=new FormData(form);const previous=el('preferred').value;
    const matched=p=>p.skills.includes(el('cat').value)&&p.products.some(k=>data.getAll('products').includes(k));
    const list=state.people.filter(p=>p.active).sort((a,b)=>Number(matched(b))-Number(matched(a)));
    el('preferred').innerHTML=opts([['','不指定，由支撑中心安排'],...list.map(p=>[p.id,(matched(p)?'匹配 · ':'')+p.name+' · '+p.team])],previous);
    const p=person(el('preferred').value);
    $('#preference-note').textContent=p?[...p.skills,...(p.bio?[p.bio]:[])].join(' · ')+'；以最终安排为准。':'以最终安排为准。';
  };
  form.addEventListener('change',preferred);preferred();
  form.onsubmit=async e=>{
    e.preventDefault();const [f,t]=formData(form);t.products=f.getAll('products');
    t.products.push(...t.customProduct.split(/[、，,]/).map(x=>x.trim()).filter(Boolean));
    if(!t.products.length)return toast('请至少选择一项支撑产品，或填写产品名称。');
    if(['client','people','detail','goal'].some(k=>!t[k])||(t.mode==='现场'&&!t.location)||(t.priority==='加急'&&!t.urgentReason))return toast('请检查必填信息，不能只填写空格。');
    if(t.end<=t.time)return toast('结束时间须晚于开始时间。');
    const submit=form.querySelector('button[type=submit],button');submit.disabled=true;
    try{const {id}=await api('tickets',t);await refresh();selected=id;location.hash='mine';toast('已提交 '+id);}
    catch(err){toast(err.message)}finally{submit.disabled=false}
  };
}
function bindDetail(view){
  const t=getTicket();if(!t)return;
  const dispatch=$('#dispatch-form');
  if(dispatch)dispatch.onsubmit=e=>{
    e.preventDefault();const [,d]=formData(dispatch);
    if(d.action!=='assign'){
      if(!d.reason)return toast('请填写处理原因。');
      return action(t,d);
    }
    const p=person(d.person);
    if(!p?.active||!d.time||!d.end||!d.mode||!d.location||!d.arrangement)return toast('请填完整支撑人、时间、方式、地点和支撑安排。');
    if(d.end<=d.time)return toast('结束时间须晚于开始时间。');
    if((d.time!==t.time||d.end!==t.end||d.mode!==t.mode)&&!d.reason)return toast('时间或方式变更时，请注明原因。');
    const calendar=state.tickets.some(x=>x!==t&&x.assignment?.person===p.id&&['待接单','已安排'].includes(x.status)&&d.time<x.assignment.end&&d.end>x.assignment.time);
    if(calendar&&!window.confirm('该支撑人已有时间重叠的工单，仍要安排吗？'))return;
    action(t,d);
  };
  const complete=$('#complete-form');
  if(complete)complete.onsubmit=e=>{
    e.preventDefault();const [f,d]=formData(complete);if(!d.result||!d.owner||!d.next||(d.next!=='无'&&(!d.due||d.owner==='无')))return toast('请填写支撑结果；有后续时需填写责任人和完成日期。');
    action(t,{...d,action:'complete'});
  };
  const supplement=$('#supplement-form');
  if(supplement)supplement.onsubmit=e=>{e.preventDefault();const [,d]=formData(supplement);if(!d.extra)return toast('请填写补充说明。');action(t,{...d,action:'respond'});};
}
function bindPeople(){
  document.querySelectorAll('.edit-person').forEach(b=>b.onclick=()=>{editPerson=b.dataset.id;render()});
  if($('#person-new'))$('#person-new').onclick=()=>{editPerson='';render()};
  const form=$('#person-form');
  if(!form)return;
  form.onsubmit=async e=>{e.preventDefault();const [f,p]=formData(form);
    p.skills=f.getAll('skills');p.products=f.getAll('products');p.active=f.has('active');
    if(!p.name||!p.team||!p.phone||!p.skills.length||!p.products.length)return toast('请填写人员信息，并选择支撑类别和擅长产品。');
    try{await api('people/'+(editPerson||'new'),p);editPerson='';await refresh();render();toast('人员资料已保存。')}catch(err){toast(err.message)}
  };
}
function regionFields(){
  return label('区县 / 中心',sel('org',units))+label('网格（选填）',sel('grid',[],'区县级账号可不选',false));
}
function accountFields(withRole){
  return (withRole?label('账号角色',sel('role',[['support','支撑人员'],['admin','总管理员']])):'')+
    regionFields()+label('账号',inp('username','英文字母、数字、点、横线或下划线'))+
    label(withRole?'临时密码':'密码',inp('password','至少 10 位字符','password'))+
    label('姓名',inp('name'))+label('电话',inp('phone','','tel'))+
    (withRole?label('所属部门 / 团队 <b class="req">*</b>',inp('team','支撑人员必填','text',false),true):'');
}
function bindRegion(form){
  const o=form.elements.org, g=form.elements.grid;
  if(o&&g)o.onchange=()=>{g.innerHTML=opts([['','区县级账号可不选'],...(gridDirectory[o.value]||[])]);};
}
function auth(){
  const change=current?.must_change||authView==='password';
  const register=authView==='register'&&!change;
  const title=change?'修改密码':register?'注册需求方账号':'账号登录';
  $('#view').innerHTML='<div class="signin-layout">'+hero('政企客户部','政企AI支撑协同工作台','提交支撑需求、确认支撑安排、跟进处理结果。')+
    '<form class="panel signin" id="auth-form"><h2>'+title+'</h2><p class="section-sub">'+
    (change?'修改成功后，请用新密码重新登录。':register?'此入口仅注册需求方账号。':'请使用需求方账号登录；市公司管理员请从商机平台进入。')+
    '</p><div class="fields">'+(change?label('当前密码',inp('current','','password'),true)+label('新密码',inp('password','至少 10 位字符','password'),true):
      register?accountFields(false):label('账号',inp('username','','text'),true)+label('密码',inp('password','','password'),true))+
    '</div><div class="actions"><button class="btn primary">'+(change?'保存密码':register?'完成注册':'登录工作台')+'</button>'+
    (!change?'<button class="btn" type="button" id="toggle-auth">'+(register?'返回登录':'注册需求方账号')+'</button>':'')+
    (integrated&&!change?'<a class="btn" href="/login">使用商机平台账号</a>':'')+'</div></form></div>';
  const form=$('#auth-form');bindRegion(form);
  if($('#toggle-auth'))$('#toggle-auth').onclick=()=>{authView=register?'login':'register';render()};
  form.onsubmit=async e=>{
    e.preventDefault();const [,d]=formData(form);
    for(const key of ['password','current'])if(form.elements[key])d[key]=form.elements[key].value;
    try{
      if(change){await api('password',d); current=null; state={people:[],tickets:[],accounts:[]}; authView='login';render();toast('密码已修改，请重新登录。');}
      else if(register){await api('register',d);authView='login';render();$('#auth-form [name=username]').value=d.username;toast('注册成功，可以登录了。');}
      else{current=await api('login',d);authView='login';if(!current.must_change)await refresh();render();}
    }catch(err){toast(err.message)}
  };
}
function accountAdmin(){
  return hero('权限管理','账号管理','市公司管理员可重置自助注册的需求方密码；商机平台账号在原平台管理。')+
    '<section class="panel"><h2>账号列表</h2>'+state.accounts.map(a=>'<article class="ticket"><div><b>'+enc(a.name)+'</b> <span class="state">'+roleLabel[a.role]+'</span><small>'+enc(a.username+' · '+a.org+(a.grid?' · '+a.grid:''))+'</small></div>'+
      (a.linked?'<small>商机平台账号</small>':a.id===current.id?'': '<button class="btn reset-account" data-id="'+enc(a.id)+'">重置密码</button>')+'</article>').join('')+
    '</section>'+
    '<dialog id="reset-dialog"><form id="reset-form"><h2>重置密码</h2><p id="reset-for"></p>'+label('新临时密码',inp('password','至少 10 位字符','password'))+
    '<div class="actions"><button class="btn primary">确认重置</button><button class="btn" id="cancel-reset" type="button">取消</button></div></form></dialog>';
}
function bindAccounts(){
  const dialog=$('#reset-dialog'), reset=$('#reset-form');let id='';
  document.querySelectorAll('.reset-account').forEach(b=>b.onclick=()=>{id=b.dataset.id;reset.reset();$('#reset-for').textContent='重置 '+state.accounts.find(a=>a.id===id).username+' 的密码；旧登录会失效。';dialog.showModal();});
  $('#cancel-reset').onclick=()=>dialog.close();
  reset.onsubmit=async e=>{e.preventDefault();try{await api('accounts/'+id+'/reset',{password:reset.elements.password.value});dialog.close();await refresh();render();toast('密码已重置。');}catch(err){toast(err.message)}};
}
function render(){
  const access=current&&!current.must_change&&authView!=='password'?allowed[current.role]:[];
  const defaultView=embedded&&access.includes('apply')?'apply':access[0];
  const view=access.find(v=>'#'+v===location.hash)||defaultView;
  if(!embedded)document.body.classList.toggle('logged-out',!view);
  const topNav=$('#platform-nav');
  if(topNav)topNav.hidden=!(integrated&&current?.linked);
  document.querySelectorAll('[data-view]').forEach(a=>{
    a.hidden=!access.includes(a.dataset.view);
    a.dataset.view===view?a.setAttribute('aria-current','page'):a.removeAttribute('aria-current');
  });
  if($('#session-actions'))$('#session-actions').innerHTML=current?'<span class="pill">'+enc(current.name)+' · '+roleLabel[current.role]+'</span>'+
    (current.must_change||current.linked?'':'<button class="btn" type="button" id="change-password">修改密码</button>')+
    '<button class="btn" type="button" id="logout">退出</button>':'';
  if($('#change-password'))$('#change-password').onclick=()=>{authView=authView==='password'?'login':'password';render()};
  if($('#logout'))$('#logout').onclick=async()=>{try{await api('logout',{});current=null;state={people:[],tickets:[],accounts:[]};authView='login';selected='';render()}catch(err){toast(err.message)}};
  if(!view){
    if(embedded){$('#view').innerHTML='<p class="empty">请重新登录商机平台。 <a href="/login">前往登录</a></p>';return;}
    return auth();
  }
  if((view==='mine'&&!ticketsLoaded)||(view==='accounts'&&!accountsLoaded)){
    $('#view').innerHTML='<p class="empty">正在加载…</p>';
    api(view==='mine'?'tickets':'accounts').then(rows=>{
      if(view==='mine'){state.tickets=rows;ticketsLoaded=true;}else{state.accounts=rows;accountsLoaded=true;}
      render();
    }).catch(err=>{$('#view').textContent=err.message;});
    return;
  }
  $('#view').innerHTML=view==='apply'?apply():view==='people'?directory():view==='accounts'?accountAdmin():lists(view);
  if(view==='apply')return bindApply();
  if(view==='people')return bindPeople();
  if(view==='accounts')return bindAccounts();
  document.querySelectorAll('.open-ticket').forEach(b=>b.onclick=()=>{selected=b.dataset.id;render();$('#ticket-detail')?.scrollIntoView({block:'start'});});
  for(const [name,set] of Object.entries({filterOrg:v=>{filterOrg=v;filterGrid=''},filterGrid:v=>filterGrid=v,filterCat:v=>filterCat=v,filterStage:v=>filterStage=v})){
    const input=$('select[name="'+name+'"]');if(input)input.onchange=()=>{set(input.value);render();};
  }
  bindDetail(view);
}
async function start(){
  if(integrated&&$('#main-breadcrumb'))$('#main-breadcrumb').innerHTML='<a href="/">AI商机管理平台</a> / 支撑协同';
  const pre=new URL(location.href).searchParams.get('ticket');if(pre)selected=pre;
  try{
    const init=await api('bootstrap?view='+encodeURIComponent(location.hash.slice(1)));
    gridDirectory=init.directory;
    units=[...unitOrder.filter(x=>x in gridDirectory),...Object.keys(gridDirectory).filter(x=>!unitOrder.includes(x))];
    grids=Object.values(gridDirectory).flat();
    current=init.current;
    state={people:init.people,tickets:init.tickets,accounts:init.accounts};
    ticketsLoaded=init.tickets_loaded;accountsLoaded=current?.role==='admin'&&location.hash==='#accounts';
    render();
  }catch(err){$('#view').textContent='暂时无法连接工作台：'+err.message;}
}
window.addEventListener('hashchange',render);start();

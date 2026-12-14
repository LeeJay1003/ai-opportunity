// Copy into the existing website after connecting its authenticated ticket endpoint.
// Add the website's own CSRF header to the first request if its API requires one.
// The "钉钉DingTalk" menu should call activateDingTalkModule() from embed-panel.html.
async function openSettlementModule({iframe=null,basePath='/settlement/',ticketEndpoint='/api/settlement-ticket',ticketHeaders={}}={}){
  if(iframe && iframe.tagName!=='IFRAME')throw new Error('请提供结算栏目内的 iframe 元素');
  if(!/^\/(?:[a-zA-Z0-9_-]+\/)*$/.test(basePath))throw new Error('模块路径必须是以 / 结尾的本站路径');
  if(typeof ticketEndpoint!=='string'||!ticketEndpoint.startsWith('/')||ticketEndpoint.startsWith('//')||ticketEndpoint.includes('\\'))throw new Error('凭证接口必须使用本站路径');
  const login=await fetch(ticketEndpoint,{method:'POST',credentials:'same-origin',cache:'no-store',headers:{...ticketHeaders,'Content-Type':'application/json'},body:'{}'});
  if(!login.ok)throw new Error('请先登录网站，或联系维护方检查登录接入');
  const {ticket}=await login.json();
  if(typeof ticket!=='string'||!ticket)throw new Error('网站未返回有效的结算模块登录凭证');
  const exchange=await fetch(basePath+'api/sso/exchange',{method:'POST',credentials:'same-origin',cache:'no-store',headers:{'Content-Type':'application/json','X-Requested-With':'SettlementModule'},body:JSON.stringify({ticket})});
  if(!exchange.ok)throw new Error('结算模块登录失败，请重新进入');
  if(iframe){
    iframe.src=basePath+'?embed=1';
    iframe.hidden=false;
    return iframe.src;
  }
  window.location.assign(basePath);
  return basePath;
}

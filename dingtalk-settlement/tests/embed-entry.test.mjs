import {readFile} from 'node:fs/promises';
import vm from 'node:vm';
import {test} from 'node:test';
import assert from 'node:assert/strict';
const source=await readFile(new URL('../examples/website-entry.js',import.meta.url),'utf8');

test('嵌入入口先完成网站凭证交换再加载 iframe，保留主网站页面',async()=>{
 const calls=[],navigations=[],frame={tagName:'IFRAME',src:'about:blank',hidden:true};
 let finishExchange;
 const context=vm.createContext({window:{location:{assign:url=>navigations.push(url)}},fetch:async(url,options)=>{
  calls.push({url,options});
  if(url==='/api/settlement-ticket')return {ok:true,json:async()=>({ticket:'fixture-ticket'})};
  assert.equal(frame.src,'about:blank');
  return new Promise(resolve=>{finishExchange=()=>resolve({ok:true});});
 }});
 vm.runInContext(source,context);
 const pending=context.openSettlementModule({iframe:frame});
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(frame.src,'about:blank');assert.equal(frame.hidden,true);
 finishExchange();await pending;
 assert.equal(frame.src,'/settlement/?embed=1');assert.equal(frame.hidden,false);assert.deepEqual(navigations,[]);
 assert.equal(calls[1].options.credentials,'same-origin');
 assert.equal(calls[1].options.headers['X-Requested-With'],'SettlementModule');
 assert.deepEqual(JSON.parse(calls[1].options.body),{ticket:'fixture-ticket'});
});

test('网站未登录或凭证交换失败时，不加载结算 iframe',async()=>{
 for(const failAt of [0,1]){
  let request=0;const frame={tagName:'IFRAME',src:'about:blank',hidden:true};
  const context=vm.createContext({window:{location:{assign:()=>assert.fail('Unexpected redirect')}},fetch:async()=>({ok:request++!==failAt,json:async()=>({ticket:'fixture-ticket'})})});
  vm.runInContext(source,context);await assert.rejects(context.openSettlementModule({iframe:frame}));
  assert.equal(frame.src,'about:blank');assert.equal(frame.hidden,true);
 }
});

test('网站可配置嵌入路径和签票接口，沿用原网站CSRF请求头',async()=>{
 const calls=[],frame={tagName:'IFRAME',src:'about:blank',hidden:true};
 const context=vm.createContext({window:{location:{assign:()=>assert.fail('Unexpected redirect')}},fetch:async(url,options)=>{calls.push({url,options});return {ok:true,json:async()=>({ticket:'custom-ticket'})};}});
 vm.runInContext(source,context);
 await context.openSettlementModule({iframe:frame,basePath:'/modules/dingtalk/',ticketEndpoint:'/website/settlement-ticket',ticketHeaders:{'X-Website-CSRF':'existing-session-token'}});
 assert.equal(calls[0].url,'/website/settlement-ticket');
 assert.equal(calls[0].options.headers['X-Website-CSRF'],'existing-session-token');
 assert.equal(calls[1].url,'/modules/dingtalk/api/sso/exchange');
 assert.equal(frame.src,'/modules/dingtalk/?embed=1');assert.equal(frame.hidden,false);
});

test('错误路径在请求前拒绝，不向外部站点发送签票请求',async()=>{
 const context=vm.createContext({window:{location:{}},fetch:()=>assert.fail('Unexpected request')});vm.runInContext(source,context);
 for(const options of [{basePath:'https://other.example/'},{basePath:'/missing-trailing-slash'},{ticketEndpoint:'//other.example/ticket'},{ticketEndpoint:'/\\other.example/ticket'}]){
  await assert.rejects(context.openSettlementModule(options));
 }
});

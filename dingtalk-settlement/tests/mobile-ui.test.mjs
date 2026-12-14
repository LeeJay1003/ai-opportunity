import fs from 'node:fs/promises';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import {test} from 'node:test';
// DOM simulation validates shared desktop/card markup and actual event wiring, not browser layout.
test('手机卡片保留全部字段与操作，表单滚动重置，嵌入与四页联动',async()=>{
const html=await fs.readFile(new URL('../public/index.html',import.meta.url),'utf8');
const seed=JSON.parse(await fs.readFile(new URL('../demo-seed.json',import.meta.url),'utf8'));
const nodes=new Map(),navs=[],calls=[];let authenticated=false,poll;
let state={...seed.settings,settingsRevision:1,records:seed.records.map((r,i)=>({...r,id:'DEMO-'+i,revision:1}))};
class Element{
 constructor(id=''){this._id=id;this.value='';this.hidden=false;this.disabled=false;this.style={};this.dataset={};this.events={};this.classList={toggle:(name,v)=>{this.active=v;}};this._html='';if(id)nodes.set(id,this);}
 set id(v){this._id=v;nodes.set(v,this);}get id(){return this._id;}
 set innerHTML(value){this._html=value;for(const match of value.matchAll(/<[^>]+\bid="([^"]+)"[^>]*>/g)){const el=new Element(match[1]);el.value=match[0].match(/\bvalue="([^"]*)"/)?.[1]||'';el.disabled=/\sdisabled(?:\s|>)/.test(match[0]);}}
 get innerHTML(){return this._html;}
 addEventListener(name,fn){this.events[name]=fn;}
 focus(){}append(child){nodes.set(child.id,child);}querySelectorAll(){return [];}
}
const app=new Element('app'),body=new Element('body');
for(const name of ['overview','exceptions','statistics','grids']){const nav=new Element('nav-'+name);nav.dataset.nav=name;navs.push(nav);}
for(const id of ['main','modal','modalTitle','modalBody','modalFooter','closeModal','toast','fileInput','accountButton','modeLabel','todayLabel','breadcrumb','navCount'])new Element(id);
nodes.get('modal').hidden=true;nodes.get('toast').hidden=true;
const dialog=new Element('dialog');
const document={documentElement:new Element('documentRoot'),body,activeElement:body,createElement:()=>new Element(),addEventListener:()=>{},querySelector:s=>s==='.app'?app:s==='#modal .dialog'?dialog:s.startsWith('#')?nodes.get(s.slice(1))||null:null,querySelectorAll:s=>s==='[data-nav]'?navs:[]};
const fetch=async(url,options)=>{
 const path=new URL(url).pathname.split('/api/')[1];calls.push({path,options});
 let result,status=200;
 if(path==='session'){if(authenticated)result={user:{id:'qa',name:'演示管理员',role:'admin',csrf:'test-csrf'},demo:true};else{status=401;result={error:'未登录'};}}
 else if(path==='health')result={ok:true,demo:true};
 else if(path==='demo-session'){authenticated=true;result={ok:true};}
 else if(path==='state')result=state;
 else if(path==='commit'){const change=JSON.parse(options.body);state={...state,...(change.settings||{}),settingsRevision:state.settingsRevision+(change.settings?1:0),records:[...change.insert.map((r,i)=>({...r,id:'NEW-'+i,revision:1})),...state.records]};result=state;}
 else throw Error('Unexpected route '+path);
 return {ok:status===200,status,json:async()=>JSON.parse(JSON.stringify(result))};
};
class FormData{constructor(form){
 if(form?.id==='priceSettings')this.entries=[...nodes.get('main').innerHTML.matchAll(/<input type="number" name="([^"]+)" id="([^"]+)"/g)].map(m=>[m[1],nodes.get(m[2]).value]);
 else this.entries=['customer','manager','district','grid','product','quantity','unitPrice','amount','orderDate','notes'].map(k=>[k,nodes.get(k)?.value||'']);
 }[Symbol.iterator](){return this.entries[Symbol.iterator]();}}
const context=vm.createContext({document,window:{location:{href:'http://127.0.0.1:3010/?embed=1'}},fetch,FormData,URL,crypto:{randomUUID:()=> '11111111-2222-3333-4444-555555555555'},Intl,Date,Blob,TextEncoder,TextDecoder,Uint8Array,DataView,Response,DecompressionStream,setInterval:fn=>{poll=fn;return 0;},setTimeout:()=>0,clearTimeout:()=>{},console});
vm.runInContext(html.match(/<script>([\s\S]*?)<\/script>/)[1],context);
await new Promise(r=>setTimeout(r,20));assert.ok(nodes.get('enterDemo'));
nodes.get('demoRole').value='admin';await nodes.get('enterDemo').events.click();
assert.ok(nodes.get('main').innerHTML.includes('订购与结算台账'));
assert.equal(nodes.get('main').className,'main motion-enter');
const ledger=nodes.get('tableContent').innerHTML;
assert.ok(ledger.includes('class="ledger-table" role="table"'));
assert.equal((ledger.match(/data-label="/g)||[]).length,state.records.length*15);
for(const label of ['客户','区县','网格','客户经理','产品类型','数量','单价（元）','订购金额','订购','出账','计提','结算','登记时间','状态更新时间','操作'])assert.ok(ledger.includes(`data-label="${label}"`));
for(const action of ['update','edit','history'])assert.equal((ledger.match(new RegExp('data-'+action+'="','g'))||[]).length,state.records.length);
assert.equal(app.hidden,false);assert.equal(document.documentElement.active,true);assert.equal(nodes.get('accountButton').textContent,'模块管理');

navs.find(n=>n.dataset.nav==='grids').onclick();
assert.equal(nodes.get('main').className,'main motion-enter');
assert.ok(nodes.get('main').innerHTML.includes('id="addProduct"'));
assert.ok(!nodes.get('main').innerHTML.includes('DingTalk A1 初始默认 729 元；其他产品暂未定价。保存后'));
nodes.get('defaultPrice0').value='800';
nodes.get('addProduct').events.click();
nodes.get('newProductName').value='AI 智能键盘';nodes.get('newProductPrice').value='199.9';
await nodes.get('productAddForm').onsubmit({preventDefault(){}});
assert.equal(nodes.get('modal').hidden,true);
assert.equal(state.prices['AI 智能键盘'],199.9);assert.equal(state.prices['DingTalk A1'],800);
assert.ok(nodes.get('main').innerHTML.includes('AI 智能键盘'));
assert.equal(nodes.get('main').className,'main');
navs.find(n=>n.dataset.nav==='overview').onclick();
nodes.get('modalBody').scrollTop=500;dialog.scrollTop=500;nodes.get('newOrder').events.click();assert.equal(nodes.get('modalBody').scrollTop,0);assert.equal(dialog.scrollTop,0);
assert.ok(nodes.get('modalBody').innerHTML.includes('option value="AI 智能键盘"'));
nodes.get('product').value='AI 智能键盘';nodes.get('product').onchange({target:nodes.get('product')});
assert.equal(nodes.get('unitPrice').value,199.9);assert.equal(nodes.get('amount').value,199.9);
nodes.get('quantity').value='3';nodes.get('quantity').oninput({target:nodes.get('quantity')});assert.equal(nodes.get('amount').value,599.7);
nodes.get('amount').value='580';nodes.get('amount').oninput({target:nodes.get('amount')});
nodes.get('quantity').value='4';nodes.get('quantity').oninput({target:nodes.get('quantity')});assert.equal(nodes.get('amount').value,'580');
const district=Object.keys(state.grids)[0],grid=state.grids[district][0];
for(const [k,v]of Object.entries({customer:'DOM测试客户',manager:'DOM经理',district,grid}))nodes.get(k).value=v;
await nodes.get('orderForm').onsubmit({preventDefault(){},target:nodes.get('orderForm')});
assert.equal(nodes.get('modal').hidden,true);assert.equal(state.records.length,7);
assert.equal(state.records[0].product,'AI 智能键盘');assert.equal(state.records[0].amount,580);
navs.find(n=>n.dataset.nav==='statistics').onclick();
assert.ok(nodes.get('main').innerHTML.includes('横坐标为区县'));
assert.ok(nodes.get('main').innerHTML.includes('区县数据统计表'));assert.ok(nodes.get('main').innerHTML.includes('区县统计明细，可左右滑动'));assert.ok(nodes.get('main').innerHTML.includes('各区县业务进度图表，可左右滑动'));
assert.ok(nodes.get('main').innerHTML.includes('AI 智能键盘'));
nodes.get('statsProduct').onchange({target:{value:'AI 智能键盘'}});
assert.ok(nodes.get('main').innerHTML.includes('4<span>件</span>'));
assert.equal(nodes.get('main').className,'main');
await poll();
assert.equal(nodes.get('main').className,'main');
console.log('UI wiring passed: add product and draft price, registration option sync, automatic amount/manual override, save, vertical district chart and statistics table with custom product filtering. DOM simulation, not native browser acceptance.');

for(const page of ['overview','exceptions','statistics','grids']){navs.find(n=>n.dataset.nav===page).onclick();assert.equal(navs.find(n=>n.dataset.nav===page).active,true);assert.ok(nodes.get('main').innerHTML.length>100);}
console.log('Embedded mode root class, compact account menu and all four page switches passed.');

});

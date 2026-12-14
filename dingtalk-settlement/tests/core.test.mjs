import {readFile,writeFile,mkdir} from 'node:fs/promises';
import vm from 'node:vm';
import {test} from 'node:test';
import assert from 'node:assert/strict';
const html=await readFile(new URL('../public/index.html',import.meta.url),'utf8');
const source=html.match(/<script>([\s\S]*?)<\/script>/)[1];
const context=vm.createContext({URL,Intl,Date,Blob,TextEncoder,TextDecoder,Uint8Array,DataView,Response,DecompressionStream});
vm.runInContext(source,context);
const c=context.SettlementCore;
const plain=value=>JSON.parse(JSON.stringify(value));
const base={id:'T-01',customer:'测试客户',district:'示例区县甲',grid:'示例城东网格',manager:'测试经理',product:'DingTalk A1',quantity:2,amount:399,orderDate:'2026-11-05',billDate:'',accrualDate:'',settleDate:'',notes:'',unitPrice:''};
test('当前订购月即标红，未来月份不标红',()=>{
 assert.equal(c.stateOf(base,'2026-11-05').billAlert,true);
 assert.equal(c.stateOf(base,'2026-10-31').billAlert,false);
 assert.equal(c.stateOf(base,'2026-12-08').reason,'应出账未出账');
});
test('计提从出账次月起提醒，包括跨年',()=>{
 const row={...base,billDate:'2026-11-20'};
 assert.equal(c.stateOf(row,'2026-11-30').accrualAlert,false);
 assert.equal(c.stateOf(row,'2026-12-01').accrualAlert,true);
 assert.equal(c.nextMonth('2026-12-31'),'2027-01');
 assert.equal(c.stateOf({...row,billDate:'2026-12-31'},'2027-01-01').accrualAlert,true);
});
test('计提后待结算无日期限制',()=>{
 const s=c.stateOf({...base,billDate:'2026-11-06',accrualDate:'2026-12-01'},'2029-12-31');
 assert.equal(s.alert,false);assert.equal(s.stage,'待结算');
});
test('按北京时间计算日期',()=>assert.match(c.today(),/^\d{4}-\d{2}-\d{2}$/));
test('日期合法性与闰年',()=>{
 assert.equal(c.validDate('2026-02-29'),false);assert.equal(c.validDate('2028-02-29'),true);assert.equal(c.validDate('2026-13-01'),false);
});
test('合法记录可以保存',()=>assert.equal(c.validateRecord(base,c.DEMO_GRIDS,'2026-12-08').length,0));
test('校验数量、金额、网格、产品与未来日期',()=>{
 for(const patch of [{quantity:1.5},{amount:-1},{amount:1.001},{amount:''},{grid:'其他区县网格'},{product:'其他产品'},{orderDate:'2027-01-01'}])assert.ok(c.validateRecord({...base,...patch},c.DEMO_GRIDS,'2026-12-08').length,JSON.stringify(patch));
});
test('不能跳过前序环节或倒填日期，计提不得早于次月',()=>{
 for(const patch of [{billDate:'2026-11-01'},{accrualDate:'2026-12-01'},{billDate:'2026-11-06',accrualDate:'2026-11-30'},{billDate:'2026-11-06',accrualDate:'2026-12-01',settleDate:'2026-11-30'}])assert.ok(c.validateRecord({...base,...patch},c.DEMO_GRIDS,'2026-12-08').length);
});
test('历史导入保留各环节日期与状态，全量导出可无损重导',()=>{
 const record={...base,billDate:'2026-11-06',accrualDate:'2026-12-01',settleDate:'2026-12-05',notes:'含逗号,与换行\n备注'};
 const rows=c.exportRows([record],'2026-12-08');
 assert.equal(rows[0].length,25);assert.equal(rows[1][17],'已结算');
 const result=c.prepareImport(rows,[],c.DEMO_GRIDS,'2026-12-08');
 assert.deepEqual(plain(result[0].record),record);assert.equal(result[0].errors.length,0);
 const again=c.prepareImport(rows,[record],c.DEMO_GRIDS,'2026-12-08');assert.equal(again[0].skip,true);assert.equal(again[0].errors.length,0);
});
test('导入检测冲突编号、相同业务与文件内重复',()=>{
 const rows=c.exportRows([base,{...base,id:'T-02'}]);
 const result=c.prepareImport(rows,[],c.DEMO_GRIDS,'2026-12-08');assert.ok(result[1].errors.some(e=>e.includes('相同订购')));
 const clash=c.prepareImport(c.exportRows([{...base,customer:'其他客户'}]),[base],c.DEMO_GRIDS,'2026-12-08');assert.ok(clash[0].errors.some(e=>e.includes('编号已存在')));
});
test('导入完成状态缺日期或与日期矛盾时拒绝',()=>{
 const rows=plain(c.exportRows([base]));rows[1][14]='已出账';
 assert.ok(c.prepareImport(rows,[],c.DEMO_GRIDS,'2026-12-08')[0].errors.some(e=>e.includes('缺少实际日期')));
 const rows2=plain(c.exportRows([{...base,billDate:'2026-11-06'}]));rows2[1][14]='未出账';
 assert.ok(c.prepareImport(rows2,[],c.DEMO_GRIDS,'2026-12-08')[0].errors.some(e=>e.includes('冲突')));
});
test('导入拒绝缺列与重复列名',()=>{
 assert.throws(()=>c.prepareImport([['客户名称'],['测试']],[],c.DEMO_GRIDS),/缺少列/);
 assert.throws(()=>c.prepareImport([[...c.HEADERS,'区县'],[]],[],c.DEMO_GRIDS),/重复列名/);
});
test('CSV 支持 BOM、逗号、引号、换行和 CRLF',()=>{
 assert.deepEqual(plain(c.parseCSV('\uFEFF客户,备注\r\n"甲,乙","第一行\n第二行"\r\n丙,"含""引号"""')),[['客户','备注'],['甲,乙','第一行\n第二行'],['丙','含"引号"']]);
 assert.throws(()=>c.parseCSV('a,b\n"未闭合,b'),/未闭合/);
});
test('网格清单支持合并区县留空、去重、跨区网格隔离',()=>{
 const grids=c.parseGridRows([['区县','网格'],['甲区','一网格'],['','二网格'],['甲区','一网格'],['乙区','一网格']]);
 assert.deepEqual(plain(grids),{'甲区':['一网格','二网格'],'乙区':['一网格']});
 assert.throws(()=>c.parseGridRows([['区县','网格'],['','一网格']]),/缺少/);
});
test('Excel 日期序列号与中文日期规范化',()=>{
 assert.equal(c.normalizeDate(46364),'2026-12-08');assert.equal(c.normalizeDate('2026年3月5日'),'2026-03-05');assert.equal(c.normalizeDate('2026/3/5'),'2026-03-05');
});
test('示例数据全部满足登记与日期规则',()=>{
 for(const now of ['2026-12-08','2027-01-01','2028-03-01'])for(const row of c.demoRecords(now))assert.equal(c.validateRecord(row,c.DEMO_GRIDS,now).length,0,row.id);
});
test('生成真实 XLSX 包、XML 转义、文本公式保持字面量',async()=>{
 const blob=c.xlsxBlob(c.exportRows([{...base,customer:'=1+1',notes:'<测试>&"'}],'2026-12-08'));
 const buffer=await blob.arrayBuffer(),files=await c.unzip(buffer);
 assert.ok(files['[Content_Types].xml']);assert.ok(files['xl/workbook.xml']);
 const sheet=files['xl/worksheets/sheet1.xml'];
 assert.ok(sheet.includes('=1+1'));assert.ok(!sheet.includes('<f>'));assert.ok(sheet.includes('&lt;测试&gt;&amp;&quot;'));assert.ok(sheet.includes('已订购'));
 await mkdir(new URL('../.work/',import.meta.url),{recursive:true});
 await writeFile(new URL('../.work/validated-export.xlsx',import.meta.url),new Uint8Array(buffer));
});

test('A1 默认单价 729，数量变化后自动计算金额',()=>{
 let p=c.createPricing('DingTalk A1',1);
 assert.equal(p.unitPrice,729);assert.equal(p.amount,729);
 p=c.updatePricing(p,{quantity:'3'});assert.equal(p.amount,2187);
});
test('未定价产品单价与金额留空，可填写单价自动计算',()=>{
 for(const product of ['DingTalk A1 pro','DingTalk A2']){
  let p=c.createPricing(product,2);assert.equal(p.unitPrice,'');assert.equal(p.amount,'');
  p=c.updatePricing(p,{unitPrice:'850.25'});assert.equal(p.amount,1700.5);
 }
});
test('手动修改总金额后数量和单价变化仍保留，点击重算恢复自动计算',()=>{
 let p=c.createPricing('DingTalk A1',2);
 p=c.updatePricing(p,{amount:'1400'});
 p=c.updatePricing(p,{quantity:3});assert.equal(p.amount,'1400');
 p=c.updatePricing(p,{unitPrice:'700'});assert.equal(p.amount,'1400');
 p=c.updatePricing(p,{recalculate:true});assert.equal(p.amount,2100);assert.equal(p.manual,false);
 p=c.updatePricing(p,{quantity:4});assert.equal(p.amount,2800);
});
test('切换产品更新默认单价，不沿用其他产品的价格',()=>{
 let p=c.updatePricing(c.createPricing('DingTalk A1',2),{product:'DingTalk A2'});
 assert.equal(p.unitPrice,'');assert.equal(p.amount,'');
 p=c.updatePricing(p,{product:'DingTalk A1'});assert.equal(p.unitPrice,729);assert.equal(p.amount,1458);
});
test('金额按分计算，零单价合法，无效输入不会被当成零单价',()=>{
 assert.equal(c.calculateAmount(3,'0.29'),0.87);assert.equal(c.calculateAmount(3,'0'),0);
 for(const [q,p]of [[1,''],[0,729],[1.2,729],[1,-1],[1,'0.001']])assert.equal(c.calculateAmount(q,p),'');
});
test('编辑历史金额保持原值，未定价产品支持直接填写总金额',()=>{
 const old=c.createPricing('DingTalk A1',2,729,399);assert.equal(old.amount,399);assert.equal(old.manual,true);
 const p=c.updatePricing(c.createPricing('DingTalk A2',2),{amount:'1888'});
 assert.equal(p.unitPrice,'');assert.equal(p.amount,'1888');
 assert.equal(c.validateRecord({...base,unitPrice:'',amount:1888},c.DEMO_GRIDS,'2026-12-08').length,0);
});
test('单价与优惠后金额可独立保存，并在导出重导时保留',()=>{
 const record={...base,unitPrice:729,amount:1400};
 const rows=c.exportRows([record],'2026-12-08');assert.equal(rows[1][rows[0].indexOf('单价')],729);
 const parsed=c.prepareImport(rows,[],c.DEMO_GRIDS,'2026-12-08')[0];
 assert.equal(parsed.record.unitPrice,729);assert.equal(parsed.record.amount,1400);assert.equal(parsed.errors.length,0);
 assert.equal(c.prepareImport(rows,[record],c.DEMO_GRIDS,'2026-12-08')[0].skip,true);
});
test('旧文件无需单价列，单价负值或超过两位小数时拒绝',()=>{
 const rows=plain(c.exportRows([base])),priceColumn=rows[0].indexOf('单价');rows.forEach(r=>r.splice(priceColumn,1));
 assert.equal(c.prepareImport(rows,[],c.DEMO_GRIDS,'2026-12-08')[0].errors.length,0);
 for(const unitPrice of [-1,0.001,'abc'])assert.ok(c.validateRecord({...base,unitPrice},c.DEMO_GRIDS,'2026-12-08').some(e=>e.includes('单价')));
});

test('组合筛选客户经理、区县、网格、产品后只导出匹配记录',()=>{
 const records=[base,{...base,id:'T-02',grid:'示例城西网格'},{...base,id:'T-03',product:'DingTalk A2'},{...base,id:'T-04',manager:'其他经理'}];
 const matches=c.filterRecords(records,{search:'测试经理',district:'示例区县甲',grid:'示例城东网格',product:'DingTalk A1'},'2026-12-08');
 assert.deepEqual(plain(matches.map(r=>r.id)),['T-01']);
 const rows=c.exportRows(matches,'2026-12-08');assert.equal(rows.length,2);assert.equal(rows[1][0],'T-01');
});
test('筛选导出遵循进度标签及异常页面范围',()=>{
 const records=[base,{...base,id:'ACCRUAL-DUE',billDate:'2026-11-06'},{...base,id:'ACCRUAL-NOT-DUE',billDate:'2026-12-01'},{...base,id:'SETTLE',billDate:'2026-11-06',accrualDate:'2026-12-01'}];
 assert.deepEqual(plain(c.filterRecords(records,{stage:'待结算'},'2026-12-08').map(r=>r.id)),['SETTLE']);
 assert.deepEqual(plain(c.filterRecords(records,{stage:'待计提',exceptionsOnly:true},'2026-12-08').map(r=>r.id)),['ACCRUAL-DUE']);
 assert.equal(c.filterRecords(records,{stage:'异常'},'2026-12-08').length,2);
});
test('无条件导出覆盖全部分页，筛选无结果返回空集合',()=>{
 const records=Array.from({length:25},(_,i)=>({...base,id:'T-'+i,customer:'客户'+i}));
 assert.equal(c.exportRows(c.filterRecords(records,{},'2026-12-08')).length,26);
 assert.equal(c.filterRecords(records,{search:'不存在'},'2026-12-08').length,0);
});

const templateRow=(patch={})=>c.TEMPLATE_HEADERS.map(h=>({'客户名称':'历史客户','区县':'示例区县甲','网格':'示例城东网格','客户经理':'历史经理','产品':'DingTalk A1','数量':2,'单价':'','金额':'','协议订购日期':'2026-11-01','当前进度':'订购','出账日期':'','计提日期':'','结算日期':'','备注':'',...patch}[h]));
const importTemplate=(rows,existing=[],prices={})=>c.prepareTemplateImport([c.TEMPLATE_HEADERS,...rows],existing,c.DEMO_GRIDS,prices,'2026-12-08');
test('严格校验模板列名、顺序、增删列，并提供文件级错误报告',()=>{
 const variants=[c.TEMPLATE_HEADERS.slice(1),[...c.TEMPLATE_HEADERS,'额外列'],[...c.TEMPLATE_HEADERS].reverse()];
 for(const header of variants)assert.throws(()=>c.prepareTemplateImport([header,templateRow()],[],c.DEMO_GRIDS),e=>e.report&&e.message.includes('模板不匹配'));
});
test('模板四种进度可直接导入，不生成虚构的完成日期',()=>{
 c.PROGRESS.forEach((status,i)=>{const p=importTemplate([templateRow({'当前进度':status})])[0];assert.equal(p.errors.length,0);assert.equal(c.completed(p.record),i);assert.equal(p.record.billDate,'');assert.equal(p.record.accrualDate,'');assert.equal(p.record.settleDate,'');assert.equal(c.stateOf(p.record,'2026-12-08').stage,['待出账','待计提','待结算','已结算'][i]);});
});
test('完成状态与实际日期矛盾或日期倒序时拒绝',()=>{
 for(const patch of [{'当前进度':'订购','出账日期':'2026-11-06'},{'当前进度':'结算','出账日期':'2026-11-06','结算日期':'2026-11-05'},{'当前进度':'计提','出账日期':'2026-11-06','计提日期':'2026-11-07'}])assert.ok(importTemplate([templateRow(patch)])[0].errors.length);
});
test('缺少出账日期时不推算计提期限，补录后恢复次月提醒',()=>{
 const r=importTemplate([templateRow({'当前进度':'出账'})])[0].record;
 assert.equal(c.stateOf(r,'2027-01-01').accrualAlert,false);assert.equal(c.stateOf(r).datesMissing,true);
 assert.equal(c.stateOf({...r,billDate:'2026-11-06'},'2026-12-08').accrualAlert,true);
});
test('默认单价配置用于导入，允许填写优惠后实际金额',()=>{
 const a=importTemplate([templateRow()],[],{'DingTalk A1':800})[0];assert.equal(a.record.unitPrice,800);assert.equal(a.record.amount,1600);
 const b=importTemplate([templateRow({'单价':729,'金额':1400})])[0];assert.equal(b.record.amount,1400);assert.equal(b.errors.length,0);
 const p=c.updatePricing(c.createPricing('DingTalk A1',1),{product:'DingTalk A2',unitPrice:900});assert.equal(p.unitPrice,900);assert.equal(p.amount,900);
});
test('未定价产品必须提供单价或金额，区县网格须对应，进度必须合法',()=>{
 for(const patch of [{'产品':'DingTalk A2'},{'网格':'其他网格'},{'当前进度':'未完成'},{'数量':''}])assert.ok(importTemplate([templateRow(patch)])[0].errors.length);
 assert.equal(importTemplate([templateRow({'产品':'DingTalk A2','金额':1000})])[0].errors.length,0);
});
test('报告包含所有错误行及原始值，保留工作表实际行号',()=>{
 const rows=Array.from({length:250},(_,i)=>templateRow({'客户名称':'错误客户'+i,'网格':'无效网格'}));rows[0].excelRow=8;
 const parsed=importTemplate(rows),report=c.importErrorRows(parsed);
 assert.equal(parsed[0].row,8);assert.equal(report.length,251);assert.equal(report[1][0],8);assert.equal(report[1][1],'错误客户0');assert.match(report[250].at(-1),/网格/);
});
test('历史导入允许与已有记录完全相同或进度不同的订购',()=>{
 const row=templateRow({'当前进度':'出账'}),r=importTemplate([row])[0].record;
 assert.equal(importTemplate([row],[r])[0].skip,false);
 assert.equal(importTemplate([row],[r])[0].errors.length,0);
 assert.equal(importTemplate([templateRow({'当前进度':'结算'})],[r])[0].errors.length,0);
});

test('同一模板内多行相同记录均可导入，重复上传仍全部新增',()=>{
 const row=templateRow({'协议订购日期':''});
 const first=importTemplate([row,[...row],[...row]]);
 assert.equal(first.length,3);assert.ok(first.every(p=>!p.skip&&!p.errors.length));
 assert.notEqual(first[0].record,first[1].record);
 const repeated=importTemplate([row,[...row]],first.map(p=>p.record));
 assert.equal(repeated.length,2);assert.ok(repeated.every(p=>!p.skip&&!p.errors.length));
});

test('历史四个进度都允许全部日期留空，不误报出账或计提逾期',()=>{
 for(const phase of c.PROGRESS){
  const result=importTemplate([templateRow({'协议订购日期':'','当前进度':phase})])[0];
  assert.equal(result.errors.length,0);assert.equal(result.record.historyImport,true);
  const status=c.stateOf(result.record,'2028-12-08');
  assert.equal(status.billAlert,false);assert.equal(status.accrualAlert,false);assert.equal(status.datesMissing,true);assert.equal(status.billMonth,'');
 }
});

test('历史日期填写时仍校验日期格式和顺序，正常新增仍必填协议日期',()=>{
 for(const patch of [{'协议订购日期':'2026-02-30'},{'协议订购日期':'2027-01-01'},{'协议订购日期':'','当前进度':'结算','出账日期':'2026-11-06','结算日期':'2026-11-05'}])assert.ok(importTemplate([templateRow(patch)])[0].errors.length);
 assert.ok(c.validateRecord({...base,orderDate:''},c.DEMO_GRIDS,'2026-12-08').some(e=>e.includes('协议订购日期')));
 const r=importTemplate([templateRow({'协议订购日期':'','当前进度':'出账','出账日期':'2026-11-06'})])[0].record;
 assert.equal(c.stateOf(r,'2026-12-08').accrualAlert,true);
});
test('无日期的已完成状态在全量导出中正确呈现',()=>{
 const r=importTemplate([templateRow({'当前进度':'结算'})])[0].record;
 const row=c.exportRows([r],'2026-12-08')[1];assert.equal(row[14],'已出账');assert.equal(row[15],'已计提');assert.equal(row[16],'已结算');assert.equal(row[9],'');
});
test('生成包含区县网格联动、产品、四种状态的 Excel 模板',async()=>{
 const blob=await c.importTemplateBlob(c.DEMO_GRIDS,{'DingTalk A1':729});
 const buffer=await blob.arrayBuffer(),files=await c.unzip(buffer);
 assert.ok(files['xl/worksheets/sheet1.xml'].includes('dataValidations count="4"'));
 assert.equal((files['xl/worksheets/sheet1.xml'].match(/allowBlank="1" showInputMessage="0"/g)||[]).length,4);
 assert.ok(!files['xl/worksheets/sheet1.xml'].includes('allowBlank="0"'));
 assert.ok(files['xl/worksheets/sheet1.xml'].includes('VLOOKUP($B2,_district_map'));
 assert.ok(files['xl/workbook.xml'].includes('name="默认数据"'));assert.ok(files['xl/workbook.xml'].includes('name="_grid1"'));
 assert.ok(files['xl/worksheets/sheet2.xml'].includes('示例城东网格'));assert.ok(files['xl/worksheets/sheet3.xml'].includes('日期待补充'));
 await writeFile(new URL('../.work/Historical-Import-Template.xlsx',import.meta.url),new Uint8Array(buffer));
});

test('区县统计按累计环节汇总，已结算同时计入前序环节',()=>{
 const records=[0,1,2,3].map((progressStage,i)=>({...base,district:'武进',quantity:i+1,progressStage,orderDate:'',historyImport:true}));
 const quantity=c.districtStatistics(records,{'武进':[],'天宁':[]});
 assert.deepEqual(plain(quantity.rows),[{district:'武进',values:[10,9,7,4]},{district:'天宁',values:[0,0,0,0]}]);
 assert.deepEqual(plain(quantity.totals),[10,9,7,4]);assert.equal(quantity.unit,'件');
});
test('统计尊重实际完成日期，并保留日期留空和重复的历史记录',()=>{
 const missing={...base,district:'天宁',orderDate:'',progressStage:2,historyImport:true};
 const dated={...base,district:'天宁',settleDate:'2026-12-01',quantity:3};
 assert.deepEqual(plain(c.districtStatistics([missing,missing,dated],{}).totals),[7,7,7,3]);
});
test('区县与产品组合筛选保持表格合计一致，保留未使用区县及旧区县',()=>{
 const records=[{...base,district:'武进',progressStage:3},{...base,district:'旧区县',product:'DingTalk A2',quantity:5,progressStage:1}];
 const all=c.districtStatistics(records,{'武进':[],'天宁':[]});
 assert.deepEqual(plain(all.rows.map(r=>r.district)),['武进','天宁','旧区县']);
 const filtered=c.districtStatistics(records,{'武进':[],'天宁':[]},{product:'DingTalk A2'});
 assert.deepEqual(plain(filtered.totals),[5,5,0,0]);
 assert.deepEqual(plain(filtered.rows.reduce((a,r)=>a.map((v,i)=>v+r.values[i]),[0,0,0,0])),plain(filtered.totals));
 const district=c.districtStatistics(records,{}, {district:'旧区县',product:'DingTalk A2'});
 assert.deepEqual(plain(district.rows),[{district:'旧区县',values:[5,5,0,0]}]);
 assert.deepEqual(plain(c.districtStatistics(records,{}, {product:'不存在'}).totals),[0,0,0,0]);
});
test('空台账返回零值，区县特殊名称不与对象原型冲突',()=>{
 assert.deepEqual(plain(c.districtStatistics([],{}).totals),[0,0,0,0]);
 const grids=JSON.parse('{"__proto__":[],"constructor":[]}');
 const result=c.districtStatistics([{...base,district:'__proto__',progressStage:1}],grids);
 assert.deepEqual(plain(result.rows),[{district:'__proto__',values:[2,2,0,0]},{district:'constructor',values:[0,0,0,0]}]);
});


test('新增产品名称和单价进入同一清单，保留已有定价且不改原对象',()=>{
 const old={'DingTalk A1':800,'DingTalk A1 pro':'','DingTalk A2':''};
 const next=c.addProductPrices(old,' AI 智能键盘 ','199.90');
 assert.deepEqual(plain(c.productNames(next)),['DingTalk A1','DingTalk A1 pro','DingTalk A2','AI 智能键盘']);
 assert.equal(next['AI 智能键盘'],199.9);assert.equal(next['DingTalk A1'],800);assert.equal(Object.keys(old).length,3);
 assert.equal(c.addProductPrices(next,'AI 鼠标','')['AI 鼠标'],'');
 for(const [name,price]of [['DingTalk A1',10],['dingtalk a1',10],['',10],['__proto__',10],['新产品',-1],['新产品','1.111'],['新产品','Infinity']])assert.throws(()=>c.addProductPrices(old,name,price));
});
test('自定义产品可以登记及导入，默认单价计算和手动金额覆盖保持一致',()=>{
 const prices=c.addProductPrices({'DingTalk A1':729},'AI 智能键盘',199.9);
 const record={...base,product:'AI 智能键盘',unitPrice:199.9,amount:399.8};
 assert.deepEqual(plain(c.validateRecord(record,c.DEMO_GRIDS,'2026-12-08',prices)),[]);
 assert.ok(c.validateRecord(record,c.DEMO_GRIDS,'2026-12-08',{}).length);
 const row=templateRow({'产品':'AI 智能键盘','数量':3});
 const imported=c.prepareTemplateImport([c.TEMPLATE_HEADERS,row],[],c.DEMO_GRIDS,prices,'2026-12-08')[0];
 assert.equal(imported.errors.length,0);assert.equal(imported.record.amount,599.7);
 const manual=c.updatePricing(c.createPricing(record.product,2,199.9),{amount:380});
 assert.equal(c.updatePricing(manual,{quantity:3}).amount,380);
});
test('超过四个产品时模板完整包含所有新增产品及默认单价',async()=>{
 let prices={'DingTalk A1':729};for(let i=0;i<8;i++)prices=c.addProductPrices(prices,'新增产品'+i,10+i);
 const files=await c.unzip(await (await c.importTemplateBlob(c.DEMO_GRIDS,prices)).arrayBuffer());
 assert.ok(files['xl/worksheets/sheet2.xml'].includes('新增产品7'));
 assert.ok(files['xl/worksheets/sheet3.xml'].includes('默认单价 · 新增产品7'));
 assert.match(files['xl/workbook.xml'],/name="_products">[^<]*\$12</);
});
test('纵向统计图横坐标为全部区县，柱高与数据表口径一致，空数据可绘制',()=>{
 const result=c.districtStatistics([{...base,district:'天宁',quantity:4,progressStage:3}],{'武进':[],'天宁':[]});
 const svg=c.districtChartSVG(result);
 assert.match(svg,/横坐标为区县/);assert.match(svg,/纵坐标为数量/);
 assert.equal((svg.match(/class="district-axis-label"/g)||[]).length,2);
 assert.equal((svg.match(/data-series=/g)||[]).length,8);
 assert.match(svg,/天宁 · 结算：4 件/);
 assert.ok(!/NaN|Infinity/.test(c.districtChartSVG(c.districtStatistics([],{'武进':[]}))));
 assert.ok(c.districtChartSVG(c.districtStatistics([],{ '<区县>':[] })).includes('&lt;区县&gt;'));
});

test('嵌入模式自动识别 iframe，查询参数可显式选择紧凑或独立显示',()=>{
 assert.equal(c.embeddedMode('https://host.example/settlement/',false),false);
 assert.equal(c.embeddedMode('https://host.example/settlement/',true),true);
 assert.equal(c.embeddedMode('https://host.example/settlement/?embed=1',false),true);
 assert.equal(c.embeddedMode('https://host.example/settlement/?embed=0',true),false);
});

test('系统时间使用北京时间精确到秒，区分未修改和旧状态历史未留存',()=>{
 const at=Date.parse('2026-12-09T02:11:08Z')/1000;
 assert.equal(c.formatSystemTime(at),'2026-12-09 10:11:08');
 assert.equal(c.formatSystemTime(null),'');assert.equal(c.formatSystemTime('invalid'),'');
 assert.equal(c.statusUpdateLabel({statusUpdatedAt:at,historyComplete:false}),'2026-12-09 10:11:08');
 assert.equal(c.statusUpdateLabel({historyComplete:true}),'尚未修改');
 assert.equal(c.statusUpdateLabel({historyComplete:false}),'历史未留存');
});
test('台账导出包含系统登记和修改时间，业务日期及导入模板保持独立',()=>{
 const r={...base,createdAt:Date.parse('2026-12-09T02:11:08Z')/1000,updatedAt:Date.parse('2026-12-09T03:12:09Z')/1000,statusUpdatedAt:null,historyComplete:true};
 const rows=c.exportRows([r],'2026-12-09'),headers=rows[0],values=rows[1];
 assert.equal(values[headers.indexOf('登记时间（北京时间）')],'2026-12-09 10:11:08');
 assert.equal(values[headers.indexOf('最近修改时间（北京时间）')],'2026-12-09 11:12:09');
 assert.equal(values[headers.indexOf('状态更新时间（北京时间）')],'尚未修改');
 assert.equal(values[headers.indexOf('协议订购日期')],base.orderDate);
 assert.equal(c.TEMPLATE_HEADERS.length,14);assert.ok(!c.TEMPLATE_HEADERS.includes('登记时间'));
});

test('删除默认产品和价格后不会通过初始产品清单自动恢复，允许重新添加',()=>{
 const deleted=c.deleteProductSettings({'DingTalk A1':729,'DingTalk A1 pro':'','DingTalk A2':''},[],'DingTalk A1');
 assert.ok(!Object.hasOwn(deleted.prices,'DingTalk A1'));
 assert.deepEqual(plain(c.productNames(deleted.prices,deleted.deletedProducts)),['DingTalk A1 pro','DingTalk A2']);
 assert.equal(c.configuredPrice('DingTalk A1',deleted.prices,deleted.deletedProducts),'');
 assert.throws(()=>c.deleteProductSettings(deleted.prices,deleted.deletedProducts,'DingTalk A1'));
 const restored=c.addProductPrices(deleted.prices,'DingTalk A1',800,deleted.deletedProducts);
 assert.equal(restored['DingTalk A1'],800);
 assert.ok(c.productNames(restored,deleted.deletedProducts.filter(p=>p!=='DingTalk A1')).includes('DingTalk A1'));
});
test('已删除产品的新导入被拒绝，旧订单可以保留原产品编辑',async()=>{
 const deleted=c.deleteProductSettings({'DingTalk A1':729},[],'DingTalk A1');
 assert.ok(c.validateRecord(base,c.DEMO_GRIDS,'2026-12-08',deleted.prices,deleted.deletedProducts).length);
 assert.equal(c.validateRecord(base,c.DEMO_GRIDS,'2026-12-08',deleted.prices,deleted.deletedProducts,base.product).length,0);
 const imported=c.prepareTemplateImport([c.TEMPLATE_HEADERS,templateRow()],[],c.DEMO_GRIDS,deleted.prices,'2026-12-08',deleted.deletedProducts);
 assert.ok(imported[0].errors.some(e=>e.includes('产品已删除')));
 const files=await c.unzip(await (await c.importTemplateBlob(c.DEMO_GRIDS,deleted.prices,deleted.deletedProducts)).arrayBuffer());
 assert.ok(!files['xl/worksheets/sheet2.xml'].includes('>DingTalk A1</t>'));
 assert.ok(files['xl/worksheets/sheet2.xml'].includes('>DingTalk A1 pro</t>'));
});
test('全部产品删除后不再提供订购模板，重新新增仍保持其他产品删除状态',async()=>{
 let state={prices:{'DingTalk A1':729},deletedProducts:[]};
 for(const product of ['DingTalk A1','DingTalk A1 pro','DingTalk A2'])state=c.deleteProductSettings(state.prices,state.deletedProducts,product);
 assert.deepEqual(plain(c.productNames(state.prices,state.deletedProducts)),[]);
 await assert.rejects(c.importTemplateBlob(c.DEMO_GRIDS,state.prices,state.deletedProducts),/新增至少一个产品/);
 const prices=c.addProductPrices(state.prices,'新产品',80,state.deletedProducts);
 assert.deepEqual(plain(c.productNames(prices,state.deletedProducts)),['新产品']);
});

import http.client
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.server import Config, Store, ApiError, make_server, mint_ticket, verify_ticket, REVOCATION_AUDIENCE
from tools.manage import backup

SECRET='test-only-secret-with-at-least-thirty-two-characters'
SETTINGS={'grids':{'测试区县':['测试网格']},'prices':{'DingTalk A1':729,'DingTalk A1 pro':'','DingTalk A2':''},'gridReal':True}
RECORD={'customer':'历史测试客户','district':'测试区县','grid':'测试网格','manager':'测试经理','product':'DingTalk A1','quantity':2,'unitPrice':729,'amount':1400,'orderDate':'','billDate':'','accrualDate':'','settleDate':'','historyImport':True,'progressStage':0,'notes':''}

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.cfg=Config(Path(self.temp.name)/'test.sqlite3','/settlement/','http://127.0.0.1:3010',SECRET)
        self.store=Store(self.cfg)
        self.admin={'id':'admin','name':'管理员','role':'admin'}
        self.store.commit(self.admin,{'settings':SETTINGS,'settingsRevision':1})

    def tearDown(self):self.temp.cleanup()

    def test_duplicate_historical_orders_are_distinct_and_persist(self):
        self.store.commit(self.admin,{'insert':[RECORD,RECORD]})
        self.store.commit(self.admin,{'insert':[RECORD]})
        rows=Store(self.cfg).snapshot()['records']
        self.assertEqual(len(rows),3)
        self.assertEqual(len({r['id'] for r in rows}),3)
        self.assertTrue(all(r['orderDate']=='' for r in rows))

    def test_invalid_batch_rolls_back_every_record(self):
        with self.assertRaises(ApiError):self.store.commit(self.admin,{'insert':[RECORD,{**RECORD,'quantity':-1}]})
        self.assertEqual(self.store.snapshot()['records'],[])

    def test_server_revalidates_product_grid_money_and_dates(self):
        for patch in [{'product':'INVALID'},{'grid':'其他网格'},{'amount':-1},{'unitPrice':0.001},{'orderDate':'2026-02-30'},{'historyImport':False},{'quantity':True}]:
            with self.subTest(patch=patch):
                with self.assertRaises(ApiError):self.store.commit(self.admin,{'insert':[{**RECORD,**patch}]})

    def test_concurrent_edit_conflict_rolls_back_inserts(self):
        row=self.store.commit(self.admin,{'insert':[RECORD]})['records'][0]
        self.store.commit(self.admin,{'update':[{'id':row['id'],'revision':row['revision'],'record':{**row,'amount':1300}}]})
        with self.assertRaises(ApiError) as e:self.store.commit(self.admin,{'insert':[RECORD],'update':[{'id':row['id'],'revision':row['revision'],'record':{**row,'amount':1200}}]})
        self.assertEqual(e.exception.status,409)
        rows=self.store.snapshot()['records']
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['amount'],1300)

    def test_permissions_and_settings_version(self):
        viewer={**self.admin,'role':'viewer'}
        operator={**self.admin,'role':'operator'}
        for user,change in [(viewer,{'insert':[RECORD]}),(operator,{'settings':SETTINGS,'settingsRevision':2})]:
            with self.assertRaises(ApiError) as e:self.store.commit(user,change)
            self.assertEqual(e.exception.status,403)
        self.store.commit(operator,{'insert':[RECORD]})
        with self.assertRaises(ApiError) as e:self.store.commit(self.admin,{'settings':SETTINGS,'settingsRevision':1})
        self.assertEqual(e.exception.status,409)

    def test_cannot_remove_in_use_grids(self):
        self.store.commit(self.admin,{'insert':[RECORD]})
        with self.assertRaises(ApiError):self.store.commit(self.admin,{'settings':{**SETTINGS,'grids':{}},'settingsRevision':2})

    def test_custom_products_and_prices_persist_and_accept_orders(self):
        settings={**SETTINGS,'prices':{**SETTINGS['prices'],'AI 智能键盘':199.9,'未定价产品':''}}
        state=self.store.commit(self.admin,{'settings':settings,'settingsRevision':2})
        self.assertEqual(state['prices']['AI 智能键盘'],199.9)
        row={**RECORD,'product':'AI 智能键盘','unitPrice':199.9,'amount':380}
        self.store.commit({**self.admin,'role':'operator'},{'insert':[row]})
        reloaded=Store(self.cfg).snapshot()
        self.assertIn('AI 智能键盘',reloaded['prices'])
        self.assertEqual(reloaded['records'][0]['amount'],380)
        self.assertEqual(reloaded['records'][0]['product'],'AI 智能键盘')
        revised={**settings,'prices':{**settings['prices'],'AI 智能键盘':210}}
        updated=self.store.commit(self.admin,{'settings':revised,'settingsRevision':state['settingsRevision']})
        self.assertEqual(updated['records'][0]['amount'],380)
        self.assertEqual(updated['records'][0]['unitPrice'],199.9)
        with self.assertRaises(ApiError):self.store.commit(self.admin,{'settings':SETTINGS,'settingsRevision':updated['settingsRevision']})

    def test_rejects_invalid_product_names_prices_and_unauthorized_additions(self):
        for name,price in [('',10),(' spaced ',10),('dingtalk a1',10),('__proto__',10),('constructor',10),('bad\nname',10),('new',-1),('new','1.111')]:
            with self.subTest(name=name,price=price):
                with self.assertRaises(ApiError):self.store.commit(self.admin,{'settings':{**SETTINGS,'prices':{**SETTINGS['prices'],name:price}},'settingsRevision':2})
        for role in ['operator','viewer']:
            with self.assertRaises(ApiError) as error:self.store.commit({**self.admin,'role':role},{'settings':{**SETTINGS,'prices':{**SETTINGS['prices'],'new':10}},'settingsRevision':2})
            self.assertEqual(error.exception.status,403)

    def test_clear_default_price_preserves_record_money_timestamps_and_history(self):
        state=self.store.commit(self.admin,{'insert':[RECORD]});row=state['records'][0]
        settings={'grids':state['grids'],'gridReal':True,'prices':{**state['prices'],'DingTalk A1':''}}
        changed=self.store.commit(self.admin,{'settings':settings,'settingsRevision':state['settingsRevision']})
        self.assertEqual(changed['prices']['DingTalk A1'],'');self.assertEqual(changed['records'][0],row)
        self.assertEqual(len(self.store.history(row['id'])['items']),1)
        self.assertEqual(Store(self.cfg).snapshot()['prices']['DingTalk A1'],'')

    def test_deleted_default_and_custom_products_keep_existing_orders_and_can_restore(self):
        state=self.store.snapshot();settings={'grids':state['grids'],'gridReal':True,'prices':{**state['prices'],'D':500}}
        state=self.store.commit(self.admin,{'settings':settings,'settingsRevision':state['settingsRevision']})
        custom={**RECORD,'product':'D','quantity':1,'unitPrice':500,'amount':500}
        state=self.store.commit(self.admin,{'insert':[RECORD,custom]})
        originals={r['product']:r for r in state['records']}
        settings={**settings,'prices':{k:v for k,v in state['prices'].items() if k not in ('DingTalk A1','D')},'deletedProducts':['DingTalk A1','D']}
        deleted=self.store.commit(self.admin,{'settings':settings,'settingsRevision':state['settingsRevision']})
        self.assertEqual({r['id']:r for r in deleted['records']},{r['id']:r for r in state['records']})
        reopened=Store(self.cfg).snapshot();self.assertNotIn('DingTalk A1',reopened['prices']);self.assertNotIn('D',reopened['prices'])
        legacy_settings={'grids':deleted['grids'],'gridReal':True,'prices':{**deleted['prices'],'DingTalk A1':729}}
        deleted=self.store.commit(self.admin,{'settings':legacy_settings,'settingsRevision':deleted['settingsRevision']})
        self.assertNotIn('DingTalk A1',deleted['prices']);self.assertIn('DingTalk A1',deleted['deletedProducts'])
        for record in [RECORD,custom]:
            with self.assertRaises(ApiError):self.store.commit(self.admin,{'insert':[record]})
        row=originals['DingTalk A1']
        changed=self.store.commit({**self.admin,'role':'operator'},{'update':[{'id':row['id'],'revision':row['revision'],'record':{**row,'progressStage':1}}]})
        updated=next(r for r in changed['records'] if r['id']==row['id']);self.assertEqual(updated['product'],'DingTalk A1')
        with self.assertRaises(ApiError):self.store.commit(self.admin,{'update':[{'id':updated['id'],'revision':updated['revision'],'record':{**updated,'product':'D'}}]})
        restored={**settings,'prices':{**deleted['prices'],'D':555},'deletedProducts':['DingTalk A1']}
        restored_state=self.store.commit(self.admin,{'settings':restored,'settingsRevision':deleted['settingsRevision']})
        self.assertNotIn('DingTalk A1',restored_state['prices']);self.assertEqual(restored_state['prices']['D'],555)
        old_custom=next(r for r in restored_state['records'] if r['id']==originals['D']['id'])
        self.assertEqual(old_custom['unitPrice'],500);self.assertEqual(old_custom['amount'],500)
        self.store.commit(self.admin,{'insert':[{**custom,'unitPrice':555,'amount':555}]})

    def test_product_deletion_permissions_and_empty_catalog(self):
        state=self.store.commit(self.admin,{'insert':[RECORD]})
        deletion={'grids':state['grids'],'gridReal':True,'prices':{},'deletedProducts':['DingTalk A1','DingTalk A1 pro','DingTalk A2']}
        for role in ['operator','viewer']:
            with self.assertRaises(ApiError) as error:self.store.commit({**self.admin,'role':role},{'settings':deletion,'settingsRevision':state['settingsRevision']})
            self.assertEqual(error.exception.status,403)
        empty=self.store.commit(self.admin,{'settings':deletion,'settingsRevision':state['settingsRevision']})
        self.assertEqual(empty['prices'],{});self.assertEqual(Store(self.cfg).snapshot()['prices'],{})
        with self.assertRaises(ApiError):self.store.commit(self.admin,{'insert':[RECORD]})
        restored=self.store.commit(self.admin,{'settings':{**deletion,'prices':{'新产品':90}},'settingsRevision':empty['settingsRevision']})
        self.assertEqual(restored['prices'],{'新产品':90})

    def test_registration_clock_is_authoritative_and_cannot_be_spoofed(self):
        manual={**RECORD,'historyImport':False,'orderDate':'2026-01-01','createdAt':1,'updatedAt':1,'statusUpdatedAt':1,'historyComplete':False}
        with patch('app.server.time.time',return_value=1800000000):
            row=self.store.commit(self.admin,{'insert':[manual]})['records'][0]
        self.assertEqual(row['createdAt'],1800000000)
        self.assertEqual(row['updatedAt'],1800000000)
        self.assertIsNone(row['statusUpdatedAt']);self.assertTrue(row['historyComplete'])
        history=self.store.history(row['id'])
        self.assertEqual(history['items'][0]['kind'],'register')
        self.assertEqual(history['items'][0]['name'],'管理员')
        self.assertEqual(history['items'][0]['at'],1800000000)

    def test_status_time_changes_only_for_progress_or_completion_dates(self):
        with patch('app.server.time.time',return_value=1800000000):row=self.store.commit(self.admin,{'insert':[RECORD]})['records'][0]
        with patch('app.server.time.time',return_value=1800000010):
            row=self.store.commit(self.admin,{'update':[{'id':row['id'],'revision':row['revision'],'record':{**row,'notes':'第一次编辑'}}]})['records'][0]
        self.assertEqual(row['createdAt'],1800000000);self.assertEqual(row['updatedAt'],1800000010);self.assertIsNone(row['statusUpdatedAt'])
        with patch('app.server.time.time',return_value=1800000020):
            row=self.store.commit(self.admin,{'update':[{'id':row['id'],'revision':row['revision'],'record':{**row,'progressStage':1}}]})['records'][0]
        self.assertEqual(row['statusUpdatedAt'],1800000020)
        event=self.store.history(row['id'])['items'][0]
        self.assertEqual(event['kind'],'progress');self.assertEqual(event['details']['beforeStage'],0);self.assertEqual(event['details']['afterStage'],1)
        with patch('app.server.time.time',return_value=1800000030):
            row=self.store.commit(self.admin,{'update':[{'id':row['id'],'revision':row['revision'],'record':{**row,'billDate':'2026-01-02'}}]})['records'][0]
        self.assertEqual(row['statusUpdatedAt'],1800000030)
        revision=row['revision'];count=len(self.store.history(row['id'])['items'])
        with patch('app.server.time.time',return_value=1800000040):
            row=self.store.commit(self.admin,{'update':[{'id':row['id'],'revision':row['revision'],'record':{**row,'createdAt':1,'statusUpdatedAt':1}}]})['records'][0]
        self.assertEqual(row['revision'],revision);self.assertEqual(len(self.store.history(row['id'])['items']),count)
        with patch('app.server.time.time',return_value=1800000050):
            row=self.store.commit(self.admin,{'update':[{'id':row['id'],'revision':row['revision'],'record':{**row,'amount':1300}}]})['records'][0]
        self.assertEqual(row['updatedAt'],1800000050);self.assertEqual(row['statusUpdatedAt'],1800000030);self.assertEqual(row['createdAt'],1800000000)

    def test_history_rolls_back_with_invalid_batch_and_stale_revision(self):
        row=self.store.commit(self.admin,{'insert':[RECORD]})['records'][0]
        stale=row['revision']
        self.store.commit(self.admin,{'update':[{'id':row['id'],'revision':stale,'record':{**row,'progressStage':1}}]})
        with self.store.connect() as db:count=db.execute('SELECT COUNT(*) FROM record_history').fetchone()[0]
        for change in [{'insert':[RECORD,{**RECORD,'quantity':-1}]},{'insert':[RECORD],'update':[{'id':row['id'],'revision':stale,'record':{**row,'notes':'冲突'}}]}]:
            with self.assertRaises(ApiError):self.store.commit(self.admin,change)
            with self.store.connect() as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM record_history').fetchone()[0],count)
        self.assertEqual(len(self.store.snapshot()['records']),1)

    def test_legacy_history_migration_preserves_original_record_and_times(self):
        original=json.dumps(RECORD,ensure_ascii=False)
        with self.store.connect() as db:
            db.execute('INSERT INTO records VALUES(?,?,5,?,?,?)',('DD-legacy',original,1700000000,1700000020,'old-editor'))
        migrated=Store(self.cfg);row=migrated.snapshot()['records'][0]
        self.assertEqual(row['createdAt'],1700000000);self.assertEqual(row['updatedAt'],1700000020)
        self.assertFalse(row['historyComplete']);self.assertIsNone(row['statusUpdatedAt'])
        events=migrated.history(row['id'])['items'];self.assertEqual(len(events),1);self.assertEqual(events[0]['kind'],'baseline')
        self.assertGreater(events[0]['at'],1700000020)
        with migrated.connect() as db:self.assertEqual(db.execute('SELECT value FROM records WHERE id=?',(row['id'],)).fetchone()[0],original)
        self.assertEqual(len(Store(self.cfg).history(row['id'])['items']),1)
        changed=migrated.commit(self.admin,{'update':[{'id':row['id'],'revision':row['revision'],'record':{**row,'progressStage':2}}]})['records'][0]
        self.assertIsNotNone(changed['statusUpdatedAt']);self.assertFalse(changed['historyComplete'])

    def test_history_pagination_retains_all_events_in_commit_order(self):
        row=self.store.commit(self.admin,{'insert':[RECORD]})['records'][0]
        for i in range(55):row=self.store.commit(self.admin,{'update':[{'id':row['id'],'revision':row['revision'],'record':{**row,'notes':str(i)}}]})['records'][0]
        first=self.store.history(row['id']);self.assertEqual(len(first['items']),50)
        second=self.store.history(row['id'],first['nextCursor']);self.assertEqual(len(second['items']),6);self.assertIsNone(second['nextCursor'])
        ids=[event['id'] for event in first['items']+second['items']]
        self.assertEqual(len(set(ids)),56);self.assertEqual(ids,sorted(ids,reverse=True))
        with self.assertRaises(ApiError):self.store.history(row['id'],0)
        with self.assertRaises(ApiError):self.store.history('missing')

    def test_online_backup_preserves_committed_records(self):
        self.store.commit(self.admin,{'insert':[RECORD,RECORD]})
        target=Path(self.temp.name)/'backup.sqlite3'
        backup(self.cfg.db_path,target)
        restored=Store(Config(target,'/settlement/','http://127.0.0.1:3010',SECRET))
        self.assertEqual(len(restored.snapshot()['records']),2)

    def test_new_database_uses_the_supplied_79_grids(self):
        cfg=Config(Path(self.temp.name)/'fresh.sqlite3','/settlement/','http://127.0.0.1:3010',SECRET)
        actual=Store(cfg).snapshot()
        self.assertTrue(actual['gridReal'])
        self.assertEqual({k:len(v) for k,v in actual['grids'].items()},{'武进':15,'新北':12,'天宁':7,'钟楼':6,'经开':6,'溧阳':13,'金坛':11,'战客':9})
        self.assertEqual(actual['grids']['武进'][0],'A武进-1湖塘网格')

    def test_legacy_demo_migration_preserves_user_records_and_prices(self):
        legacy={**SETTINGS,'grids':{'示例区县甲':['示例城东网格']},'gridReal':False,'prices':{'DingTalk A1':800,'DingTalk A1 pro':999,'DingTalk A2':''}}
        demo={**RECORD,'customer':'示例 · 历史演示客户','district':'示例区县甲','grid':'示例城东网格'}
        real={**demo,'customer':'用户录入客户'}
        with self.store.connect() as db:
            db.execute('UPDATE settings SET value=? WHERE id=1',(json.dumps(legacy),))
            for record_id,r in [('DEMO-legacy',demo),('DD-user-entered',real)]:
                db.execute('INSERT INTO records VALUES(?,?,1,0,0,?)',(record_id,json.dumps(r),'test'))
        migrated=Store(self.cfg).snapshot()
        self.assertEqual(len(migrated['grids']),8);self.assertEqual(migrated['prices']['DingTalk A1'],800)
        rows={r['id']:r for r in migrated['records']}
        self.assertIn(rows['DEMO-legacy']['district'],migrated['grids'])
        self.assertEqual(rows['DD-user-entered']['district'],'示例区县甲')
        self.assertEqual(len(rows),2)

    def test_sso_signature_expiry_audience_and_replay(self):
        token=mint_ticket(SECRET,'site-user','网站用户','operator')
        payload=verify_ticket(SECRET,token)
        self.store.create_session({'id':payload['sub'],'name':payload['name'],'role':payload['role']},payload)
        with self.assertRaises(ApiError):self.store.create_session({'id':'site-user','name':'网站用户','role':'operator'},payload)
        with self.assertRaises(ApiError):verify_ticket(SECRET,token+'x')
        with self.assertRaises(ApiError):verify_ticket(SECRET,mint_ticket(SECRET,'u','n',now=int(time.time())-120))

class HttpTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.cfg=Config(Path(self.temp.name)/'test.sqlite3','/mounted/module/','http://127.0.0.1:3010',SECRET,port=0)
        self.server=make_server(self.cfg)
        self.worker=threading.Thread(target=self.server.serve_forever,daemon=True);self.worker.start()
        self.cookie='';self.csrf=''

    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.worker.join();self.temp.cleanup()

    def request(self,path,method='GET',body=None,extra=None):
        headers={'Origin':self.cfg.origin,'X-Requested-With':'SettlementModule','Content-Type':'application/json'}
        if self.cookie:headers['Cookie']=self.cookie
        if self.csrf:headers['X-CSRF-Token']=self.csrf
        headers.update(extra or {})
        conn=http.client.HTTPConnection('127.0.0.1',self.server.server_address[1],timeout=5)
        conn.request(method,path,None if body is None else json.dumps(body),headers)
        response=conn.getresponse();raw=response.read();status=response.status;hs=dict(response.getheaders());conn.close()
        if raw and hs.get('Content-Type','').startswith('application/json'):raw=json.loads(raw)
        return status,raw,hs

    def login(self,role='admin'):
        status,value,headers=self.request(self.cfg.base+'api/sso/exchange','POST',{'ticket':mint_ticket(SECRET,'site-'+role,'测试用户',role)})
        self.assertEqual(status,200)
        self.cookie=headers['Set-Cookie'].split(';')[0];self.csrf=value['user']['csrf']
        return headers

    def test_subpath_health_static_and_login_gate(self):
        self.assertEqual(self.request('/api/state')[0],404)
        self.assertEqual(self.request(self.cfg.base+'api/state')[0],401)
        status,page,headers=self.request(self.cfg.base)
        self.assertEqual(status,200);self.assertIn(b'async function commit',page)
        self.assertIn('Content-Security-Policy',headers)
        self.assertEqual(self.request(self.cfg.base[:-1])[0],308)
        self.assertEqual(self.request(self.cfg.base+'api/demo-session','POST',{})[0],404)

    def test_embed_query_uses_subpath_and_preserves_login_and_frame_policy(self):
        status,page,headers=self.request(self.cfg.base+'?embed=1')
        self.assertEqual(status,200)
        self.assertIn(b'class="module-nav"',page)
        self.assertNotIn(b'<aside',page)
        self.assertIn("frame-ancestors 'self'",headers['Content-Security-Policy'])
        self.assertEqual(self.request(self.cfg.base+'api/state?embed=1')[0],401)

    def test_cookie_path_csrf_origin_and_server_storage(self):
        headers=self.login()
        self.assertIn('Path=/mounted/module/;',headers['Set-Cookie']);self.assertIn('HttpOnly',headers['Set-Cookie'])
        self.assertEqual(self.request(self.cfg.base+'api/commit','POST',{}, {'X-CSRF-Token':''})[0],403)
        self.assertEqual(self.request(self.cfg.base+'api/commit','POST',{}, {'Origin':'https://evil.invalid'})[0],403)
        self.assertEqual(self.request(self.cfg.base+'api/commit','POST',{'settings':SETTINGS,'settingsRevision':1})[0],200)
        self.assertEqual(self.request(self.cfg.base+'api/commit','POST',{'insert':[RECORD,RECORD]})[0],200)
        status,value,_=self.request(self.cfg.base+'api/state');self.assertEqual(status,200);self.assertEqual(len(value['records']),2)
        self.assertEqual(self.request(self.cfg.base+'api/logout','POST',{})[0],200)
        self.assertEqual(self.request(self.cfg.base+'api/state')[0],401)

    def test_record_history_requires_login_and_is_readable_to_viewers(self):
        self.assertEqual(self.request(self.cfg.base+'api/record-history/missing')[0],401)
        self.login()
        self.request(self.cfg.base+'api/commit','POST',{'settings':SETTINGS,'settingsRevision':1})
        status,state,_=self.request(self.cfg.base+'api/commit','POST',{'insert':[RECORD]})
        self.assertEqual(status,200);record=state['records'][0]
        path=self.cfg.base+'api/record-history/'+record['id']
        status,result,_=self.request(path);self.assertEqual(status,200);self.assertEqual(result['items'][0]['kind'],'import')
        self.assertEqual(self.request(path+'?before=bad')[0],422)
        self.assertEqual(self.request(self.cfg.base+'api/record-history/missing')[0],404)
        self.login('viewer')
        self.assertEqual(self.request(path)[0],200)
        self.assertEqual(self.request(self.cfg.base+'api/audit')[0],403)

    def test_viewer_cannot_write_or_read_audit(self):
        self.login('viewer')
        self.assertEqual(self.request(self.cfg.base+'api/state')[0],200)
        self.assertEqual(self.request(self.cfg.base+'api/commit','POST',{'insert':[RECORD]})[0],403)
        self.assertEqual(self.request(self.cfg.base+'api/audit')[0],403)

    def test_revocation_ticket_is_single_use_and_cannot_create_a_session(self):
        self.login('operator')
        revoke=mint_ticket(SECRET,'site-operator','主网站权限同步','viewer',audience=REVOCATION_AUDIENCE)
        status,value,_=self.request(self.cfg.base+'api/sso/revoke','POST',{'ticket':revoke})
        self.assertEqual(status,200)
        self.assertEqual(value['revoked'],1)
        self.assertEqual(self.request(self.cfg.base+'api/state')[0],401)
        self.assertEqual(self.request(self.cfg.base+'api/sso/revoke','POST',{'ticket':revoke})[0],401)
        self.assertEqual(self.request(self.cfg.base+'api/sso/exchange','POST',{'ticket':revoke})[0],401)

if __name__=='__main__':unittest.main(verbosity=2)

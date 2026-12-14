"""Shared settlement module. Python 3.13+, standard library only.

Production: run behind the existing website's HTTPS reverse proxy.
Demo: --demo is restricted to a loopback listener and a separate database.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import time
import uuid
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from contextlib import contextmanager
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT = Path(__file__).resolve().parent.parent
PRODUCTS = ('DingTalk A1', 'DingTalk A1 pro', 'DingTalk A2')
ROLES = ('admin', 'operator', 'viewer')
COOKIE = 'dt_settlement_session'
AUDIENCE = 'dingtalk-settlement'
REVOCATION_AUDIENCE = 'dingtalk-settlement-revoke'
MAX_BODY = 12 * 1024 * 1024
MAX_BATCH = 20000


class ApiError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message
        super().__init__(message)


def china_today():
    # Windows portable runtimes need no external tzdata dependency.
    from datetime import timedelta, timezone
    return datetime.now(timezone(timedelta(hours=8))).date().isoformat()


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def unb64(value):
    return base64.b64decode(value + '=' * (-len(value) % 4), altchars=b'-_', validate=True)


def mint_ticket(secret, user_id, name, role='operator', now=None, jti=None, audience=AUDIENCE):
    """Call only AFTER the main website has authenticated the current user."""
    now = int(time.time() if now is None else now)
    payload = {'sub': str(user_id), 'name': str(name), 'role': role,
               'aud': audience, 'iat': now, 'exp': now + 60,
               'jti': jti or str(uuid.uuid4())}
    encoded = b64(json.dumps(payload, separators=(',', ':'), ensure_ascii=False).encode())
    return encoded + '.' + b64(hmac.new(secret.encode(), encoded.encode(), hashlib.sha256).digest())


def verify_ticket(secret, token, now=None, audience=AUDIENCE):
    now = int(time.time() if now is None else now)
    try:
        if not secret or len(secret) < 32 or not isinstance(token, str) or len(token) > 8192:
            raise ValueError()
        encoded, signature = token.split('.')
        expected = hmac.new(secret.encode(), encoded.encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(expected, unb64(signature)):
            raise ValueError()
        p = json.loads(unb64(encoded))
        if (p.get('aud') != audience or p.get('role') not in ROLES
                or type(p.get('iat')) is not int or type(p.get('exp')) is not int
                or p['iat'] > now + 30 or p['exp'] <= now
                or p['exp'] - p['iat'] > 90 or p['exp'] <= p['iat']):
            raise ValueError()
        for key, maximum in [('sub', 128), ('name', 100), ('jti', 128)]:
            if not isinstance(p.get(key), str) or not 1 <= len(p[key]) <= maximum:
                raise ValueError()
        return p
    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
        raise ApiError(401, '网站登录凭证无效或已过期，请从主网站重新进入') from None


def load_env(path):
    if path.exists():
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                if re.fullmatch(r'[A-Z][A-Z0-9_]*', key):
                    os.environ.setdefault(key, value.strip().strip('"\''))


class Config:
    def __init__(self, db_path=None, base_path='/', origin='', secret='', demo=False, host='127.0.0.1', port=3010):
        if not re.fullmatch(r'/(?:[a-zA-Z0-9_-]+/)*', base_path):
            raise ValueError('APP_BASE_PATH 必须为 / 或 /settlement/ 这样的路径，以 / 结尾')
        if demo and host not in ('127.0.0.1', 'localhost', '::1'):
            raise ValueError('演示模式只能监听本机回环地址')
        if not demo:
            parsed = urlsplit(origin)
            if parsed.scheme not in ('http', 'https') or not parsed.netloc or parsed.path not in ('', '/') or parsed.query or parsed.fragment or parsed.username:
                raise ValueError('正式模式必须配置 APP_PUBLIC_ORIGIN，例如 https://www.example.com')
            if len(secret) < 32:
                raise ValueError('请先运行 python tools/init_config.py，生成 SSO_SHARED_SECRET')
        self.demo, self.base, self.origin, self.secret = demo, base_path, origin.rstrip('/'), secret
        self.host, self.port = host, port
        self.db_path = Path(db_path or ROOT / 'data' / ('demo.sqlite3' if demo else 'settlement.sqlite3'))
        self.cookie_secure = self.origin.startswith('https://')


def text(value, label, maximum=200, blank=False):
    if not isinstance(value, str) or len(value) > maximum or ('\x00' in value):
        raise ApiError(422, label + '格式不正确')
    value = value.strip()
    if not blank and not value:
        raise ApiError(422, label + '不能为空')
    return value


def money(value, label, blank=False):
    if blank and (value == '' or value is None):
        return ''
    if isinstance(value, bool) or not re.fullmatch(r'\d+(?:\.\d{1,2})?', str(value)):
        raise ApiError(422, label + '须为非负数，最多两位小数')
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount > Decimal('999999999999.99'):
            raise InvalidOperation()
        return float(amount)
    except InvalidOperation:
        raise ApiError(422, label + '超出范围') from None


def validate_settings(value):
    if not isinstance(value, dict) or not isinstance(value.get('grids'), dict):
        raise ApiError(422, '区县网格配置格式不正确')
    grids = {}
    if len(value['grids']) > 500:
        raise ApiError(422, '区县数量超过限制')
    total = 0
    for district, rows in value['grids'].items():
        district = text(district, '区县', 100)
        if not isinstance(rows, list) or not rows or len(rows) > 2000:
            raise ApiError(422, '每个区县须包含有效网格清单')
        names = [text(v, '网格', 100) for v in rows]
        if len(set(names)) != len(names) or district in grids:
            raise ApiError(422, '区县或网格重复')
        grids[district] = names
        total += len(names)
    if total > 20000:
        raise ApiError(422, '网格总数超过限制')
    deleted = value.get('deletedProducts', [])
    if not isinstance(deleted, list) or len(deleted)>5000:
        raise ApiError(422, '已删除产品清单格式不正确')
    deleted_names = [text(name, '产品名称', 100) for name in deleted]
    if any(name != original or re.search(r'[\x00-\x1f\x7f]', name) or name.lower() in ('__proto__','prototype','constructor') for name, original in zip(deleted_names, deleted)) or len({name.lower() for name in deleted_names}) != len(deleted_names):
        raise ApiError(422, '已删除产品名称格式不正确或重复')
    raw_prices = value.get('prices', {})
    if not isinstance(raw_prices, dict) or len(raw_prices) > 500:
        raise ApiError(422, '产品单价配置不正确，最多维护 500 个产品')
    prices = {p: money(raw_prices.get(p, 729 if p == PRODUCTS[0] else ''), '单价', True) for p in PRODUCTS if p not in deleted_names}
    seen = set()
    for original, price in raw_prices.items():
        name = text(original, '产品名称', 100)
        if name != original or re.search(r'[\x00-\x1f\x7f]', name) or name.lower() in ('__proto__', 'prototype', 'constructor'):
            raise ApiError(422, '产品名称格式不正确')
        if name.lower() in seen or any(name.lower() == p.lower() and name != p for p in PRODUCTS):
            raise ApiError(422, '产品名称重复')
        seen.add(name.lower())
        if name not in deleted_names:
            prices[name] = money(price, '单价', True)
    if len(prices) > 500:
        raise ApiError(422, '最多维护 500 个产品')
    return {'grids': grids, 'prices': prices, 'deletedProducts': deleted_names, 'gridReal': bool(value.get('gridReal', True))}


def validate_record(value, settings, retained_product=None):
    if not isinstance(value, dict):
        raise ApiError(422, '订购记录格式不正确')
    r = {k: text(value.get(k, ''), label, maximum, blank) for k, label, maximum, blank in [
        ('customer', '客户名称', 200, False), ('district', '区县', 100, False),
        ('grid', '网格', 100, False), ('manager', '客户经理', 100, False),
        ('product', '产品', 100, False), ('notes', '备注', 2000, True)]}
    active = (set(PRODUCTS) | set(settings.get('prices', {}))) - set(settings.get('deletedProducts', []))
    if r['product'] not in active and r['product'] != retained_product:
        raise ApiError(422, '产品已删除或不在可选清单中，请先维护产品清单')
    if r['grid'] not in settings['grids'].get(r['district'], []):
        raise ApiError(422, '区县与网格不对应，请先维护默认数据')
    quantity = value.get('quantity')
    if isinstance(quantity, bool) or not isinstance(quantity, (int, float)) or not math.isfinite(quantity) or quantity != int(quantity) or not 1 <= quantity <= 100000000:
        raise ApiError(422, '数量须为 1 至 100000000 的整数')
    r['quantity'] = int(quantity)
    r['amount'] = money(value.get('amount'), '订购金额')
    r['unitPrice'] = money(value.get('unitPrice', ''), '单价', True)
    r['historyImport'] = value.get('historyImport') is True
    stage = value.get('progressStage')
    if stage is not None:
        if type(stage) is not int or stage not in range(4):
            raise ApiError(422, '进度须为订购、出账、计提、结算中的一项')
        r['progressStage'] = stage
    today = china_today()
    for field in ('orderDate', 'billDate', 'accrualDate', 'settleDate'):
        d = text(value.get(field, ''), '日期', 10, True)
        if d:
            try:
                if date.fromisoformat(d).isoformat() != d or d > today:
                    raise ValueError()
            except ValueError:
                raise ApiError(422, '日期须为 yyyy-mm-dd 且不晚于今天') from None
        r[field] = d
    if not r['orderDate'] and not r['historyImport']:
        raise ApiError(422, '正常登记必须填写协议订购日期')
    dates = [r[k] for k in ('orderDate', 'billDate', 'accrualDate', 'settleDate') if r[k]]
    if dates != sorted(dates):
        raise ApiError(422, '实际日期须按订购、出账、计提、结算顺序填写')
    for level, field in enumerate(('billDate', 'accrualDate', 'settleDate'), 1):
        if r[field] and stage is not None and stage < level:
            raise ApiError(422, '当前进度与实际日期矛盾')
    if r['accrualDate']:
        if r['billDate']:
            y, m = map(int, r['billDate'][:7].split('-'))
            following = f'{y + (m == 12):04d}-{(m % 12) + 1:02d}'
            if r['accrualDate'][:7] < following:
                raise ApiError(422, '计提不得早于出账次月')
        elif stage is None or stage < 1:
            raise ApiError(422, '须先完成出账')
    if r['settleDate'] and not r['accrualDate'] and (stage is None or stage < 2):
        raise ApiError(422, '须先完成计提')
    return r


def record_phase(record):
    declared = record.get('progressStage', 0)
    if type(declared) is not int:
        declared = 0
    dated = 3 if record.get('settleDate') else 2 if record.get('accrualDate') else 1 if record.get('billDate') else 0
    return max(declared, dated)


def progress_signature(record):
    return (record_phase(record), *(record.get(k, '') for k in ('billDate', 'accrualDate', 'settleDate')))


class Store:
    def __init__(self, config):
        self.config = config
        config.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript('''
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY CHECK(id=1),value TEXT NOT NULL,revision INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY,value TEXT NOT NULL,revision INTEGER NOT NULL DEFAULT 1,created_at INTEGER NOT NULL,updated_at INTEGER NOT NULL,actor TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY,user_id TEXT NOT NULL,name TEXT NOT NULL,role TEXT NOT NULL,csrf TEXT NOT NULL,expires INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS tickets(jti TEXT PRIMARY KEY,expires INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,at INTEGER NOT NULL,actor TEXT NOT NULL,name TEXT NOT NULL,action TEXT NOT NULL,details TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS record_history(id INTEGER PRIMARY KEY AUTOINCREMENT,record_id TEXT NOT NULL,at INTEGER NOT NULL,actor TEXT NOT NULL,name TEXT NOT NULL,kind TEXT NOT NULL,details TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS record_history_record_id ON record_history(record_id,id);
                INSERT OR IGNORE INTO metadata VALUES('record_history_version','1');
                INSERT OR IGNORE INTO metadata VALUES('schema_version','1');
            ''')
            source_defaults = json.loads((ROOT / 'default-settings.json').read_text(encoding='utf-8'))
            defaults = validate_settings(source_defaults)
            db.execute('INSERT OR IGNORE INTO settings VALUES(1,?,1)', (json.dumps(defaults, ensure_ascii=False),))
            old = json.loads(db.execute('SELECT value FROM settings WHERE id=1').fetchone()['value'])
            legacy_names = {'示例区县甲', '示例区县乙', '示例区县丙'}
            if not old.get('grids') or (old.get('gridReal') is False and set(old['grids']).issubset(legacy_names)):
                # Only repair fictitious demo rows. Never guess the location of a user-created order.
                revised = {**old, 'grids': defaults['grids'], 'gridReal': True}
                db.execute('UPDATE settings SET value=?,revision=revision+1 WHERE id=1', (json.dumps(revised, ensure_ascii=False),))
                districts = list(defaults['grids'])
                index = 0
                for row in db.execute('SELECT id,value FROM records ORDER BY id').fetchall():
                    record = json.loads(row['value'])
                    if row['id'].startswith('DEMO-') and record.get('customer', '').startswith('示例') and record.get('district') in legacy_names:
                        district = districts[index % len(districts)]
                        record.update(district=district, grid=defaults['grids'][district][0])
                        db.execute('UPDATE records SET value=?,revision=revision+1 WHERE id=?', (json.dumps(record, ensure_ascii=False), row['id']))
                        index += 1
                db.execute("INSERT OR REPLACE INTO metadata VALUES('grid_source_sha256',?)", (source_defaults['sourceSha256'],))

            # Old created_at/updated_at are trustworthy; old status transitions were not captured.
            # A baseline marks the start of detailed tracking without inventing earlier history.
            db.execute("INSERT INTO record_history(record_id,at,actor,name,kind,details) SELECT r.id,?,'system','系统','baseline',? FROM records r WHERE NOT EXISTS(SELECT 1 FROM record_history h WHERE h.record_id=r.id)", (int(time.time()), json.dumps({'note': '旧记录从本次升级开始留存操作明细；此前状态修改时间未记录。'}, ensure_ascii=False)))

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.config.db_path, timeout=20)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA busy_timeout=20000')
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def record_rows(db, record_id=None):
        query = """SELECT r.*, h.status_at, h.tracked_since, h.history_complete FROM records r LEFT JOIN
            (SELECT record_id,MAX(CASE WHEN kind='progress' THEN at END) AS status_at,
                MIN(at) AS tracked_since,MAX(CASE WHEN kind IN ('register','import','demo') THEN 1 ELSE 0 END) AS history_complete
                FROM record_history GROUP BY record_id) h ON h.record_id=r.id"""
        args = ()
        if record_id is not None:
            query += ' WHERE r.id=?'
            args = (record_id,)
        query += ' ORDER BY r.created_at DESC,r.id'
        return [{**json.loads(row['value']), 'id': row['id'], 'revision': row['revision'],
                 'createdAt': row['created_at'], 'updatedAt': row['updated_at'], 'statusUpdatedAt': row['status_at'],
                 'historyTrackedSince': row['tracked_since'], 'historyComplete': bool(row['history_complete'])}
                for row in db.execute(query, args)]

    def snapshot(self):
        with self.connect() as db:
            db.execute('BEGIN')
            settings = db.execute('SELECT value,revision FROM settings WHERE id=1').fetchone()
            return {**json.loads(settings['value']), 'settingsRevision': settings['revision'], 'records': self.record_rows(db)}

    @staticmethod
    def append_history(db, user, record_id, at, kind, details):
        db.execute('INSERT INTO record_history(record_id,at,actor,name,kind,details) VALUES(?,?,?,?,?,?)',
                   (record_id, at, user['id'], user['name'], kind, json.dumps(details, ensure_ascii=False)))

    def history(self, record_id, before=None):
        if before is not None and (type(before) is not int or before <= 0):
            raise ApiError(422, '操作记录分页参数不正确')
        with self.connect() as db:
            db.execute('BEGIN')
            rows = self.record_rows(db, record_id)
            if not rows:
                raise ApiError(404, '订购记录不存在')
            query, args = 'SELECT * FROM record_history WHERE record_id=?', [record_id]
            if before is not None:
                query += ' AND id<?'
                args.append(before)
            found = db.execute(query+' ORDER BY id DESC LIMIT 51', args).fetchall()
            items = [{**dict(row), 'details': json.loads(row['details'])} for row in found[:50]]
            return {'record': rows[0], 'items': items, 'nextCursor': items[-1]['id'] if len(found)>50 else None}

    def create_session(self, user, ticket=None):
        token, csrf, now = secrets.token_urlsafe(32), secrets.token_urlsafe(32), int(time.time())
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('DELETE FROM sessions WHERE expires<=?', (now,))
            db.execute('DELETE FROM tickets WHERE expires<=?', (now,))
            if ticket:
                try:
                    db.execute('INSERT INTO tickets VALUES(?,?)', (ticket['jti'], ticket['exp']))
                except sqlite3.IntegrityError:
                    raise ApiError(401, '该登录凭证已使用，请从主网站重新进入') from None
            db.execute('INSERT INTO sessions VALUES(?,?,?,?,?,?)', (hashlib.sha256(token.encode()).hexdigest(), user['id'], user['name'], user['role'], csrf, now + 8 * 3600))
            self.audit(db, user, 'session.start', {'mode': 'demo' if self.config.demo else 'sso'})
        return token, csrf

    def revoke_sessions(self, user_id, ticket):
        now = int(time.time())
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('DELETE FROM sessions WHERE expires<=?', (now,))
            db.execute('DELETE FROM tickets WHERE expires<=?', (now,))
            try:
                db.execute('INSERT INTO tickets VALUES(?,?)', (ticket['jti'], ticket['exp']))
            except sqlite3.IntegrityError:
                raise ApiError(401, '该权限同步凭证已使用，请重新签发') from None
            revoked = db.execute('DELETE FROM sessions WHERE user_id=?', (user_id,)).rowcount
            self.audit(db, {'id': 'main-site', 'name': '主网站'}, 'session.revoke', {'user_id': user_id, 'revoked': revoked})
        return revoked

    def session(self, token):
        with self.connect() as db:
            row = db.execute('SELECT * FROM sessions WHERE token_hash=? AND expires>?', (hashlib.sha256(token.encode()).hexdigest(), int(time.time()))).fetchone()
        if not row:
            raise ApiError(401, '登录已过期，请从主网站重新进入')
        return {'id': row['user_id'], 'name': row['name'], 'role': row['role'], 'csrf': row['csrf']}

    @staticmethod
    def audit(db, user, action, details):
        db.execute('INSERT INTO audit(at,actor,name,action,details) VALUES(?,?,?,?,?)', (int(time.time()), user['id'], user['name'], action, json.dumps(details, ensure_ascii=False)))

    def commit(self, user, changes):
        if user['role'] == 'viewer':
            raise ApiError(403, '当前账号为只读权限')
        if not isinstance(changes, dict) or set(changes) - {'insert', 'update', 'settings', 'settingsRevision'}:
            raise ApiError(422, '提交格式不正确')
        inserts, updates = changes.get('insert', []), changes.get('update', [])
        if not isinstance(inserts, list) or not isinstance(updates, list) or len(inserts) + len(updates) > MAX_BATCH:
            raise ApiError(422, '单次最多处理 20,000 条记录')
        if len({u.get('id') for u in updates if isinstance(u, dict)}) != len(updates):
            raise ApiError(422, '更新编号重复或格式不正确')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            current = db.execute('SELECT * FROM settings WHERE id=1').fetchone()
            settings = json.loads(current['value'])
            if 'settings' in changes:
                if user['role'] != 'admin':
                    raise ApiError(403, '仅管理员可修改默认数据')
                if changes.get('settingsRevision') != current['revision']:
                    raise ApiError(409, '默认数据已被其他人更新，请刷新后重新修改')
                incoming = changes['settings']
                if isinstance(incoming, dict) and 'deletedProducts' not in incoming:
                    incoming = {**incoming, 'deletedProducts': settings.get('deletedProducts', [])}
                settings = validate_settings(incoming)
                for row in db.execute('SELECT value FROM records'):
                    r = json.loads(row['value'])
                    if r['product'] not in settings['prices'] and r['product'] not in settings['deletedProducts']:
                        raise ApiError(422, '删除在用产品时须保留删除标记，已有订购不能被移除')
                    if r['grid'] not in settings['grids'].get(r['district'], []):
                        raise ApiError(422, '新清单不能移除已被订购记录使用的区县或网格')
                db.execute('UPDATE settings SET value=?,revision=revision+1 WHERE id=1', (json.dumps(settings, ensure_ascii=False),))
            now, new_ids, updated_ids = int(time.time()), [], []
            for index, value in enumerate(inserts):
                try:
                    r = validate_record(value, settings)
                except ApiError as e:
                    raise ApiError(e.status, f'新增第 {index+1} 条：{e.message}') from None
                record_id = 'DD-' + uuid.uuid4().hex
                db.execute('INSERT INTO records VALUES(?,?,1,?,?,?)', (record_id, json.dumps(r, ensure_ascii=False), now, now, user['id']))
                self.append_history(db, user, record_id, now, 'import' if r['historyImport'] else 'register',
                                    {'stage': record_phase(r), 'product': r['product'], 'quantity': r['quantity'], 'amount': r['amount'], 'orderDate': r['orderDate']})
                new_ids.append(record_id)
            for change in updates:
                old = db.execute('SELECT * FROM records WHERE id=?', (change.get('id'),)).fetchone()
                if old is None or old['revision'] != change.get('revision'):
                    raise ApiError(409, '该订购已被其他人修改，请刷新后重新编辑；本次修改均未保存')
                previous = json.loads(old['value'])
                r = validate_record(change.get('record'), settings, previous['product'])
                edits = [{'field': key, 'before': previous.get(key, False if key=='historyImport' else ''), 'after': value}
                         for key, value in r.items() if key!='progressStage' and previous.get(key, False if key=='historyImport' else '') != value]
                old_stage, new_stage = record_phase(previous), record_phase(r)
                if old_stage != new_stage:
                    edits.append({'field': 'progressStage', 'before': old_stage, 'after': new_stage})
                if not edits:
                    continue
                is_progress = progress_signature(previous) != progress_signature(r)
                cursor = db.execute('UPDATE records SET value=?,revision=revision+1,updated_at=?,actor=? WHERE id=? AND revision=?', (json.dumps(r, ensure_ascii=False), now, user['id'], change.get('id'), change.get('revision')))
                if cursor.rowcount != 1:
                    raise ApiError(409, '该订购已被其他人修改，请刷新后重新编辑；本次修改均未保存')
                updated_ids.append(change['id'])
                self.append_history(db, user, change['id'], now, 'progress' if is_progress else 'edit',
                                    {'changes': edits, 'beforeStage': old_stage, 'afterStage': new_stage})
            if new_ids or updated_ids or 'settings' in changes:
                self.audit(db, user, 'data.commit', {'inserted': len(new_ids), 'updated': len(updated_ids), 'settings': 'settings' in changes, 'new_ids': new_ids[:100], 'updated_ids': updated_ids[:100]})
        return self.snapshot()

    def seed_demo(self):
        with self.connect() as db:
            if db.execute("SELECT value FROM metadata WHERE key='demo_seeded'").fetchone():
                return
            sample = json.loads((ROOT / 'demo-seed.json').read_text(encoding='utf-8'))
            db.execute('UPDATE settings SET value=?,revision=revision+1 WHERE id=1', (json.dumps(sample['settings'], ensure_ascii=False),))
            now = int(time.time())
            for value in sample['records']:
                r = validate_record(value, sample['settings'])
                record_id = 'DEMO-'+uuid.uuid4().hex
                db.execute('INSERT INTO records VALUES(?,?,1,?,?,?)', (record_id, json.dumps(r, ensure_ascii=False), now, now, 'demo'))
                self.append_history(db, {'id': 'demo', 'name': '演示数据初始化'}, record_id, now, 'demo',
                                    {'stage': record_phase(r), 'product': r['product'], 'quantity': r['quantity'], 'amount': r['amount'], 'orderDate': r['orderDate']})
            db.execute("INSERT INTO metadata VALUES('demo_seeded','1')")


class Handler(BaseHTTPRequestHandler):
    server_version = 'SettlementModule'
    protocol_version = 'HTTP/1.1'

    def log_message(self, fmt, *args):
        # Do not record SSO request payloads, cookies or query strings.
        print(f'{self.log_date_time_string()} {self.command} {urlsplit(self.path).path} {args[1] if len(args)>1 else ""}', flush=True)

    def output(self, status, data=b'', kind='application/json; charset=utf-8', headers=None):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'same-origin')
        self.send_header('X-Frame-Options', 'SAMEORIGIN')
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    @property
    def config(self):
        return self.server.config

    def path_part(self):
        path = urlsplit(self.path).path
        if not path.startswith(self.config.base):
            raise ApiError(404, '页面不存在')
        return path[len(self.config.base):]

    def token(self):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get('Cookie', ''))
        except Exception:
            raise ApiError(401, '请先登录') from None
        return cookie[COOKIE].value if COOKIE in cookie else ''

    def user(self, write=False):
        user = self.server.store.session(self.token())
        if write and not hmac.compare_digest(self.headers.get('X-CSRF-Token', ''), user['csrf']):
            raise ApiError(403, '请求校验失败，请刷新页面')
        return user

    def body(self):
        if self.headers.get('Origin', '').rstrip('/') != self.config.origin or self.headers.get('X-Requested-With') != 'SettlementModule':
            raise ApiError(403, '仅允许来自本网站的请求')
        if self.headers.get_content_type() != 'application/json' or self.headers.get('Transfer-Encoding'):
            raise ApiError(415, '请使用 JSON 请求')
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= MAX_BODY:
                raise ApiError(413, '请求内容过大或为空')
            value = json.loads(self.rfile.read(length), parse_constant=lambda v: (_ for _ in ()).throw(ValueError(v)))
            if not isinstance(value, dict):
                raise ValueError()
            return value
        except (ValueError, UnicodeError):
            raise ApiError(400, 'JSON 格式不正确') from None

    def do_GET(self):
        try:
            path = urlsplit(self.path).path
            if self.config.base != '/' and path == self.config.base[:-1]:
                return self.output(308, b'', headers={'Location': self.config.base})
            part = self.path_part()
            if part == 'api/health':
                with self.server.store.connect() as db:
                    db.execute('SELECT 1').fetchone()
                return self.output(200, {'ok': True, 'version': '2.6.0', 'demo': self.config.demo})
            if part == 'api/session':
                return self.output(200, {'user': self.user(), 'demo': self.config.demo, 'basePath': self.config.base})
            if part == 'api/state':
                self.user()
                return self.output(200, self.server.store.snapshot())
            if part.startswith('api/record-history/'):
                self.user()
                cursor = parse_qs(urlsplit(self.path).query).get('before', [None])[0]
                if cursor is not None and not re.fullmatch(r'[0-9]{1,18}', cursor):
                    raise ApiError(422, '操作记录分页参数不正确')
                return self.output(200, self.server.store.history(part[len('api/record-history/'):], None if cursor is None else int(cursor)))
            if part == 'api/audit':
                if self.user()['role'] != 'admin':
                    raise ApiError(403, '仅管理员可查看操作日志')
                with self.server.store.connect() as db:
                    rows = [dict(r) for r in db.execute('SELECT id,at,name,action,details FROM audit ORDER BY id DESC LIMIT 100')]
                return self.output(200, {'items': rows})
            if part in ('', 'index.html'):
                html = (ROOT / 'public' / 'index.html').read_text(encoding='utf-8')
                nonce = secrets.token_urlsafe(24)
                html = html.replace('<script>', '<script nonce="'+nonce+'">')
                policy = "default-src 'self'; script-src 'nonce-"+nonce+"'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'self'; base-uri 'self'; object-src 'none'; form-action 'self'"
                return self.output(200, html.encode(), 'text/html; charset=utf-8', {'Content-Security-Policy': policy})
            raise ApiError(404, '页面不存在')
        except ApiError as e:
            self.output(e.status, {'error': e.message})
        except Exception:
            self.output(500, {'error': '服务暂时不可用，请联系管理员查看服务器日志'})

    def do_POST(self):
        try:
            value, part = self.body(), self.path_part()
            if part == 'api/sso/revoke':
                ticket = verify_ticket(self.config.secret, value.get('ticket'), audience=REVOCATION_AUDIENCE)
                revoked = self.server.store.revoke_sessions(ticket['sub'], ticket)
                return self.output(200, {'ok': True, 'revoked': revoked})
            if part in ('api/sso/exchange', 'api/demo-session'):
                if part == 'api/demo-session':
                    if not self.config.demo:
                        raise ApiError(404, '接口不存在')
                    role = value.get('role', 'admin')
                    if role not in ROLES:
                        raise ApiError(422, '演示角色不正确')
                    user, ticket = {'id': 'demo-'+role, 'name': {'admin': '演示管理员', 'operator': '演示业务人员', 'viewer': '演示只读用户'}[role], 'role': role}, None
                else:
                    ticket = verify_ticket(self.config.secret, value.get('ticket'))
                    user = {'id': ticket['sub'], 'name': ticket['name'], 'role': ticket['role']}
                token, csrf = self.server.store.create_session(user, ticket)
                cookie = f'{COOKIE}={token}; Path={self.config.base}; HttpOnly; SameSite=Strict; Max-Age=28800' + ('; Secure' if self.config.cookie_secure else '')
                return self.output(200, {'user': {**user, 'csrf': csrf}, 'demo': self.config.demo}, headers={'Set-Cookie': cookie})
            user = self.user(True)
            if part == 'api/logout':
                with self.server.store.connect() as db:
                    db.execute('DELETE FROM sessions WHERE token_hash=?', (hashlib.sha256(self.token().encode()).hexdigest(),))
                cookie = f'{COOKIE}=; Path={self.config.base}; HttpOnly; SameSite=Strict; Max-Age=0' + ('; Secure' if self.config.cookie_secure else '')
                return self.output(200, {'ok': True}, headers={'Set-Cookie': cookie})
            if part == 'api/commit':
                return self.output(200, self.server.store.commit(user, value))
            raise ApiError(404, '接口不存在')
        except ApiError as e:
            self.close_connection = True
            self.output(e.status, {'error': e.message})
        except (sqlite3.Error, OSError):
            self.close_connection = True
            self.output(503, {'error': '数据写入失败或数据库忙，请稍后重试；本次事务未提交'})
        except Exception:
            self.close_connection = True
            self.output(500, {'error': '服务错误，本次操作未完成'})


def make_server(config):
    server = ThreadingHTTPServer((config.host, config.port), Handler)
    server.daemon_threads = True
    server.config, server.store = config, Store(config)
    if config.demo:
        server.store.seed_demo()
        if not config.origin:
            config.origin = f'http://127.0.0.1:{server.server_address[1]}'
    return server


def main():
    load_env(ROOT / '.env')
    parser = argparse.ArgumentParser(description='钉钉结算模块')
    parser.add_argument('--demo', action='store_true', help='仅本机演示，使用独立数据库')
    parser.add_argument('--host')
    parser.add_argument('--port', type=int)
    parser.add_argument('--data-dir')
    parser.add_argument('--open-browser', action='store_true')
    args = parser.parse_args()
    demo = args.demo
    host = args.host or ('127.0.0.1' if demo else os.getenv('APP_HOST', '127.0.0.1'))
    port = args.port if args.port is not None else int(os.getenv('APP_PORT', '3010'))
    data_dir = Path(args.data_dir or os.getenv('APP_DATA_DIR', str(ROOT / 'data')))
    cfg = Config(data_dir / ('demo.sqlite3' if demo else 'settlement.sqlite3'), '/' if demo else os.getenv('APP_BASE_PATH', '/settlement/'), '' if demo else os.getenv('APP_PUBLIC_ORIGIN', ''), os.getenv('SSO_SHARED_SECRET', ''), demo, host, port)
    server = make_server(cfg)
    url = f'http://127.0.0.1:{server.server_address[1]}{cfg.base}'
    print(f'Local: {url}', flush=True)
    print('Demo data only. Close this window or press Ctrl+C to stop.' if demo else 'Production module: enter through the main website SSO.', flush=True)
    if args.open_browser:
        import webbrowser
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()

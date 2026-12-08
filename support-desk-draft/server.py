"""Standalone internal edition. The previously published static prototype is independent."""
import getpass
import json
import os
import re
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import click
from flask import Flask, abort, g, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

ROOT = Path(__file__).resolve().parent
GRID_FILE = ROOT / "grid-directory.json"
app = Flask(__name__, static_folder=str(ROOT / "dist"), static_url_path="")
app.config.update(
    SECRET_KEY=os.environ.get("SUPPORT_DESK_SECRET"),
    MAX_CONTENT_LENGTH=128 * 1024,
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    SESSION_COOKIE_NAME="supportdesk",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("SUPPORT_DESK_HTTPS", "1") != "0",
)
DB = Path(os.environ.get("SUPPORT_DESK_DB", ROOT / "instance" / "desk.sqlite3"))
platform_identity = None
platform_directory = None
SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
  id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('admin','support','requester')), name TEXT NOT NULL,
  phone TEXT NOT NULL, org TEXT NOT NULL, grid TEXT NOT NULL, team TEXT NOT NULL DEFAULT '',
  skills TEXT NOT NULL DEFAULT '[]', products TEXT NOT NULL DEFAULT '[]',
  bio TEXT NOT NULL DEFAULT '', available INTEGER NOT NULL DEFAULT 1,
  session_version INTEGER NOT NULL DEFAULT 1, must_change INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS orders (
  id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES accounts(id), assignee TEXT REFERENCES accounts(id),
  status TEXT NOT NULL, payload TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS auth_attempts (login_key TEXT NOT NULL, at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS auth_attempts_lookup ON auth_attempts(login_key,at);
CREATE INDEX IF NOT EXISTS orders_owner ON orders(owner);
CREATE INDEX IF NOT EXISTS orders_assignee ON orders(assignee);
"""


def db():
    if "db" not in g:
        DB.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        g.db = sqlite3.connect(DB, timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db


@app.teardown_appcontext
def close(_):
    if "db" in g:
        g.db.close()


def directory():
    if platform_directory:
        return platform_directory()
    return json.loads(GRID_FILE.read_text(encoding="utf-8"))


def text(data, key, limit=200, required=True):
    value = data.get(key, "")
    if not isinstance(value, str) or len(value.strip()) > limit or (required and not value.strip()):
        abort(400, f"请检查字段：{key}")
    return value.strip()


def password(data):
    p = data.get("password")
    if not isinstance(p, str) or not 10 <= len(p) <= 128 or not p.strip():
        abort(400, "密码须为 10–128 个字符")
    return p


def region(data, optional_grid):
    org, grid = text(data, "org"), text(data, "grid", required=not optional_grid)
    lookup = directory()
    if org not in lookup or (grid and grid not in lookup[org]):
        abort(400, "请选择有效的区县和所属网格")
    return org, grid


def new_account(data, role, temporary=False):
    username = text(data, "username", 32).lower()
    if not re.fullmatch(r"[a-z0-9_.-]{3,32}", username):
        abort(400, "账号为 3–32 位英文字母、数字、点、横线或下划线")
    org, grid = region(data, True)
    name, phone = text(data, "name", 50), text(data, "phone", 32)
    if not re.fullmatch(r"[+\d() -]{5,32}", phone):
        abort(400, "请填写有效的联系电话")
    hashed = generate_password_hash(password(data))
    try:
        with db():
            db().execute("INSERT INTO accounts(id,username,password_hash,role,name,phone,org,grid,team,must_change) VALUES (?,?,?,?,?,?,?,?,?,?)",
                         (secrets.token_hex(16),username,hashed,role,name,phone,org,grid,text(data,"team",100,role=="support"),int(temporary)))
    except sqlite3.IntegrityError:
        abort(409, "该账号已存在")


def me(*roles, allow_temporary=False):
    row = current_account()
    if row is None:
        abort(401, "请先登录")
    if row["must_change"] and not allow_temporary:
        abort(403, "请先修改临时密码")
    if roles and row["role"] not in roles:
        abort(403, "无权执行此操作")
    return row


def current_account():
    if "support_account" not in g:
        if request.headers.get("X-Desk-Platform") == "1" and platform_identity:
            g.support_account = linked_account(force=True)
            return g.support_account
        ident = session.get("uid")
        row = db().execute("SELECT * FROM accounts WHERE id=?", (ident,)).fetchone() if ident else None
        if not row or row["session_version"] != session.get("version") or row["role"]=="support" or (platform_identity and row["role"]=="admin"):
            session.pop("uid", None)
            session.pop("version", None)
            row = linked_account()
        g.support_account = row
    return g.support_account


def linked_account(force=False):
    if not platform_identity or (not force and session.get("skip_platform")):
        return None
    u = platform_identity()
    if not u:
        return None
    ident = "platform-" + str(u["id"])
    account_role = "admin" if u["role"] == "city" else "requester"
    phone = u["username"] if re.fullmatch(r"1\d{10}", u["username"]) else ""
    values = (ident, "platform:" + u["username"], account_role, u["display_name"], phone,
              u["organization_name"], u["grid_name"] or "")
    row = db().execute("SELECT * FROM accounts WHERE id=?", (ident,)).fetchone()
    if row is None or tuple(row[k] for k in ("id","username","role","name","phone","org","grid")) != values:
        with db():
            db().execute("""INSERT INTO accounts(id,username,role,name,phone,org,grid,password_hash)
                VALUES (?,?,?,?,?,?,?,'!') ON CONFLICT(id) DO UPDATE SET username=excluded.username,
                role=excluded.role,name=excluded.name,phone=excluded.phone,org=excluded.org,grid=excluded.grid""", values)
        row = db().execute("SELECT * FROM accounts WHERE id=?", (ident,)).fetchone()
    return row


def public_account(row):
    result = {k:row[k] for k in ("id","username","role","name","phone","org","grid","team","must_change")}
    result["linked"] = row["id"].startswith("platform-")
    if result["linked"]:
        result["username"] = result["username"].removeprefix("platform:")
    return result


@app.before_request
def guard():
    if request.path.startswith("/api/") and request.method not in ("GET","HEAD","OPTIONS"):
        if not request.is_json or request.headers.get("X-Desk-Request") != "1":
            abort(403, "请求校验失败")
        if not isinstance(request.get_json(silent=True), dict):
            abort(400, "请求数据无效")


@app.after_request
def protect(resp):
    if request.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    return resp


@app.errorhandler(400)
@app.errorhandler(401)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(409)
@app.errorhandler(413)
@app.errorhandler(429)
def error(exc):
    return jsonify(error=exc.description), exc.code


@app.get("/")
def index():
    if request.args.get("platform")=="1" and not session.get("uid") and platform_identity and platform_identity():
        session.pop("skip_platform",None)
    return app.send_static_file("index.html")


@app.get("/api/directory")
def regions():
    return jsonify(directory())


@app.post("/api/register")
def register():
    throttle("register")
    new_account(request.get_json(), "requester")
    return jsonify(ok=True)


def throttle(key):
    key += ":" + (request.remote_addr or "unknown")
    stamp = int(datetime.now(timezone.utc).timestamp())
    with db():
        db().execute("BEGIN IMMEDIATE")
        db().execute("DELETE FROM auth_attempts WHERE at<?",(stamp-900,))
        if db().execute("SELECT COUNT(*) FROM auth_attempts WHERE login_key=?",(key,)).fetchone()[0] >= 25:
            abort(429, "尝试过多，请稍后再试")
        db().execute("INSERT INTO auth_attempts VALUES (?,?)",(key,stamp))


@app.post("/api/login")
def login():
    throttle("login")
    d=request.get_json()
    row=db().execute("SELECT * FROM accounts WHERE username=?",(text(d,"username",32).lower(),)).fetchone()
    supplied=d.get("password","")
    if (not isinstance(supplied,str) or len(supplied)>128 or not row or row["id"].startswith("platform-")
            or row["role"]=="support" or (platform_identity and row["role"]=="admin")
            or not check_password_hash(row["password_hash"],supplied)):
        abort(401,"账号或密码不正确")
    if not app.secret_key or len(app.secret_key)<32:
        abort(403,"请先配置工作台的会话密钥")
    session.clear()
    session.update(uid=row["id"],version=row["session_version"],permanent=True)
    return jsonify(public_account(row))


@app.post("/api/logout")
def logout():
    session.clear()
    session["skip_platform"]=True
    return jsonify(ok=True)


@app.get("/api/me")
def who():
    return jsonify(public_account(me(allow_temporary=True)))


@app.get("/api/bootstrap")
def bootstrap():
    row = current_account()
    result = {"directory": directory(), "current": public_account(row) if row else None,
              "people": [], "tickets": [], "accounts": [], "tickets_loaded": False}
    if row and not row["must_change"]:
        result["people"] = people().get_json()
        if row["role"] != "requester" or request.args.get("view") == "mine":
            result["tickets"] = tickets().get_json()
            result["tickets_loaded"] = True
        if row["role"] == "admin" and request.args.get("view") == "accounts":
            result["accounts"] = accounts().get_json()
    return jsonify(result)


@app.post("/api/password")
def change_password():
    u=me(allow_temporary=True);d=request.get_json()
    if u["id"].startswith("platform-"):
        abort(403,"请在商机平台修改密码")
    old=d.get("current","")
    if not isinstance(old,str) or len(old)>128 or not check_password_hash(u["password_hash"],old):
        abort(400,"当前密码不正确")
    new=password(d)
    if new==old:
        abort(400,"新密码不能与当前密码相同")
    with db():
        db().execute("UPDATE accounts SET password_hash=?,must_change=0,session_version=session_version+1 WHERE id=?",(generate_password_hash(new),u["id"]))
    session.clear()
    return jsonify(ok=True)


@app.get("/api/accounts")
def accounts():
    me("admin")
    return jsonify([public_account(r) for r in db().execute("SELECT * FROM accounts WHERE role!='support' ORDER BY role,username")])


@app.post("/api/accounts")
def add_account():
    me("admin")
    abort(403,"市公司管理员由原商机平台管理，支撑人员只需在人员库录入")


@app.post("/api/accounts/<ident>/reset")
def reset(ident):
    u=me("admin")
    if ident.startswith("platform-"):
        abort(403,"商机平台账号请在原平台重置")
    if ident==u["id"]:
        abort(400,"请在修改密码入口修改自己的密码")
    hashed=generate_password_hash(password(request.get_json()))
    with db():
        if not db().execute("UPDATE accounts SET password_hash=?,must_change=1,session_version=session_version+1 WHERE id=? AND role='requester'",(hashed,ident)).rowcount:
            abort(404,"账号不存在")
    return jsonify(ok=True)


def strings(data,key):
    arr=data.get(key,[])
    if not isinstance(arr,list) or len(arr)>25 or any(not isinstance(x,str) or not x.strip() or len(x)>100 for x in arr):
        abort(400,"请检查选项")
    return list(dict.fromkeys(x.strip() for x in arr))


@app.get("/api/people")
def people():
    u=me()
    rows=db().execute("SELECT * FROM accounts WHERE role='support' ORDER BY name")
    return jsonify([dict(id=r["id"],name=r["name"],team=r["team"],skills=json.loads(r["skills"]),
                         products=json.loads(r["products"]),bio=r["bio"],active=bool(r["available"]),
                         **({"phone":r["phone"]} if u["role"]=="admin" else {}))
                    for r in rows if r["available"] or u["role"]=="admin"])


@app.post("/api/people/<ident>")
def edit_person(ident):
    me("admin");d=request.get_json()
    fields = (text(d,"name",50),text(d,"team",100),text(d,"phone",32),json.dumps(strings(d,"skills")),
              json.dumps(strings(d,"products")),text(d,"bio",500,False),int(d.get("active") is True))
    with db():
        if ident=="new":
            ident=secrets.token_hex(16)
            db().execute("""INSERT INTO accounts(id,username,password_hash,role,org,grid,name,team,phone,skills,products,bio,available)
                VALUES (?,?,'!','support','','',?,?,?,?,?,?,?)""",(ident,"staff:"+ident,*fields))
        else:
            count=db().execute("""UPDATE accounts SET name=?,team=?,phone=?,skills=?,products=?,bio=?,available=?
                WHERE id=? AND role='support'""",(*fields,ident)).rowcount
            if not count: abort(404,"支撑人员不存在")
    return jsonify(ok=True)


def utc():
    return datetime.now(timezone.utc).isoformat()


def time_pair(data):
    values=[text(data,k,16) for k in ("time","end")]
    try:
        start,end=(datetime.strptime(v,"%Y-%m-%dT%H:%M") for v in values)
    except ValueError:
        abort(400,"请填写有效的开始和结束时间")
    if end<=start: abort(400,"结束时间须晚于开始时间")
    return values


@app.get("/api/tickets")
def tickets():
    u=me("admin","requester")
    sql={"admin":("",()),"requester":(" WHERE owner=?",(u["id"],))}
    scope,args=sql[u["role"]]
    out=[]
    for row in db().execute("SELECT * FROM orders"+scope+" ORDER BY rowid DESC",args):
        t=json.loads(row["payload"])
        t["revision"]=row["revision"]
        t["is_mine"]=row["owner"]==u["id"]
        if u["role"]=="requester":
            t.pop("completion",None)
            if t["status"] not in ("已安排","已完成"):
                t.pop("assignment",None)
        out.append(t)
    return jsonify(out)


@app.post("/api/tickets")
def submit():
    u=me("admin","requester");d=request.get_json()
    org,grid=region(d,False);start,end=time_pair(d)
    t={k:text(d,k,maxlen) for k,maxlen in (("client",200),("cat",40),("people",500),("detail",3500),("goal",1500),("flex",20),("mode",10),("priority",10))}
    for k,choices in {"cat":("需求对接","解决方案","AI培训","产品演示","测试及部署","其他"),"mode":("现场","线上"),"priority":("普通","加急"),"flex":("时间已定","可协调")}.items():
        if t[k] not in choices: abort(400,"请重新选择："+k)
    contact_phone = text(d,"contact_phone",32,False) or u["phone"]
    if not re.fullmatch(r"[+\d() -]{5,32}", contact_phone):
        abort(400,"请填写有效的联系电话")
    t.update(org=org,grid=grid,time=start,end=end,requester=u["name"],phone=contact_phone,
             products=strings(d,"products"),notes=text(d,"notes",2500,False),attachment=text(d,"attachment",240,False),
             location=text(d,"location",500,t["mode"]=="现场"),urgentReason=text(d,"urgentReason",500,t["priority"]=="加急"))
    if not t["products"]: abort(400,"请输入或选择支撑产品")
    preferred=text(d,"preferred",40,False)
    if preferred and not db().execute("SELECT 1 FROM accounts WHERE id=? AND role='support' AND available=1",(preferred,)).fetchone():
        abort(400,"期望人员暂不可安排")
    ident="ZC-"+datetime.now(timezone(timedelta(hours=8))).strftime("%Y%m%d")+"-"+secrets.token_hex(5).upper()
    stamp=utc()
    t.update(id=ident,preferred=preferred,created=stamp,status="待调度",history=[{"text":"申请人提交工单","at":stamp}])
    with db():
        db().execute("INSERT INTO orders(id,owner,status,payload) VALUES (?,?,?,?)",(ident,u["id"],t["status"],json.dumps(t,ensure_ascii=False)))
    return jsonify(id=ident)


@app.post("/api/tickets/<ident>/action")
def ticket_action(ident):
    u=me("admin","requester");d=request.get_json()
    with db():
        db().execute("BEGIN IMMEDIATE")
        r=db().execute("SELECT * FROM orders WHERE id=?",(ident,)).fetchone()
        if not r or (u["role"]=="requester" and r["owner"]!=u["id"]):
            abort(404,"工单不存在或无查看权限")
        if r["revision"]!=d.get("revision"): abort(409,"工单已被他人更新，请刷新后重试")
        t=json.loads(r["payload"]);action=d.get("action");role=u["role"];assignee=r["assignee"]
        if role=="admin" and t["status"]!="已完成" and action in ("assign","supplement","unavailable"):
            reason=text(d,"reason",1500,action!="assign")
            if action=="assign":
                p=db().execute("SELECT * FROM accounts WHERE id=? AND role='support' AND available=1",(text(d,"person",40),)).fetchone()
                if not p: abort(400,"请选择可接单的支撑人员")
                start,end=time_pair(d);mode=text(d,"mode",10)
                if mode not in ("线上","现场"): abort(400,"请填写支撑方式")
                if (start,end,mode)!=(t["time"],t["end"],t["mode"]) and not reason:
                    abort(400,"调整时间或方式时请注明原因")
                assignee=p["id"]
                t["assignment"]=dict(person=assignee,name=p["name"],team=p["team"],phone=p["phone"],time=start,end=end,mode=mode,
                                     location=text(d,"location",500),arrangement=text(d,"arrangement",2000),prep=text(d,"prep",1500,False))
                status,note="已安排","已安排 "+p["name"]+"，由调度人员线下通知"
            else:
                assignee=None;t.pop("assignment",None)
                status,note=("待补充" if action=="supplement" else "无法安排"),reason
            t["feedback"]=reason or note
        elif role=="admin" and t["status"] in ("已安排","待接单","已完成") and action=="complete":
            t["completion"]={k:text(d,k,2000,k in ("result","next","owner")) for k in ("result","next","owner","due","attachment")}
            c=t["completion"]
            c["visit_date"]=text(d,"visit_date",10)
            try:
                datetime.strptime(c["visit_date"],"%Y-%m-%d")
            except ValueError:
                abort(400,"请填写有效的实际拜访日期")
            c["attendees"]=text(d,"attendees",500,False)
            if c["next"]!="无" and (not c["due"] or c["owner"]=="无"): abort(400,"有后续事项时须填写负责人和期限")
            status,note="已完成","市公司管理员已记录拜访反馈";t["feedback"]=note
        elif r["owner"]==u["id"] and t["status"]=="待补充" and action=="respond":
            t["detail"]+="\n补充："+text(d,"extra",2000)
            status,note="待调度","申请人已补充信息";t["feedback"]=note
        else:
            abort(403,"当前账户或状态不允许此操作")
        t["status"]=status
        t["history"].append({"text":u["name"]+" · "+note,"at":utc()})
        db().execute("UPDATE orders SET assignee=?,status=?,payload=?,revision=revision+1 WHERE id=?",
                     (assignee,status,json.dumps(t,ensure_ascii=False),ident))
    return jsonify(ok=True)


@app.cli.command("init-db")
def init_db():
    db().executescript(SCHEMA)
    click.echo("Database ready.")


@app.cli.command("create-admin")
@click.option("--username",prompt=True)
@click.option("--name",prompt=True)
@click.option("--phone",prompt=True)
@click.option("--org",prompt=True)
def create_admin(username,name,phone,org):
    db().executescript(SCHEMA)
    if db().execute("SELECT 1 FROM accounts WHERE role='admin'").fetchone():
        raise click.ClickException("首位总管理员已建立，请使用后台新增账号。")
    value=getpass.getpass("设置初始管理员密码：")
    new_account({"username":username,"name":name,"phone":phone,"org":org,"password":value},"admin")
    click.echo("Administrator created.")

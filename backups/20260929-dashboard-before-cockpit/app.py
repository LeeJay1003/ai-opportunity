import csv
import fcntl
import io
import json
import os
import secrets
import sqlite3
from math import ceil
from datetime import date, datetime, timedelta, timezone
from functools import wraps
from urllib.parse import quote
from zoneinfo import ZoneInfo

from flask import Flask, Response, abort, flash, g, redirect, render_template, request, send_from_directory, session, url_for
from werkzeug.utils import safe_join
from werkzeug.security import check_password_hash, generate_password_hash

from db_migrations import apply_migrations
from resources import init_resource_db, register_resource_routes


MAX_REQUEST_BYTES = 205 * 1024 * 1024


app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", secrets.token_hex(32)),
    DATABASE=os.environ.get("DATABASE_PATH", "/data/opportunities.db"),
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "false").lower() == "true",
    # A product may contain a cover and several promotional files. Individual
    # Individual files remain capped and inspected at 50MB by upload_security.py.
    MAX_CONTENT_LENGTH=MAX_REQUEST_BYTES,
    UPLOAD_FOLDER=os.environ.get("UPLOAD_FOLDER", os.path.join(os.path.dirname(os.environ.get("DATABASE_PATH", "/data/opportunities.db")), "uploads")),
    LEARNING_SITE_FOLDER=os.environ.get("LEARNING_SITE_FOLDER", os.path.join(os.path.dirname(__file__), "learning_site")),
    APP_ENV=os.environ.get("APP_ENV", "production").strip().lower(),
)

ORGANIZATIONS = [
    ("city", "综合管理"),
    ("liyang", "溧阳市"),
    ("jintan", "金坛区"),
    ("wujin", "武进区"),
    ("xinbei", "新北区"),
    ("tianning", "天宁区"),
    ("zhonglou", "钟楼区"),
    ("jingkai", "经开区"),
    ("zhanke", "战客中心"),
]

STAGES = ["线索发现", "需求沟通", "方案交流", "测试验证", "商务谈判", "合同流程"]
STATUSES = ["跟进中", "暂缓", "已签约", "失效", "关闭"]
VISIT_METHODS = ["上门拜访", "电话沟通", "视频会议", "现场交流", "其他"]
CHINA_TZ = ZoneInfo("Asia/Shanghai")
LOGIN_FAILURE_LIMIT = 10
LOGIN_LOCK_MINUTES = 10

STAGE_CLASS_NAMES = {
    "线索发现": "stage-lead",
    "需求沟通": "stage-demand",
    "方案交流": "stage-solution",
    "测试验证": "stage-test",
    "商务谈判": "stage-business",
    "合同流程": "stage-contract",
    "已签约": "stage-signed",
}
STATUS_CLASS_NAMES = {
    "跟进中": "status-following",
    "暂缓": "status-paused",
    "已签约": "status-signed",
    "失效": "status-invalid",
    "关闭": "status-closed",
}

VERSION_FIELDS = {
    "opportunity": (
        "code", "title", "organization_id", "grid_id", "customer_name", "industry",
        "contact_name", "contact_phone", "ai_need", "product_solution", "amount", "stage",
        "expected_close_date", "owner_name", "status", "invalid_reason", "support_units",
        "support_contacts", "summary", "deleted_at", "deleted_by",
    ),
    "weekly_update": (
        "week_key", "stage", "progress", "completed", "customer_attitude", "issues",
        "coordination", "support_activity", "next_plan", "next_due_date", "amount",
        "expected_close_date",
    ),
    "visit": (
        "visit_date", "method", "contacts", "participants", "support_units", "purpose",
        "feedback", "demand_change", "agreements", "issues", "next_action", "next_follow_date",
    ),
}

FIELD_LABELS = {
    "code": "商机编号", "title": "商机名称", "organization_id": "所属区县", "grid_id": "所属网格",
    "customer_name": "客户名称", "industry": "客户行业", "contact_name": "客户联系人",
    "contact_phone": "联系电话", "ai_need": "AI需求或痛点", "product_solution": "推荐产品/方案",
    "amount": "预计金额", "stage": "阶段", "expected_close_date": "预计落单时间",
    "owner_name": "商机负责人", "status": "商机状态", "invalid_reason": "失效原因",
    "support_units": "支撑单位", "support_contacts": "支撑联系人", "summary": "补充说明",
    "week_key": "所属周", "progress": "本周进展", "completed": "本周完成事项",
    "customer_attitude": "客户态度", "issues": "问题与风险", "coordination": "市公司协调事项",
    "support_activity": "支撑参与情况", "next_plan": "下一步计划", "next_due_date": "计划完成时间",
    "visit_date": "拜访日期", "method": "拜访方式", "contacts": "拜访对象",
    "participants": "参与人员", "purpose": "拜访目的", "feedback": "客户反馈",
    "demand_change": "需求变化", "agreements": "达成事项", "next_action": "下一步动作",
    "next_follow_date": "下次跟进时间", "deleted_at": "删除状态", "deleted_by": "删除人",
}

ENTITY_LABELS = {"opportunity": "商机", "weekly_update": "每周进展", "visit": "拜访记录"}
ACTION_LABELS = {"create": "创建", "edit": "修改", "delete": "移入回收站", "restore": "恢复"}


def stage_class(value):
    return STAGE_CLASS_NAMES.get(value, "tag-neutral")


def selected_stage(value, fallback=None):
    if value in STAGES:
        return value
    if value == "已签约" or fallback == "已签约":
        return "合同流程"
    return fallback if fallback in STAGES else STAGES[0]


def status_class(value):
    return STATUS_CLASS_NAMES.get(value, "tag-neutral")


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
        g.db.execute("PRAGMA journal_mode = WAL")
    return g.db


@app.teardown_appcontext
def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def bootstrap_db():
    os.makedirs(os.path.dirname(app.config["DATABASE"]), exist_ok=True)
    db = sqlite3.connect(app.config["DATABASE"], timeout=60)
    db.execute("PRAGMA busy_timeout = 60000")
    db.executescript(
        """
        PRAGMA foreign_keys = ON;
        CREATE TABLE IF NOT EXISTS organizations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS grids (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            organization_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(organization_id, name),
            FOREIGN KEY(organization_id) REFERENCES organizations(id)
        );
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            display_name TEXT NOT NULL,
            organization_id INTEGER NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('city','branch')),
            active INTEGER NOT NULL DEFAULT 1,
            must_change_password INTEGER NOT NULL DEFAULT 1,
            failed_login_attempts INTEGER NOT NULL DEFAULT 0,
            locked_until TEXT,
            grid_id INTEGER,
            source_key TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(organization_id) REFERENCES organizations(id),
            FOREIGN KEY(grid_id) REFERENCES grids(id)
        );
        CREATE TABLE IF NOT EXISTS opportunities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            organization_id INTEGER NOT NULL,
            grid_id INTEGER,
            customer_name TEXT NOT NULL,
            industry TEXT,
            contact_name TEXT,
            contact_phone TEXT,
            ai_need TEXT NOT NULL,
            product_solution TEXT,
            amount REAL NOT NULL DEFAULT 0,
            stage TEXT NOT NULL,
            expected_close_date TEXT,
            owner_name TEXT NOT NULL,
            status TEXT NOT NULL,
            support_units TEXT,
            support_contacts TEXT,
            summary TEXT,
            created_by INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(organization_id) REFERENCES organizations(id),
            FOREIGN KEY(grid_id) REFERENCES grids(id),
            FOREIGN KEY(created_by) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS weekly_updates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            opportunity_id INTEGER NOT NULL,
            week_key TEXT NOT NULL,
            stage TEXT NOT NULL,
            progress TEXT NOT NULL,
            completed TEXT,
            customer_attitude TEXT,
            issues TEXT,
            coordination TEXT,
            support_activity TEXT,
            next_plan TEXT,
            next_due_date TEXT,
            amount REAL,
            expected_close_date TEXT,
            created_by INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(opportunity_id, week_key),
            FOREIGN KEY(opportunity_id) REFERENCES opportunities(id) ON DELETE CASCADE,
            FOREIGN KEY(created_by) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS visits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            opportunity_id INTEGER NOT NULL,
            visit_date TEXT NOT NULL,
            method TEXT NOT NULL,
            contacts TEXT,
            participants TEXT,
            support_units TEXT,
            purpose TEXT NOT NULL,
            feedback TEXT NOT NULL,
            demand_change TEXT,
            agreements TEXT,
            issues TEXT,
            next_action TEXT,
            next_follow_date TEXT,
            created_by INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(opportunity_id) REFERENCES opportunities(id) ON DELETE CASCADE,
            FOREIGN KEY(created_by) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            action TEXT NOT NULL,
            target_type TEXT,
            target_id INTEGER,
            detail TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_opportunities_org ON opportunities(organization_id);
        CREATE INDEX IF NOT EXISTS idx_opportunities_status_stage ON opportunities(status, stage);
        CREATE INDEX IF NOT EXISTS idx_weekly_opp_week ON weekly_updates(opportunity_id, week_key);
        CREATE INDEX IF NOT EXISTS idx_visits_opp_date ON visits(opportunity_id, visit_date);
        """
    )
    for code, name in ORGANIZATIONS:
        db.execute("INSERT OR IGNORE INTO organizations(code, name) VALUES (?, ?)", (code, name))
        # Keep existing installations aligned with the configured organization names.
        db.execute("UPDATE organizations SET name = ? WHERE code = ?", (name, code))

    user_columns = {row[1] for row in db.execute("PRAGMA table_info(users)")}
    if "grid_id" not in user_columns:
        db.execute("ALTER TABLE users ADD COLUMN grid_id INTEGER REFERENCES grids(id)")
    if "source_key" not in user_columns:
        db.execute("ALTER TABLE users ADD COLUMN source_key TEXT")
    if "failed_login_attempts" not in user_columns:
        db.execute("ALTER TABLE users ADD COLUMN failed_login_attempts INTEGER NOT NULL DEFAULT 0")
    if "locked_until" not in user_columns:
        db.execute("ALTER TABLE users ADD COLUMN locked_until TEXT")
    opportunity_columns = {row[1] for row in db.execute("PRAGMA table_info(opportunities)")}
    if "grid_id" not in opportunity_columns:
        db.execute("ALTER TABLE opportunities ADD COLUMN grid_id INTEGER REFERENCES grids(id)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_users_grid ON users(grid_id)")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_source_key ON users(source_key) WHERE source_key IS NOT NULL")
    db.execute("CREATE INDEX IF NOT EXISTS idx_opportunities_grid ON opportunities(grid_id)")

    passwords = json.loads(os.environ.get("INITIAL_PASSWORDS_JSON", "{}"))
    account_names = {
        "admin": ("总管理员", "city", "city"),
        "liyang": ("溧阳AI管理员", "liyang", "branch"),
        "jintan": ("金坛AI管理员", "jintan", "branch"),
        "wujin": ("武进AI管理员", "wujin", "branch"),
        "xinbei": ("新北AI管理员", "xinbei", "branch"),
        "tianning": ("天宁AI管理员", "tianning", "branch"),
        "zhonglou": ("钟楼AI管理员", "zhonglou", "branch"),
        "jingkai": ("经开区AI管理员", "jingkai", "branch"),
        "zhanke": ("战客中心AI管理员", "zhanke", "branch"),
    }
    for username, (display_name, org_code, role) in account_names.items():
        source_key = f"system:{username}"
        exists = db.execute("SELECT id FROM users WHERE source_key = ?", (source_key,)).fetchone()
        if not exists:
            exists = db.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
            if exists:
                db.execute("UPDATE users SET source_key=?,display_name=? WHERE id=?", (source_key, display_name, exists[0]))
        if exists:
            continue
        password = passwords.get(username)
        if not password:
            raise RuntimeError(f"Missing initial password for {username}")
        org_id = db.execute("SELECT id FROM organizations WHERE code = ?", (org_code,)).fetchone()[0]
        db.execute(
            "INSERT INTO users(username,password_hash,display_name,organization_id,role,source_key) VALUES (?,?,?,?,?,?)",
            (username, generate_password_hash(password), display_name, org_id, role, source_key),
        )
    grid_data_path = os.path.join(os.path.dirname(__file__), "grid_seed_data.json")
    if os.path.exists(grid_data_path):
        with open(grid_data_path, encoding="utf-8") as handle:
            grid_data = json.load(handle)
        org_ids = {row[0]: row[1] for row in db.execute("SELECT code,id FROM organizations")}
        for item in grid_data.get("grids", []):
            org_id = org_ids[item["organization_code"]]
            db.execute("INSERT OR IGNORE INTO grids(organization_id,name) VALUES (?,?)", (org_id, item["name"]))
            grid_id = db.execute("SELECT id FROM grids WHERE organization_id=? AND name=?", (org_id, item["name"])).fetchone()[0]
            for leader in item.get("leaders", []):
                username = leader["phone"]
                source_key = f"grid:{username}"
                existing = db.execute("SELECT id,grid_id,must_change_password FROM users WHERE source_key=?", (source_key,)).fetchone()
                if existing:
                    # A stable source key keeps administrator-edited usernames and permissions
                    # from being overwritten or recreated during later application restarts.
                    continue
                existing = db.execute("SELECT id,grid_id,must_change_password FROM users WHERE username=?", (username,)).fetchone()
                migrated_username = False
                if not existing:
                    for previous_username in leader.get("previous_phones", []):
                        existing = db.execute("SELECT id,grid_id,must_change_password FROM users WHERE source_key=? OR username=?", (f"grid:{previous_username}", previous_username)).fetchone()
                        if existing:
                            migrated_username = True
                            break
                if existing and existing[1] is None:
                    raise RuntimeError(f"网格账号手机号与现有账号冲突：{username}")
                if existing:
                    db.execute("UPDATE users SET username=?,display_name=?,organization_id=?,grid_id=?,active=1,source_key=? WHERE id=?", (username, leader["display_name"], org_id, grid_id, source_key, existing[0]))
                    if migrated_username and existing[2]:
                        db.execute("UPDATE users SET password_hash=?,must_change_password=1 WHERE id=?", (generate_password_hash(username[-6:]), existing[0]))
                else:
                    db.execute(
                        "INSERT INTO users(username,password_hash,display_name,organization_id,role,grid_id,must_change_password,source_key) VALUES (?,?,?,?,?,?,1,?)",
                        (username, generate_password_hash(username[-6:]), leader["display_name"], org_id, "branch", grid_id, source_key),
                    )
    db.execute("UPDATE opportunities SET status='已签约' WHERE status='赢单'")
    db.execute("UPDATE opportunities SET status='失效' WHERE status='输单'")
    init_resource_db(db)
    db.execute("PRAGMA optimize")
    db.commit()
    db.close()


def prepare_database():
    """Bootstrap only isolated environments; production upgrades use migrations only."""
    database_path = os.path.realpath(app.config["DATABASE"])
    os.makedirs(os.path.dirname(database_path), exist_ok=True)
    database_exists = os.path.isfile(database_path) and os.path.getsize(database_path) > 0
    isolated = os.environ.get("APP_TEST_MODE") == "1" or app.config["APP_ENV"] in {"test", "staging"}
    bootstrap_allowed = isolated and os.environ.get("ALLOW_DATABASE_BOOTSTRAP", "true").lower() == "true"
    if not database_exists:
        if not bootstrap_allowed:
            raise RuntimeError("正式数据库不存在或为空，应用已拒绝自动初始化，请从备份恢复")
        bootstrap_db()
    db = sqlite3.connect(database_path, timeout=60)
    try:
        apply_migrations(db)
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("数据库完整性检查失败，应用已停止启动")
    finally:
        db.close()


def current_week():
    iso = datetime.now(CHINA_TZ).date().isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(24)
    return session["csrf"]


app.jinja_env.globals.update(csrf_token=csrf_token, stages=STAGES, statuses=STATUSES, current_week=current_week, stage_class=stage_class, status_class=status_class)


@app.before_request
def load_user_and_check_csrf():
    g.user = None
    if session.get("user_id"):
        g.user = get_db().execute(
            "SELECT u.*, o.name organization_name, gr.name grid_name FROM users u JOIN organizations o ON o.id=u.organization_id LEFT JOIN grids gr ON gr.id=u.grid_id WHERE u.id=? AND u.active=1",
            (session["user_id"],),
        ).fetchone()
        if not g.user:
            session.clear()
    if request.method == "POST":
        sent = request.form.get("csrf_token", "")
        if not sent or not secrets.compare_digest(sent, session.get("csrf", "")):
            abort(400, "请求校验失败，请刷新页面后重试")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not g.user:
            return redirect(url_for("login"))
        if g.user["must_change_password"] and request.endpoint not in {"change_password", "logout", "static"}:
            return redirect(url_for("change_password"))
        return view(*args, **kwargs)
    return wrapped


def city_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if g.user["role"] != "city":
            abort(403)
        return view(*args, **kwargs)
    return wrapped


def account_admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if g.user["role"] != "city" and g.user["grid_id"] is not None:
            abort(403)
        return view(*args, **kwargs)
    return wrapped


def opportunity_scope(alias="p"):
    if g.user["role"] == "city":
        return "", ()
    if g.user["grid_id"] is not None:
        return f" AND {alias}.grid_id=?", (g.user["grid_id"],)
    return f" AND {alias}.organization_id=?", (g.user["organization_id"],)


def audit(action, target_type=None, target_id=None, detail=None):
    db = get_db()
    db.execute(
        "INSERT INTO audit_logs(user_id,action,target_type,target_id,detail) VALUES (?,?,?,?,?)",
        (g.user["id"] if g.user else None, action, target_type, target_id, detail),
    )


def record_version(db, entity_type, row, action, previous=None):
    current = dict(row)
    prior = dict(previous) if previous is not None else {}
    fields = VERSION_FIELDS[entity_type]
    snapshot = {field: current.get(field) for field in fields}
    changes = {}
    for field in fields:
        before = prior.get(field)
        after = current.get(field)
        if previous is None:
            if after not in (None, ""):
                changes[field] = {"before": None, "after": after}
        elif before != after:
            changes[field] = {"before": before, "after": after}
    opportunity_id = current["id"] if entity_type == "opportunity" else current["opportunity_id"]
    db.execute(
        """INSERT INTO record_versions(
            entity_type,entity_id,opportunity_id,action,snapshot_json,changed_fields_json,changed_by
        ) VALUES (?,?,?,?,?,?,?)""",
        (
            entity_type, current["id"], opportunity_id, action,
            json.dumps(snapshot, ensure_ascii=False, default=str),
            json.dumps(changes, ensure_ascii=False, default=str),
            g.user["id"] if g.user else None,
        ),
    )


def history_value(db, field, value):
    if value in (None, ""):
        return "未填写"
    if field == "organization_id":
        row = db.execute("SELECT name FROM organizations WHERE id=?", (value,)).fetchone()
        return row[0] if row else f"单位#{value}"
    if field == "grid_id":
        row = db.execute("SELECT name FROM grids WHERE id=?", (value,)).fetchone()
        return row[0] if row else f"网格#{value}"
    if field == "deleted_by":
        row = db.execute("SELECT display_name FROM users WHERE id=?", (value,)).fetchone()
        return row[0] if row else f"用户#{value}"
    if field == "deleted_at":
        return "已移入回收站" if value else "正常"
    if field == "amount":
        try:
            return f"{float(value):,.2f} 元"
        except (TypeError, ValueError):
            return str(value)
    return str(value)


def opportunity_history(db, opportunity_id):
    rows = db.execute(
        """SELECT v.*,u.display_name actor_name,datetime(v.created_at,'+8 hours') changed_at
           FROM record_versions v LEFT JOIN users u ON u.id=v.changed_by
           WHERE v.opportunity_id=? ORDER BY v.id DESC""",
        (opportunity_id,),
    ).fetchall()
    entries = []
    for row in rows:
        changes = json.loads(row["changed_fields_json"] or "{}")
        entries.append({
            "id": row["id"],
            "entity": ENTITY_LABELS.get(row["entity_type"], row["entity_type"]),
            "action": ACTION_LABELS.get(row["action"], row["action"]),
            "actor": row["actor_name"] or "系统",
            "changed_at": row["changed_at"],
            "changes": [
                {
                    "label": FIELD_LABELS.get(field, field),
                    "before": history_value(db, field, change.get("before")),
                    "after": history_value(db, field, change.get("after")),
                }
                for field, change in changes.items()
            ],
        })
    return entries


def recent_week_keys(count=2):
    today = datetime.now(CHINA_TZ).date()
    keys = []
    for offset in range(count):
        target = today - timedelta(days=7 * offset)
        iso = target.isocalendar()
        keys.append(f"{iso.year}-W{iso.week:02d}")
    return keys


def accessible_opportunity(opportunity_id, include_deleted=False):
    row = get_db().execute(
        "SELECT p.*, o.name organization_name, gr.name grid_name FROM opportunities p JOIN organizations o ON o.id=p.organization_id LEFT JOIN grids gr ON gr.id=p.grid_id WHERE p.id=?",
        (opportunity_id,),
    ).fetchone()
    if not row:
        abort(404)
    if bool(row["deleted_at"]) != bool(include_deleted):
        abort(404)
    if g.user["role"] != "city" and row["organization_id"] != g.user["organization_id"]:
        abort(403)
    if g.user["grid_id"] is not None and row["grid_id"] != g.user["grid_id"]:
        abort(403)
    return row


def available_grids(db):
    sql = "SELECT gr.*,o.name organization_name FROM grids gr JOIN organizations o ON o.id=gr.organization_id WHERE gr.active=1"
    params = ()
    if g.user["role"] != "city":
        sql += " AND gr.organization_id=?"
        params = (g.user["organization_id"],)
    return db.execute(sql + " ORDER BY o.id,gr.name", params).fetchall()


def requested_grid_assignment(db):
    if g.user["grid_id"] is not None:
        return g.user["organization_id"], g.user["grid_id"]
    try:
        org_id = g.user["organization_id"] if g.user["role"] != "city" else int(request.form.get("organization_id", ""))
        grid_id = int(request.form.get("grid_id", ""))
    except (TypeError, ValueError):
        return None, None
    grid = db.execute("SELECT organization_id FROM grids WHERE id=? AND active=1", (grid_id,)).fetchone()
    if not grid or grid["organization_id"] != org_id:
        return None, None
    return org_id, grid_id


def account_kind(user):
    if user["role"] == "city":
        return "city"
    return "grid" if user["grid_id"] is not None else "branch"


def can_manage_user(target):
    if g.user["role"] == "city":
        return True
    return target["role"] != "city" and target["organization_id"] == g.user["organization_id"]


def valid_admin_password(password):
    return len(password) >= 12 and any(char.isalpha() for char in password) and any(char.isdigit() for char in password)


def utc_timestamp(value):
    return value.astimezone(timezone.utc).replace(tzinfo=None, microsecond=0).isoformat(sep=" ")


def login_lock_active(user, now):
    if not user["locked_until"]:
        return False
    try:
        locked_until = datetime.fromisoformat(user["locked_until"]).replace(tzinfo=timezone.utc)
    except ValueError:
        return False
    return locked_until > now


def account_assignment(db, kind):
    allowed = {"city", "branch", "grid"} if g.user["role"] == "city" else {"branch", "grid"}
    if kind not in allowed:
        return None
    if kind == "city":
        city_org = db.execute("SELECT id FROM organizations WHERE code='city'").fetchone()
        return "city", city_org["id"], None
    try:
        organization_id = g.user["organization_id"] if g.user["role"] != "city" else int(request.form.get("organization_id", ""))
    except (TypeError, ValueError):
        return None
    organization = db.execute("SELECT id FROM organizations WHERE id=? AND code!='city'", (organization_id,)).fetchone()
    if not organization:
        return None
    if kind == "branch":
        return "branch", organization_id, None
    try:
        grid_id = int(request.form.get("grid_id", ""))
    except (TypeError, ValueError):
        return None
    grid = db.execute("SELECT id FROM grids WHERE id=? AND organization_id=? AND active=1", (grid_id, organization_id)).fetchone()
    if not grid:
        return None
    return "branch", organization_id, grid_id


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        db = get_db()
        user = db.execute("SELECT * FROM users WHERE username=? AND active=1", (username,)).fetchone()
        now = datetime.now(timezone.utc)
        if user and login_lock_active(user, now):
            flash("该账号因连续登录失败已暂时锁定，请10分钟后再试", "error")
            return render_template("login.html")
        if user and user["locked_until"]:
            db.execute("UPDATE users SET failed_login_attempts=0,locked_until=NULL WHERE id=?", (user["id"],))
            db.commit()
            user = db.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            db.execute("UPDATE users SET failed_login_attempts=0,locked_until=NULL WHERE id=?", (user["id"],))
            session.clear()
            session.permanent = True
            session["user_id"] = user["id"]
            session["csrf"] = secrets.token_urlsafe(24)
            audit("login", "user", user["id"])
            db.commit()
            return redirect(url_for("dashboard"))
        if user:
            failed_attempts = user["failed_login_attempts"] + 1
            locked_until = None
            if failed_attempts >= LOGIN_FAILURE_LIMIT:
                locked_until = utc_timestamp(now + timedelta(minutes=LOGIN_LOCK_MINUTES))
            db.execute("UPDATE users SET failed_login_attempts=?,locked_until=? WHERE id=?", (failed_attempts, locked_until, user["id"]))
            audit("login_failed", "user", user["id"], f"连续失败={failed_attempts};锁定={'是' if locked_until else '否'}")
            db.commit()
            if locked_until:
                flash("登录失败次数达到10次，账号已锁定10分钟", "error")
                return render_template("login.html")
        flash("账号或密码不正确", "error")
    return render_template("login.html")


@app.post("/logout")
@login_required
def logout():
    audit("logout", "user", g.user["id"])
    get_db().commit()
    session.clear()
    return redirect(url_for("login"))


@app.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        current = request.form.get("current_password", "")
        new = request.form.get("new_password", "")
        confirm = request.form.get("confirm_password", "")
        if not check_password_hash(g.user["password_hash"], current):
            flash("当前密码不正确", "error")
        elif len(new) < 12 or not any(c.isdigit() for c in new) or not any(c.isalpha() for c in new):
            flash("新密码至少12位，并同时包含字母和数字", "error")
        elif new != confirm:
            flash("两次输入的新密码不一致", "error")
        else:
            db = get_db()
            db.execute("UPDATE users SET password_hash=?,must_change_password=0,failed_login_attempts=0,locked_until=NULL WHERE id=?", (generate_password_hash(new), g.user["id"]))
            audit("change_password", "user", g.user["id"])
            db.commit()
            flash("密码修改成功", "success")
            return redirect(url_for("dashboard"))
    return render_template("change_password.html")


@app.route("/")
@login_required
def dashboard():
    db = get_db()
    scope_sql, params = opportunity_scope("p")
    where = f" WHERE p.deleted_at IS NULL AND p.status NOT IN ('暂缓','失效'){scope_sql}"
    stats = db.execute(
        f"SELECT COUNT(*) total, COALESCE(SUM(amount),0) amount, SUM(status='已签约') signed, SUM(status='跟进中') active FROM opportunities p{where}", params
    ).fetchone()
    week = current_week()
    today = datetime.now(CHINA_TZ).date()
    week_start = today - timedelta(days=today.weekday())
    next_week_start = week_start + timedelta(days=7)
    new_this_week = db.execute(
        f"""SELECT COUNT(*) total,COALESCE(SUM(p.amount),0) amount FROM opportunities p
            WHERE p.deleted_at IS NULL AND p.status NOT IN ('暂缓','失效')
            AND datetime(p.created_at, '+8 hours')>=?
            AND datetime(p.created_at, '+8 hours')<?{scope_sql}""",
        (f"{week_start.isoformat()} 00:00:00", f"{next_week_start.isoformat()} 00:00:00") + params,
    ).fetchone()
    recent = db.execute(
        f"SELECT p.*, o.name organization_name, gr.name grid_name FROM opportunities p JOIN organizations o ON o.id=p.organization_id LEFT JOIN grids gr ON gr.id=p.grid_id{where} ORDER BY p.updated_at DESC LIMIT 8",
        params,
    ).fetchall()
    org_stats = []
    org_overview = []
    if g.user["role"] == "city":
        recent_keys = recent_week_keys(2)
        stale_cutoff = (today - timedelta(days=14)).isoformat()
        org_stats = db.execute(
            """SELECT o.name,COUNT(p.id) total,COALESCE(SUM(p.amount),0) amount,
               COALESCE(SUM(CASE WHEN p.id IS NOT NULL AND p.status!='已签约' THEN 1 ELSE 0 END),0) followup_total,
               COALESCE(SUM(CASE WHEN p.status!='已签约' AND EXISTS(SELECT 1 FROM weekly_updates w WHERE w.opportunity_id=p.id AND w.week_key=?) THEN 1 ELSE 0 END),0) updated,
               COALESCE(SUM(CASE WHEN p.status='跟进中'
                    AND date(datetime(p.created_at,'+8 hours'))<=?
                    AND NOT EXISTS(SELECT 1 FROM weekly_updates w2 WHERE w2.opportunity_id=p.id AND w2.week_key IN (?,?))
                    THEN 1 ELSE 0 END),0) stale
               FROM organizations o LEFT JOIN opportunities p
                    ON p.organization_id=o.id AND p.deleted_at IS NULL AND p.status NOT IN ('暂缓','失效')
               WHERE o.code!='city' GROUP BY o.id ORDER BY o.id""",
            (week, stale_cutoff, *recent_keys),
        ).fetchall()
        org_overview = [dict(row) for row in db.execute(
            """SELECT o.name,COUNT(p.id) total,COALESCE(SUM(p.amount),0) amount
               FROM organizations o LEFT JOIN opportunities p ON p.organization_id=o.id
                    AND p.deleted_at IS NULL AND p.status NOT IN ('暂缓','失效')
               WHERE o.code!='city' GROUP BY o.id ORDER BY o.id""",
        ).fetchall()]
    stale_keys = recent_week_keys(2)
    stale_cutoff = (today - timedelta(days=14)).isoformat()
    stale_rows = db.execute(
        f"""SELECT p.*,o.name organization_name,gr.name grid_name,
            (SELECT MAX(w.week_key) FROM weekly_updates w WHERE w.opportunity_id=p.id) latest_week
            FROM opportunities p JOIN organizations o ON o.id=p.organization_id
            LEFT JOIN grids gr ON gr.id=p.grid_id
            WHERE p.deleted_at IS NULL AND p.status='跟进中'
            AND date(datetime(p.created_at,'+8 hours'))<=?
            AND NOT EXISTS(SELECT 1 FROM weekly_updates w WHERE w.opportunity_id=p.id AND w.week_key IN (?,?))
            {scope_sql} ORDER BY p.amount DESC,p.updated_at ASC LIMIT 10""",
        (stale_cutoff, *stale_keys) + params,
    ).fetchall()
    return render_template(
        "dashboard.html", stats=stats, new_this_week=new_this_week, week=week,
        recent=recent, org_stats=org_stats, org_overview=org_overview, stale_rows=stale_rows,
    )


@app.route("/learning/", defaults={"filename": "index.html"})
@app.route("/learning/<path:filename>")
@login_required
def learning_site(filename):
    """Serve the authorized AI PM learning SPA inside the authenticated platform."""
    site_folder = app.config["LEARNING_SITE_FOLDER"]
    requested_path = safe_join(site_folder, filename)
    if requested_path and os.path.isfile(requested_path):
        return send_from_directory(site_folder, filename)
    return send_from_directory(site_folder, "index.html")


@app.route("/opportunities")
@login_required
def opportunities():
    db = get_db()
    week = current_week()
    recent_keys = recent_week_keys(2)
    stale_cutoff = (datetime.now(CHINA_TZ).date() - timedelta(days=14)).isoformat()
    monitor_scope, monitor_scope_params = opportunity_scope("p")
    weekly_stats = db.execute(
        f"""SELECT COUNT(*) total,
        COALESCE(SUM(EXISTS(SELECT 1 FROM weekly_updates w WHERE w.opportunity_id=p.id AND w.week_key=?)),0) updated
        FROM opportunities p WHERE p.deleted_at IS NULL AND p.status NOT IN ('暂缓','失效','已签约'){monitor_scope}""",
        (week,) + monitor_scope_params,
    ).fetchone()
    # The follow-up board has its own filters and pagination; authorization always
    # applies before optional filters and the page limit.
    page_size_options = (5, 10, 15, 20, 50)
    missing_from = " FROM opportunities p JOIN organizations o ON o.id=p.organization_id LEFT JOIN grids gr ON gr.id=p.grid_id"
    missing_where = (
        " WHERE p.deleted_at IS NULL AND p.status NOT IN ('暂缓','失效','已签约') AND NOT EXISTS(SELECT 1 FROM weekly_updates w "
        f"WHERE w.opportunity_id=p.id AND w.week_key=?){monitor_scope}"
    )
    missing_params = [week, *monitor_scope_params]
    missing_keyword = request.args.get("missing_q", "").strip()
    if missing_keyword:
        missing_where += " AND (p.title LIKE ? OR p.customer_name LIKE ? OR p.code LIKE ?)"
        missing_params.extend([f"%{missing_keyword}%"] * 3)
    for field in ("stage", "status"):
        value = request.args.get(f"missing_{field}", "").strip()
        if value:
            missing_where += f" AND p.{field}=?"
            missing_params.append(value)
    missing_org = request.args.get("missing_org", "").strip()
    if missing_org and g.user["role"] == "city":
        missing_where += " AND o.code=?"
        missing_params.append(missing_org)
    missing_grid = request.args.get("missing_grid", "").strip()
    if missing_grid and g.user["grid_id"] is None:
        missing_where += " AND p.grid_id=?"
        missing_params.append(missing_grid)
    missing_total_rows = db.execute(
        "SELECT COUNT(*)" + missing_from + missing_where, missing_params,
    ).fetchone()[0]
    missing_requested_size = request.args.get("missing_per_page", 5, type=int)
    missing_per_page = missing_requested_size if missing_requested_size in page_size_options else 5
    missing_total_pages = max(ceil(missing_total_rows / missing_per_page), 1)
    missing_page = min(max(request.args.get("missing_page", 1, type=int), 1), missing_total_pages)
    missing_updates = db.execute(
        """SELECT p.*,o.name organization_name,gr.name grid_name,
        CASE WHEN p.status='跟进中' AND date(datetime(p.created_at,'+8 hours'))<=?
        AND NOT EXISTS(SELECT 1 FROM weekly_updates sw WHERE sw.opportunity_id=p.id AND sw.week_key IN (?,?))
        THEN 1 ELSE 0 END stale_two_weeks""" + missing_from + missing_where
        + " ORDER BY o.id, p.updated_at DESC, p.id DESC LIMIT ? OFFSET ?",
        [stale_cutoff, *recent_keys] + missing_params + [missing_per_page, (missing_page - 1) * missing_per_page],
    ).fetchall()
    filters, params = ["p.deleted_at IS NULL", "p.status NOT IN ('暂缓','失效')"], []
    if monitor_scope:
        filters.append(monitor_scope.removeprefix(" AND "))
        params.extend(monitor_scope_params)
    for field in ("stage", "status"):
        value = request.args.get(field, "").strip()
        if value:
            filters.append(f"p.{field}=?")
            params.append(value)
    keyword = request.args.get("q", "").strip()
    if keyword:
        filters.append("(p.title LIKE ? OR p.customer_name LIKE ? OR p.code LIKE ?)")
        params.extend([f"%{keyword}%"] * 3)
    org = request.args.get("org", "").strip()
    if org and g.user["role"] == "city":
        filters.append("o.code=?")
        params.append(org)
    grid = request.args.get("grid", "").strip()
    if grid.isdigit() and g.user["grid_id"] is None:
        filters.append("p.grid_id=?")
        params.append(int(grid))
    where = " WHERE " + " AND ".join(filters) if filters else ""
    total_rows = db.execute(
        f"SELECT COUNT(*) FROM opportunities p JOIN organizations o ON o.id=p.organization_id LEFT JOIN grids gr ON gr.id=p.grid_id{where}",
        params,
    ).fetchone()[0]
    requested_page_size = request.args.get("per_page", 5, type=int)
    per_page = requested_page_size if requested_page_size in page_size_options else 5
    total_pages = max(ceil(total_rows / per_page), 1)
    page = max(request.args.get("page", 1, type=int), 1)
    page = min(page, total_pages)
    rows = db.execute(
        f"""SELECT p.*,o.name organization_name,gr.name grid_name,
        EXISTS(SELECT 1 FROM weekly_updates w WHERE w.opportunity_id=p.id AND w.week_key=?) updated_this_week,
        CASE WHEN p.status='跟进中' AND date(datetime(p.created_at,'+8 hours'))<=?
        AND NOT EXISTS(SELECT 1 FROM weekly_updates sw WHERE sw.opportunity_id=p.id AND sw.week_key IN (?,?))
        THEN 1 ELSE 0 END stale_two_weeks
        FROM opportunities p JOIN organizations o ON o.id=p.organization_id LEFT JOIN grids gr ON gr.id=p.grid_id
        {where} ORDER BY CASE p.status
            WHEN '跟进中' THEN 0
            WHEN '关闭' THEN 1
            WHEN '已签约' THEN 2
            ELSE 1 END,
        p.updated_at DESC, p.id DESC LIMIT ? OFFSET ?""",
        [week, stale_cutoff, *recent_keys] + params + [per_page, (page - 1) * per_page],
    ).fetchall()

    # Paused and invalid opportunities are retained for review, but live in a
    # separate archive-style list and never participate in active statistics.
    inactive_filters = ["p.deleted_at IS NULL", "p.status IN ('暂缓','失效')"]
    inactive_params = []
    if monitor_scope:
        inactive_filters.append(monitor_scope.removeprefix(" AND "))
        inactive_params.extend(monitor_scope_params)
    inactive_keyword = request.args.get("inactive_q", "").strip()
    if inactive_keyword:
        inactive_filters.append("(p.title LIKE ? OR p.customer_name LIKE ? OR p.code LIKE ?)")
        inactive_params.extend([f"%{inactive_keyword}%"] * 3)
    inactive_status = request.args.get("inactive_status", "").strip()
    if inactive_status in ("暂缓", "失效"):
        inactive_filters.append("p.status=?")
        inactive_params.append(inactive_status)
    inactive_org = request.args.get("inactive_org", "").strip()
    if inactive_org and g.user["role"] == "city":
        inactive_filters.append("o.code=?")
        inactive_params.append(inactive_org)
    inactive_grid = request.args.get("inactive_grid", "").strip()
    if inactive_grid.isdigit() and g.user["grid_id"] is None:
        inactive_filters.append("p.grid_id=?")
        inactive_params.append(int(inactive_grid))
    inactive_where = " WHERE " + " AND ".join(inactive_filters)
    inactive_total_rows = db.execute(
        f"SELECT COUNT(*) FROM opportunities p JOIN organizations o ON o.id=p.organization_id LEFT JOIN grids gr ON gr.id=p.grid_id{inactive_where}",
        inactive_params,
    ).fetchone()[0]
    inactive_requested_size = request.args.get("inactive_per_page", 5, type=int)
    inactive_per_page = inactive_requested_size if inactive_requested_size in page_size_options else 5
    inactive_total_pages = max(ceil(inactive_total_rows / inactive_per_page), 1)
    inactive_page = min(max(request.args.get("inactive_page", 1, type=int), 1), inactive_total_pages)
    inactive_rows = db.execute(
        f"""SELECT p.*,o.name organization_name,gr.name grid_name
        FROM opportunities p JOIN organizations o ON o.id=p.organization_id LEFT JOIN grids gr ON gr.id=p.grid_id
        {inactive_where} ORDER BY CASE p.status WHEN '暂缓' THEN 0 ELSE 1 END,
        p.updated_at DESC,p.id DESC LIMIT ? OFFSET ?""",
        inactive_params + [inactive_per_page, (inactive_page - 1) * inactive_per_page],
    ).fetchall()
    orgs = db.execute("SELECT * FROM organizations WHERE code!='city' ORDER BY id").fetchall()
    grids = db.execute("SELECT gr.*,o.name organization_name FROM grids gr JOIN organizations o ON o.id=gr.organization_id WHERE gr.active=1" + ("" if g.user["role"] == "city" else " AND gr.organization_id=?") + " ORDER BY o.id,gr.name", () if g.user["role"] == "city" else (g.user["organization_id"],)).fetchall()
    ledger_keys = ("q", "stage", "status", "org", "grid", "per_page", "page")
    missing_keys = tuple(f"missing_{key}" for key in ledger_keys)
    inactive_keys = ("inactive_q", "inactive_status", "inactive_org", "inactive_grid", "inactive_per_page", "inactive_page")
    ledger_query_args = {key: request.args[key] for key in ledger_keys if key in request.args}
    missing_query_args = {key: request.args[key] for key in missing_keys if key in request.args}
    inactive_query_args = {key: request.args[key] for key in inactive_keys if key in request.args}
    missing_reset_args = {**ledger_query_args, **inactive_query_args}
    inactive_reset_args = {**missing_query_args, **ledger_query_args}
    pagination_args = {**ledger_query_args, **missing_query_args, **inactive_query_args}
    missing_pagination_args = dict(pagination_args)
    missing_pagination_args.pop("missing_page", None)
    inactive_pagination_args = dict(pagination_args)
    inactive_pagination_args.pop("inactive_page", None)
    pagination_args.pop("page", None)
    return render_template(
        "opportunities.html",
        opportunities=rows,
        orgs=orgs,
        grids=grids,
        week=week,
        weekly_stats=weekly_stats,
        missing_updates=missing_updates,
        missing_total_rows=missing_total_rows,
        missing_per_page=missing_per_page,
        missing_page=missing_page,
        missing_total_pages=missing_total_pages,
        missing_page_start=max(1, missing_page - 2),
        missing_page_end=min(missing_total_pages, missing_page + 2),
        missing_pagination_args=missing_pagination_args,
        missing_query_args=missing_query_args,
        ledger_query_args=ledger_query_args,
        inactive_query_args=inactive_query_args,
        missing_reset_args=missing_reset_args,
        inactive_reset_args=inactive_reset_args,
        inactive_opportunities=inactive_rows,
        inactive_total_rows=inactive_total_rows,
        inactive_per_page=inactive_per_page,
        inactive_page=inactive_page,
        inactive_total_pages=inactive_total_pages,
        inactive_page_start=max(1, inactive_page - 2),
        inactive_page_end=min(inactive_total_pages, inactive_page + 2),
        inactive_pagination_args=inactive_pagination_args,
        page=page,
        total_pages=total_pages,
        total_rows=total_rows,
        page_start=max(1, page - 2),
        page_end=min(total_pages, page + 2),
        per_page=per_page,
        page_size_options=page_size_options,
        pagination_args=pagination_args,
    )


@app.route("/opportunities/export")
@login_required
def opportunities_export():
    db = get_db()
    filters, params = ["p.deleted_at IS NULL", "p.status NOT IN ('暂缓','失效')"], []
    scope_sql, scope_params = opportunity_scope("p")
    if scope_sql:
        filters.append(scope_sql.removeprefix(" AND "))
        params.extend(scope_params)
    for field in ("stage", "status"):
        value = request.args.get(field, "").strip()
        if value:
            filters.append(f"p.{field}=?")
            params.append(value)
    keyword = request.args.get("q", "").strip()
    if keyword:
        filters.append("(p.title LIKE ? OR p.customer_name LIKE ? OR p.code LIKE ?)")
        params.extend([f"%{keyword}%"] * 3)
    org = request.args.get("org", "").strip()
    if org and g.user["role"] == "city":
        filters.append("o.code=?")
        params.append(org)
    grid = request.args.get("grid", "").strip()
    if grid.isdigit() and g.user["grid_id"] is None:
        filters.append("p.grid_id=?")
        params.append(int(grid))
    where = " WHERE " + " AND ".join(filters) if filters else ""
    rows = db.execute(
        f"""SELECT p.*, o.name organization_name, gr.name grid_name,
        (SELECT w.week_key FROM weekly_updates w WHERE w.opportunity_id=p.id ORDER BY w.week_key DESC, w.created_at DESC LIMIT 1) latest_week,
        (SELECT w.progress FROM weekly_updates w WHERE w.opportunity_id=p.id ORDER BY w.week_key DESC, w.created_at DESC LIMIT 1) latest_progress
        FROM opportunities p JOIN organizations o ON o.id=p.organization_id LEFT JOIN grids gr ON gr.id=p.grid_id{where}
        ORDER BY o.id, p.updated_at DESC""",
        params,
    ).fetchall()

    output = io.StringIO()
    output.write("\ufeff")
    writer = csv.writer(output)
    writer.writerow(["商机编号", "商机名称", "所属单位", "所属网格", "客户名称", "客户行业", "客户联系人", "联系电话", "AI需求或痛点", "推荐产品/解决方案", "预计金额（元）", "当前阶段", "预计落单时间", "商机负责人", "商机状态", "支撑单位", "支撑联系人", "最近填报周", "最近周进展", "最后更新时间", "创建时间"])
    for row in rows:
        writer.writerow([row["code"], row["title"], row["organization_name"], row["grid_name"] or "未分配网格", row["customer_name"], row["industry"], row["contact_name"], row["contact_phone"], row["ai_need"], row["product_solution"], row["amount"], row["stage"], row["expected_close_date"], row["owner_name"], row["status"], row["support_units"], row["support_contacts"], row["latest_week"], row["latest_progress"], row["updated_at"], row["created_at"]])
    audit("export", "opportunity", detail=f"导出{len(rows)}条")
    db.commit()
    filename = f"AI商机台账_{date.today():%Y%m%d}.csv"
    return Response(
        output.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


@app.route("/opportunities/new", methods=["GET", "POST"])
@login_required
def opportunity_new():
    db = get_db()
    orgs = db.execute("SELECT * FROM organizations WHERE code!='city' ORDER BY id").fetchall()
    grids = available_grids(db)
    if request.method == "POST":
        org_id, grid_id = requested_grid_assignment(db)
        status = request.form.get("status", STATUSES[0])
        if status not in STATUSES:
            status = STATUSES[0]
        stage = selected_stage(request.form.get("stage"))
        invalid_reason = request.form.get("invalid_reason", "").strip()
        required = {"title": "商机名称", "customer_name": "客户名称", "ai_need": "AI需求", "owner_name": "负责人"}
        missing = [label for key, label in required.items() if not request.form.get(key, "").strip()]
        if grid_id is None:
            missing.append("所属网格")
        if status == "失效" and not invalid_reason:
            missing.append("失效原因")
        if missing:
            flash("请填写：" + "、".join(missing), "error")
        else:
            now = datetime.now()
            code = f"AI-{now:%Y%m%d}-{secrets.randbelow(9000)+1000}"
            cur = db.execute(
                """INSERT INTO opportunities(code,title,organization_id,grid_id,customer_name,industry,contact_name,contact_phone,ai_need,product_solution,amount,stage,expected_close_date,owner_name,status,invalid_reason,support_units,support_contacts,summary,created_by)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (code, request.form["title"].strip(), org_id, grid_id, request.form["customer_name"].strip(), request.form.get("industry", "").strip(), request.form.get("contact_name", "").strip(), request.form.get("contact_phone", "").strip(), request.form["ai_need"].strip(), request.form.get("product_solution", "").strip(), float(request.form.get("amount") or 0), stage, request.form.get("expected_close_date") or None, request.form["owner_name"].strip(), status, invalid_reason if status == "失效" else None, request.form.get("support_units", "").strip(), request.form.get("support_contacts", "").strip(), request.form.get("summary", "").strip(), g.user["id"]),
            )
            created = db.execute("SELECT * FROM opportunities WHERE id=?", (cur.lastrowid,)).fetchone()
            record_version(db, "opportunity", created, "create")
            audit("create", "opportunity", cur.lastrowid, code)
            db.commit()
            flash("商机创建成功", "success")
            return redirect(url_for("opportunity_detail", opportunity_id=cur.lastrowid))
    return render_template("opportunity_form.html", orgs=orgs, grids=grids, opportunity=None, data=dict(request.form))


@app.route("/opportunities/<int:opportunity_id>/edit", methods=["GET", "POST"])
@login_required
def opportunity_edit(opportunity_id):
    opportunity = accessible_opportunity(opportunity_id)
    db = get_db()
    orgs = db.execute("SELECT * FROM organizations WHERE code!='city' ORDER BY id").fetchall()
    grids = available_grids(db)
    if request.method == "POST":
        org_id, grid_id = requested_grid_assignment(db)
        status = request.form.get("status", STATUSES[0])
        if status not in STATUSES:
            status = STATUSES[0]
        stage = selected_stage(request.form.get("stage"), opportunity["stage"])
        invalid_reason = request.form.get("invalid_reason", "").strip()
        required = {"title": "商机名称", "customer_name": "客户名称", "ai_need": "AI需求", "owner_name": "负责人"}
        missing = [label for key, label in required.items() if not request.form.get(key, "").strip()]
        if grid_id is None:
            missing.append("所属网格")
        if status == "失效" and not invalid_reason:
            missing.append("失效原因")
        if missing:
            flash("请填写：" + "、".join(missing), "error")
        else:
            db.execute(
                """UPDATE opportunities SET title=?,organization_id=?,grid_id=?,customer_name=?,industry=?,contact_name=?,contact_phone=?,ai_need=?,product_solution=?,amount=?,stage=?,expected_close_date=?,owner_name=?,status=?,invalid_reason=?,support_units=?,support_contacts=?,summary=?,updated_at=CURRENT_TIMESTAMP WHERE id=?""",
                (request.form["title"].strip(), org_id, grid_id, request.form["customer_name"].strip(), request.form.get("industry", "").strip(), request.form.get("contact_name", "").strip(), request.form.get("contact_phone", "").strip(), request.form["ai_need"].strip(), request.form.get("product_solution", "").strip(), float(request.form.get("amount") or 0), stage, request.form.get("expected_close_date") or None, request.form["owner_name"].strip(), status, invalid_reason if status == "失效" else None, request.form.get("support_units", "").strip(), request.form.get("support_contacts", "").strip(), request.form.get("summary", "").strip(), opportunity_id),
            )
            updated = db.execute("SELECT * FROM opportunities WHERE id=?", (opportunity_id,)).fetchone()
            record_version(db, "opportunity", updated, "edit", opportunity)
            audit("edit", "opportunity", opportunity_id, opportunity["code"])
            db.commit()
            flash("商机内容已更新", "success")
            return redirect(url_for("opportunity_detail", opportunity_id=opportunity_id))
        data = dict(request.form)
    else:
        data = dict(opportunity)
    return render_template("opportunity_form.html", orgs=orgs, grids=grids, opportunity=opportunity, data=data)


@app.post("/opportunities/<int:opportunity_id>/delete")
@login_required
def opportunity_delete(opportunity_id):
    opportunity = accessible_opportunity(opportunity_id)
    db = get_db()
    db.execute(
        "UPDATE opportunities SET deleted_at=CURRENT_TIMESTAMP,deleted_by=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (g.user["id"], opportunity_id),
    )
    deleted = db.execute("SELECT * FROM opportunities WHERE id=?", (opportunity_id,)).fetchone()
    record_version(db, "opportunity", deleted, "delete", opportunity)
    audit("delete", "opportunity", opportunity_id, f"{opportunity['code']} · {opportunity['title']}")
    db.commit()
    flash("商机已移入回收站，周进展和拜访记录均已保留，可由市公司或区县管理员恢复。", "warning")
    return redirect(url_for("opportunities"))


@app.route("/opportunities/recycle")
@account_admin_required
def opportunity_recycle():
    db = get_db()
    scope_sql, scope_params = opportunity_scope("p")
    filters = ["p.deleted_at IS NOT NULL"]
    params = list(scope_params)
    if scope_sql:
        filters.append(scope_sql.removeprefix(" AND "))
    keyword = request.args.get("q", "").strip()
    if keyword:
        filters.append("(p.title LIKE ? OR p.customer_name LIKE ? OR p.code LIKE ?)")
        params.extend([f"%{keyword}%"] * 3)
    org = request.args.get("org", "").strip()
    if org and g.user["role"] == "city":
        filters.append("o.code=?")
        params.append(org)
    where = " WHERE " + " AND ".join(filters)
    total_rows = db.execute(
        f"SELECT COUNT(*) FROM opportunities p JOIN organizations o ON o.id=p.organization_id{where}", params,
    ).fetchone()[0]
    per_page = 10
    total_pages = max(ceil(total_rows / per_page), 1)
    page = min(max(request.args.get("page", 1, type=int), 1), total_pages)
    rows = db.execute(
        f"""SELECT p.*,o.name organization_name,gr.name grid_name,u.display_name deleted_by_name,
            datetime(p.deleted_at,'+8 hours') deleted_at_local
            FROM opportunities p JOIN organizations o ON o.id=p.organization_id
            LEFT JOIN grids gr ON gr.id=p.grid_id LEFT JOIN users u ON u.id=p.deleted_by
            {where} ORDER BY p.deleted_at DESC LIMIT ? OFFSET ?""",
        params + [per_page, (page - 1) * per_page],
    ).fetchall()
    orgs = db.execute("SELECT * FROM organizations WHERE code!='city' ORDER BY id").fetchall()
    return render_template(
        "opportunity_recycle.html", opportunities=rows, orgs=orgs, total_rows=total_rows,
        page=page, total_pages=total_pages,
    )


@app.post("/opportunities/<int:opportunity_id>/restore")
@account_admin_required
def opportunity_restore(opportunity_id):
    opportunity = accessible_opportunity(opportunity_id, include_deleted=True)
    db = get_db()
    db.execute(
        "UPDATE opportunities SET deleted_at=NULL,deleted_by=NULL,updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (opportunity_id,),
    )
    restored = db.execute("SELECT * FROM opportunities WHERE id=?", (opportunity_id,)).fetchone()
    record_version(db, "opportunity", restored, "restore", opportunity)
    audit("restore", "opportunity", opportunity_id, f"{opportunity['code']} · {opportunity['title']}")
    db.commit()
    flash("商机已恢复，相关周进展和拜访记录也已重新可见。", "success")
    return redirect(url_for("opportunity_recycle"))


@app.route("/opportunities/<int:opportunity_id>")
@login_required
def opportunity_detail(opportunity_id):
    opportunity = accessible_opportunity(opportunity_id)
    db = get_db()
    updates = db.execute(
        "SELECT w.*, u.display_name creator FROM weekly_updates w JOIN users u ON u.id=w.created_by WHERE opportunity_id=? ORDER BY week_key DESC, created_at DESC",
        (opportunity_id,),
    ).fetchall()
    visits = db.execute(
        "SELECT v.*, u.display_name creator FROM visits v JOIN users u ON u.id=v.created_by WHERE opportunity_id=? ORDER BY visit_date DESC, created_at DESC",
        (opportunity_id,),
    ).fetchall()
    return render_template("opportunity_detail.html", opportunity=opportunity, updates=updates, visits=visits)


@app.route("/opportunities/<int:opportunity_id>/history")
@login_required
def opportunity_history_view(opportunity_id):
    opportunity = accessible_opportunity(opportunity_id)
    return render_template(
        "opportunity_history.html", opportunity=opportunity,
        history=opportunity_history(get_db(), opportunity_id),
    )


@app.route("/opportunities/<int:opportunity_id>/weekly", methods=["GET", "POST"])
@login_required
def weekly_new(opportunity_id):
    opportunity = accessible_opportunity(opportunity_id)
    if opportunity["status"] in ("已签约", "暂缓", "失效"):
        flash(f"{opportunity['status']}商机无需填报每周进展，既有记录仍可查看。", "warning")
        return redirect(url_for("opportunity_detail", opportunity_id=opportunity_id))
    if request.method == "POST":
        if not request.form.get("progress", "").strip():
            flash("请填写本周进展总结", "error")
            return render_template("weekly_form.html", opportunity=opportunity, update=None, data=dict(request.form))
        db = get_db()
        week_key = request.form.get("week_key", current_week())
        stage = selected_stage(request.form.get("stage"), opportunity["stage"])
        try:
            cur = db.execute(
                """INSERT INTO weekly_updates(opportunity_id,week_key,stage,progress,completed,customer_attitude,issues,coordination,support_activity,next_plan,next_due_date,amount,expected_close_date,created_by)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (opportunity_id, week_key, stage, request.form.get("progress", "").strip(), request.form.get("completed", "").strip(), request.form.get("customer_attitude", "").strip(), request.form.get("issues", "").strip(), request.form.get("coordination", "").strip(), request.form.get("support_activity", "").strip(), request.form.get("next_plan", "").strip(), request.form.get("next_due_date") or None, float(request.form.get("amount") or opportunity["amount"]), request.form.get("expected_close_date") or opportunity["expected_close_date"], g.user["id"]),
            )
            created = db.execute("SELECT * FROM weekly_updates WHERE id=?", (cur.lastrowid,)).fetchone()
            record_version(db, "weekly_update", created, "create")
            db.execute("UPDATE opportunities SET stage=?, amount=?, expected_close_date=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (stage, float(request.form.get("amount") or opportunity["amount"]), request.form.get("expected_close_date") or opportunity["expected_close_date"], opportunity_id))
            audit("create", "weekly_update", cur.lastrowid, week_key)
            db.commit()
            flash("本周进展已保存", "success")
            return redirect(url_for("opportunity_detail", opportunity_id=opportunity_id))
        except sqlite3.IntegrityError:
            db.rollback()
            flash("该商机本周已经填报过进展", "error")
            return render_template(
                "weekly_form.html", opportunity=opportunity, update=None, data=dict(request.form),
            )
    return render_template(
        "weekly_form.html", opportunity=opportunity, update=None,
        data={"week_key": current_week(), "stage": selected_stage(opportunity["stage"]), "amount": opportunity["amount"], "expected_close_date": opportunity["expected_close_date"]},
    )


@app.route("/opportunities/<int:opportunity_id>/weekly/<int:update_id>/edit", methods=["GET", "POST"])
@login_required
def weekly_edit(opportunity_id, update_id):
    opportunity = accessible_opportunity(opportunity_id)
    db = get_db()
    update = db.execute(
        "SELECT * FROM weekly_updates WHERE id=? AND opportunity_id=?", (update_id, opportunity_id),
    ).fetchone()
    if not update:
        abort(404)
    if request.method == "POST":
        if not request.form.get("progress", "").strip():
            flash("请填写本周进展总结", "error")
            data = dict(request.form)
        else:
            week_key = request.form.get("week_key", update["week_key"])
            stage = selected_stage(request.form.get("stage"), opportunity["stage"])
            try:
                db.execute(
                    """UPDATE weekly_updates SET week_key=?,stage=?,progress=?,completed=?,customer_attitude=?,issues=?,coordination=?,support_activity=?,next_plan=?,next_due_date=?,amount=?,expected_close_date=?,updated_at=CURRENT_TIMESTAMP
                    WHERE id=? AND opportunity_id=?""",
                    (week_key, stage, request.form.get("progress", "").strip(), request.form.get("completed", "").strip(), request.form.get("customer_attitude", "").strip(), request.form.get("issues", "").strip(), request.form.get("coordination", "").strip(), request.form.get("support_activity", "").strip(), request.form.get("next_plan", "").strip(), request.form.get("next_due_date") or None, float(request.form.get("amount") or opportunity["amount"]), request.form.get("expected_close_date") or opportunity["expected_close_date"], update_id, opportunity_id),
                )
                db.execute(
                    "UPDATE opportunities SET stage=?,amount=?,expected_close_date=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (stage, float(request.form.get("amount") or opportunity["amount"]), request.form.get("expected_close_date") or opportunity["expected_close_date"], opportunity_id),
                )
                changed = db.execute("SELECT * FROM weekly_updates WHERE id=?", (update_id,)).fetchone()
                record_version(db, "weekly_update", changed, "edit", update)
                audit("edit", "weekly_update", update_id, week_key)
                db.commit()
                flash("每周进展已更新", "success")
                return redirect(url_for("opportunity_detail", opportunity_id=opportunity_id))
            except sqlite3.IntegrityError:
                db.rollback()
                flash("该商机对应周已经存在进展记录", "error")
                data = dict(request.form)
    else:
        data = dict(update)
        data["stage"] = selected_stage(data["stage"])
    return render_template("weekly_form.html", opportunity=opportunity, update=update, data=data)


@app.route("/opportunities/<int:opportunity_id>/visits/new", methods=["GET", "POST"])
@login_required
def visit_new(opportunity_id):
    opportunity = accessible_opportunity(opportunity_id)
    if opportunity["status"] == "已签约":
        flash("已签约商机无需再填写拜访反馈，既有记录仍可查看和修改。", "warning")
        return redirect(url_for("opportunity_detail", opportunity_id=opportunity_id))
    if request.method == "POST":
        required = {"visit_date": "拜访日期", "purpose": "拜访目的", "feedback": "客户反馈"}
        missing = [label for key, label in required.items() if not request.form.get(key, "").strip()]
        if missing:
            flash("请填写：" + "、".join(missing), "error")
            return render_template(
                "visit_form.html",
                opportunity=opportunity,
                visit_methods=VISIT_METHODS,
                visit=None,
                data=dict(request.form),
            )
        db = get_db()
        method = request.form.get("method", VISIT_METHODS[0])
        if method not in VISIT_METHODS:
            method = VISIT_METHODS[0]
        cur = db.execute(
            """INSERT INTO visits(opportunity_id,visit_date,method,contacts,participants,support_units,purpose,feedback,demand_change,agreements,issues,next_action,next_follow_date,created_by)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (opportunity_id, request.form["visit_date"].strip(), method, request.form.get("contacts", "").strip(), request.form.get("participants", "").strip(), request.form.get("support_units", "").strip(), request.form["purpose"].strip(), request.form["feedback"].strip(), request.form.get("demand_change", "").strip(), request.form.get("agreements", "").strip(), request.form.get("issues", "").strip(), request.form.get("next_action", "").strip(), request.form.get("next_follow_date") or None, g.user["id"]),
        )
        created = db.execute("SELECT * FROM visits WHERE id=?", (cur.lastrowid,)).fetchone()
        record_version(db, "visit", created, "create")
        db.execute("UPDATE opportunities SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (opportunity_id,))
        audit("create", "visit", cur.lastrowid)
        db.commit()
        flash("拜访反馈已保存", "success")
        return redirect(url_for("opportunity_detail", opportunity_id=opportunity_id))
    return render_template(
        "visit_form.html",
        opportunity=opportunity,
        visit_methods=VISIT_METHODS,
        visit=None,
        data={"visit_date": date.today().isoformat(), "method": VISIT_METHODS[0]},
    )


@app.route("/opportunities/<int:opportunity_id>/visits/<int:visit_id>/edit", methods=["GET", "POST"])
@login_required
def visit_edit(opportunity_id, visit_id):
    opportunity = accessible_opportunity(opportunity_id)
    db = get_db()
    visit = db.execute(
        "SELECT * FROM visits WHERE id=? AND opportunity_id=?",
        (visit_id, opportunity_id),
    ).fetchone()
    if not visit:
        abort(404)
    if request.method == "POST":
        required = {"visit_date": "拜访日期", "purpose": "拜访目的", "feedback": "客户反馈"}
        missing = [label for key, label in required.items() if not request.form.get(key, "").strip()]
        if missing:
            flash("请填写：" + "、".join(missing), "error")
            data = dict(request.form)
        else:
            method = request.form.get("method", VISIT_METHODS[0])
            if method not in VISIT_METHODS:
                method = VISIT_METHODS[0]
            db.execute(
                """UPDATE visits SET visit_date=?,method=?,contacts=?,participants=?,support_units=?,purpose=?,feedback=?,demand_change=?,agreements=?,issues=?,next_action=?,next_follow_date=?,updated_at=CURRENT_TIMESTAMP
                WHERE id=? AND opportunity_id=?""",
                (request.form["visit_date"].strip(), method, request.form.get("contacts", "").strip(), request.form.get("participants", "").strip(), request.form.get("support_units", "").strip(), request.form["purpose"].strip(), request.form["feedback"].strip(), request.form.get("demand_change", "").strip(), request.form.get("agreements", "").strip(), request.form.get("issues", "").strip(), request.form.get("next_action", "").strip(), request.form.get("next_follow_date") or None, visit_id, opportunity_id),
            )
            changed = db.execute("SELECT * FROM visits WHERE id=?", (visit_id,)).fetchone()
            record_version(db, "visit", changed, "edit", visit)
            db.execute("UPDATE opportunities SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (opportunity_id,))
            audit("edit", "visit", visit_id, opportunity["code"])
            db.commit()
            flash("拜访反馈已更新", "success")
            return redirect(url_for("opportunity_detail", opportunity_id=opportunity_id))
    else:
        data = dict(visit)
    return render_template(
        "visit_form.html",
        opportunity=opportunity,
        visit_methods=VISIT_METHODS,
        visit=visit,
        data=data,
    )


@app.route("/users")
@account_admin_required
def users():
    db = get_db()
    filters, params = [], []
    if g.user["role"] == "city":
        org = request.args.get("org", "").strip()
        if org:
            filters.append("o.code=?")
            params.append(org)
    else:
        filters.extend(["u.organization_id=?", "u.role!='city'"])
        params.append(g.user["organization_id"])
    keyword = request.args.get("q", "").strip()
    if keyword:
        filters.append("(u.username LIKE ? OR u.display_name LIKE ? OR gr.name LIKE ?)")
        params.extend([f"%{keyword}%"] * 3)
    where = " WHERE " + " AND ".join(filters) if filters else ""
    rows = db.execute(f"SELECT u.*,o.name organization_name,gr.name grid_name FROM users u JOIN organizations o ON o.id=u.organization_id LEFT JOIN grids gr ON gr.id=u.grid_id{where} ORDER BY CASE WHEN u.role='city' THEN 0 WHEN u.grid_id IS NULL THEN 1 ELSE 2 END,o.id,gr.name,u.display_name", params).fetchall()
    orgs = db.execute("SELECT * FROM organizations WHERE code!='city' ORDER BY id").fetchall()
    return render_template("users.html", users=rows, orgs=orgs)


@app.route("/users/new", methods=["GET", "POST"])
@account_admin_required
def user_new():
    db = get_db()
    orgs = db.execute("SELECT * FROM organizations WHERE code!='city' ORDER BY id").fetchall()
    grids = available_grids(db)
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        display_name = request.form.get("display_name", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        kind = request.form.get("account_kind", "")
        assignment = account_assignment(db, kind)
        if len(username) < 3 or not display_name:
            flash("请填写至少3位的登录账号和账号姓名", "error")
        elif kind == "grid" and (len(username) != 11 or not username.isdigit()):
            flash("网格管理员登录账号必须填写11位手机号码", "error")
        elif db.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
            flash("该登录账号已存在，请更换后重试", "error")
        elif not valid_admin_password(password):
            flash("初始密码至少12位，并同时包含字母和数字", "error")
        elif password != confirm:
            flash("两次输入的密码不一致", "error")
        elif not assignment:
            flash("请选择有效的账号权限、所属区县和网格", "error")
        else:
            role, organization_id, grid_id = assignment
            cur = db.execute(
                "INSERT INTO users(username,password_hash,display_name,organization_id,role,grid_id,must_change_password) VALUES (?,?,?,?,?,?,?)",
                (username, generate_password_hash(password), display_name, organization_id, role, grid_id, 1 if request.form.get("must_change_password") else 0),
            )
            audit("create", "user", cur.lastrowid, f"权限={kind};账号={username}")
            db.commit()
            flash("账号已创建", "success")
            return redirect(url_for("users"))
    return render_template("user_form.html", account=None, orgs=orgs, grids=grids, is_edit=False)


@app.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
@account_admin_required
def user_edit(user_id):
    db = get_db()
    target = db.execute("SELECT u.*,o.name organization_name,gr.name grid_name FROM users u JOIN organizations o ON o.id=u.organization_id LEFT JOIN grids gr ON gr.id=u.grid_id WHERE u.id=?", (user_id,)).fetchone()
    if not target:
        abort(404)
    if not can_manage_user(target):
        abort(403)
    orgs = db.execute("SELECT * FROM organizations WHERE code!='city' ORDER BY id").fetchall()
    grids = available_grids(db)
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        display_name = request.form.get("display_name", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        kind = account_kind(target) if target["id"] == g.user["id"] else request.form.get("account_kind", "")
        assignment = (target["role"], target["organization_id"], target["grid_id"]) if target["id"] == g.user["id"] else account_assignment(db, kind)
        duplicate = db.execute("SELECT 1 FROM users WHERE username=? AND id!=?", (username, user_id)).fetchone()
        if len(username) < 3 or not display_name:
            flash("请填写至少3位的登录账号和账号姓名", "error")
        elif kind == "grid" and (len(username) != 11 or not username.isdigit()):
            flash("网格管理员登录账号必须填写11位手机号码", "error")
        elif duplicate:
            flash("该登录账号已被其他用户使用", "error")
        elif password and not valid_admin_password(password):
            flash("新密码至少12位，并同时包含字母和数字", "error")
        elif password != confirm:
            flash("两次输入的新密码不一致", "error")
        elif not assignment:
            flash("请选择有效的账号权限、所属区县和网格", "error")
        else:
            role, organization_id, grid_id = assignment
            db.execute("UPDATE users SET username=?,display_name=?,organization_id=?,role=?,grid_id=? WHERE id=?", (username, display_name, organization_id, role, grid_id, user_id))
            if password:
                db.execute("UPDATE users SET password_hash=?,must_change_password=?,failed_login_attempts=0,locked_until=NULL WHERE id=?", (generate_password_hash(password), 1 if request.form.get("must_change_password") else 0, user_id))
            audit("edit", "user", user_id, f"权限={kind};账号={username};修改密码={'是' if password else '否'}")
            db.commit()
            flash("账号信息已更新", "success")
            return redirect(url_for("users"))
    return render_template("user_form.html", account=target, orgs=orgs, grids=grids, is_edit=True, account_kind_value=account_kind(target))


@app.post("/users/<int:user_id>/reset")
@account_admin_required
def user_reset(user_id):
    db = get_db()
    target = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not target or target["id"] == g.user["id"]:
        abort(404)
    if not can_manage_user(target):
        abort(403)
    password = target["username"][-6:] if target["grid_id"] is not None else secrets.token_urlsafe(10) + "8a"
    db.execute("UPDATE users SET password_hash=?,must_change_password=1,failed_login_attempts=0,locked_until=NULL WHERE id=?", (generate_password_hash(password), user_id))
    audit("reset_password", "user", user_id)
    db.commit()
    if target["grid_id"] is not None:
        flash("网格账号密码已重置为手机号后六位，登录后必须立即修改密码。", "warning")
    else:
        flash(f"临时密码：{password}（请立即安全转交，离开本页后不再显示）", "warning")
    return redirect(url_for("users"))


register_resource_routes(app, get_db, login_required, city_required, audit)


@app.errorhandler(403)
def forbidden(_error):
    return render_template("error.html", title="无权访问", message="您没有查看该数据的权限。"), 403


@app.errorhandler(404)
def not_found(_error):
    return render_template("error.html", title="内容不存在", message="您访问的内容不存在或已被移除。"), 404


@app.errorhandler(413)
def request_too_large(_error):
    return render_template(
        "error.html",
        title="上传内容过大",
        message="单个附件不能超过50MB，单次提交的全部文件合计不能超过200MB。请压缩文件或分次添加宣传资料。",
    ), 413


with app.app_context():
    os.makedirs(os.path.dirname(app.config["DATABASE"]), exist_ok=True)
    with open(app.config["DATABASE"] + ".init.lock", "a", encoding="utf-8") as init_lock:
        fcntl.flock(init_lock.fileno(), fcntl.LOCK_EX)
        prepare_database()

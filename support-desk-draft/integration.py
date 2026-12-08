"""Mount the support desk under the original platform, without sharing business tables."""
import hashlib
import hmac
import os
from pathlib import Path
import sqlite3
from contextlib import closing

from flask import request
from itsdangerous import BadSignature
from werkzeug.middleware.dispatcher import DispatcherMiddleware

from . import server


def mount(parent):
    key = parent.secret_key
    if not isinstance(key, bytes):
        key = key.encode()
    server.app.secret_key = hmac.new(key, b"czyd/support-desk/session/v1", hashlib.sha256).hexdigest()
    server.app.config.update(SESSION_COOKIE_SECURE=parent.config["SESSION_COOKIE_SECURE"], SESSION_COOKIE_PATH="/support")
    parent_db = Path(parent.config["DATABASE"]).resolve()
    server.DB = Path(os.environ.get("SUPPORT_DESK_DB", parent_db.parent / "support_desk.sqlite3"))
    serializer = parent.session_interface.get_signing_serializer(parent)
    cookie_name = parent.config["SESSION_COOKIE_NAME"]
    ttl = int(parent.permanent_session_lifetime.total_seconds())

    def original_db():
        conn = sqlite3.connect(parent_db.as_uri()+"?mode=ro", uri=True, timeout=5)
        conn.row_factory = sqlite3.Row
        return conn

    def identity():
        cookie = request.cookies.get(cookie_name)
        if not cookie:
            return None
        try:
            claims = serializer.loads(cookie, max_age=ttl)
        except BadSignature:
            return None
        ident = claims.get("user_id")
        if not isinstance(ident, int) or isinstance(ident, bool):
            return None
        with closing(original_db()) as conn:
            return conn.execute("""SELECT u.id,u.username,u.display_name,u.role,o.name organization_name,g.name grid_name
                FROM users u JOIN organizations o ON o.id=u.organization_id
                LEFT JOIN grids g ON g.id=u.grid_id AND g.active=1
                WHERE u.id=? AND u.active=1 AND u.must_change_password=0""",(ident,)).fetchone()

    def grids():
        result = {}
        with closing(original_db()) as conn:
            for org, grid in conn.execute("""SELECT o.name,g.name FROM organizations o
                LEFT JOIN grids g ON g.organization_id=o.id AND g.active=1 WHERE o.code!='city' ORDER BY o.id,g.id"""):
                result.setdefault(org, [])
                if grid:
                    result[org].append(grid)
        return result

    server.platform_identity = identity
    server.platform_directory = grids
    with server.app.app_context():
        server.db().executescript(server.SCHEMA)
    parent.wsgi_app = DispatcherMiddleware(parent.wsgi_app, {"/support": server.app})
    parent.config["SUPPORT_DESK_ENABLED"] = True

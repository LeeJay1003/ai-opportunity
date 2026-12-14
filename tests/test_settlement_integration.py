"""Isolated end-to-end checks for host SSO, roles, embedding and revocation."""
import http.client
import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
import threading
from pathlib import Path


def main():
    with tempfile.TemporaryDirectory(prefix="ai-settlement-integration-") as temp_dir:
        secret = "integration-test-secret-with-at-least-thirty-two-characters"
        os.environ["DATABASE_PATH"] = str(Path(temp_dir) / "main.db")
        os.environ["UPLOAD_FOLDER"] = str(Path(temp_dir) / "uploads")
        os.environ["APP_TEST_MODE"] = "1"
        os.environ["SETTLEMENT_SSO_SECRET"] = secret
        os.environ["INITIAL_PASSWORDS_JSON"] = json.dumps({
            name: "isolated-test-password" for name in (
                "admin", "liyang", "jintan", "wujin", "xinbei", "tianning",
                "zhonglou", "jingkai", "zhanke",
            )
        })

        import app as platform
        from settlement_integration import revoke_settlement_sessions

        platform.app.config["TESTING"] = True
        module_path = Path(platform.app.root_path) / "dingtalk-settlement" / "app" / "server.py"
        spec = importlib.util.spec_from_file_location("settlement_server_under_test", module_path)
        settlement = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = settlement
        spec.loader.exec_module(settlement)

        db = sqlite3.connect(os.environ["DATABASE_PATH"])
        db.row_factory = sqlite3.Row
        db.execute("UPDATE users SET must_change_password=0")
        users = dict(db.execute("SELECT username,id FROM users"))
        wujin_org = db.execute("SELECT id FROM organizations WHERE code='wujin'").fetchone()[0]
        grid_id = db.execute("INSERT INTO grids(organization_id,name) VALUES (?,?)", (wujin_org, "结算测试网格")).lastrowid
        grid_user = db.execute(
            "INSERT INTO users(username,password_hash,display_name,organization_id,role,grid_id,must_change_password) VALUES (?,?,?,?,?,?,0)",
            ("13000000001", "unused", "结算测试网格员", wujin_org, "branch", grid_id),
        ).lastrowid
        db.commit()

        config = settlement.Config(Path(temp_dir) / "settlement.db", "/settlement/", "http://localhost", secret, port=0)
        server = settlement.make_server(config)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        port = server.server_address[1]
        internal_base = f"http://127.0.0.1:{port}/settlement/"
        os.environ["SETTLEMENT_INTERNAL_BASE_URL"] = internal_base
        client = platform.app.test_client()

        def sign_in(user_id):
            with client.session_transaction() as session:
                session.clear()
                session["user_id"] = user_id
                session["csrf"] = "test-csrf"

        def ticket_for(user_id):
            sign_in(user_id)
            response = client.post("/api/settlement-ticket", json={}, headers={"X-CSRF-Token": "test-csrf"})
            assert response.status_code == 200, response.get_data(as_text=True)
            assert response.headers["Cache-Control"] == "no-store"
            return response.get_json()["ticket"]

        def module_request(path, method="GET", payload=None, cookie="", csrf=""):
            headers = {
                "Origin": "http://localhost",
                "X-Requested-With": "SettlementModule",
                "Content-Type": "application/json",
            }
            if cookie:
                headers["Cookie"] = cookie
            if csrf:
                headers["X-CSRF-Token"] = csrf
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            connection.request(method, path, None if payload is None else json.dumps(payload), headers)
            response = connection.getresponse()
            raw = response.read()
            response_headers = dict(response.getheaders())
            status = response.status
            connection.close()
            value = json.loads(raw) if raw and response_headers.get("Content-Type", "").startswith("application/json") else raw
            return status, value, response_headers

        def exchange(ticket):
            status, value, headers = module_request("/settlement/api/sso/exchange", "POST", {"ticket": ticket})
            assert status == 200, value
            return headers["Set-Cookie"].split(";")[0], value["user"]["csrf"], headers["Set-Cookie"]

        try:
            response = client.post("/api/settlement-ticket", json={})
            assert response.status_code == 401

            sign_in(users["admin"])
            assert client.post("/api/settlement-ticket", json={}, headers={"X-CSRF-Token": "wrong"}).status_code == 400
            page = client.get("/dingtalk")
            assert page.status_code == 200
            html = page.get_data(as_text=True)
            assert 'id="dingtalk-settlement-frame"' in html
            assert "当前为全市共享台账" in html and "管理员" in html
            assert 'meta name="csrf-token"' in client.get("/products").get_data(as_text=True)
            assert "钉钉 DingTalk" in client.get("/products").get_data(as_text=True)

            city_ticket = ticket_for(users["admin"])
            assert settlement.verify_ticket(secret, city_ticket)["role"] == "admin"
            district_ticket = ticket_for(users["wujin"])
            assert settlement.verify_ticket(secret, district_ticket)["role"] == "operator"
            grid_ticket = ticket_for(grid_user)
            assert settlement.verify_ticket(secret, grid_ticket)["role"] == "viewer"

            city_cookie, _, set_cookie = exchange(city_ticket)
            assert "Path=/settlement/;" in set_cookie and "HttpOnly" in set_cookie and "SameSite=Strict" in set_cookie
            assert module_request("/settlement/api/state", cookie=city_cookie)[0] == 200

            grid_cookie, grid_csrf, _ = exchange(grid_ticket)
            status, _, _ = module_request("/settlement/api/commit", "POST", {"insert": []}, grid_cookie, grid_csrf)
            assert status == 403

            assert revoke_settlement_sessions(users["admin"], secret, "http://localhost") == 1
            assert module_request("/settlement/api/state", cookie=city_cookie)[0] == 401

            sign_in(users["admin"])
            response = client.post(f"/users/{grid_user}/edit", data={
                "csrf_token": "test-csrf",
                "username": "13000000001",
                "display_name": "结算测试网格员",
                "password": "",
                "confirm": "",
                "account_kind": "grid",
                "organization_id": str(wujin_org),
                "grid_id": str(grid_id),
            })
            assert response.status_code == 302, response.get_data(as_text=True)
            assert module_request("/settlement/api/state", cookie=grid_cookie)[0] == 401

            logout_cookie, _, _ = exchange(ticket_for(users["admin"]))
            response = client.post("/logout", data={"csrf_token": "test-csrf"})
            assert response.status_code == 302
            cleared = "\n".join(response.headers.getlist("Set-Cookie"))
            assert "dt_settlement_session=;" in cleared and "Path=/settlement/" in cleared
            assert module_request("/settlement/api/state", cookie=logout_cookie)[0] == 401
        finally:
            server.shutdown()
            server.server_close()
            worker.join()
            db.close()

    print("Settlement integration passed: host SSO, admin/operator/viewer, iframe entry, CSRF, revocation and logout.")


if __name__ == "__main__":
    main()

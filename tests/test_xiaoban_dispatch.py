"""Specialty counts, live synchronization and city/district/grid authorization.

Uses only an isolated temporary SQLite database; no production credentials.
"""
import csv
import hashlib
import io
import json
import os
import re
import sqlite3
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path


def main():
    with tempfile.TemporaryDirectory(prefix="ai-xiaoban-") as temp_dir:
        os.environ["DATABASE_PATH"] = str(Path(temp_dir) / "test.db")
        os.environ["UPLOAD_FOLDER"] = str(Path(temp_dir) / "uploads")
        os.environ["APP_TEST_MODE"] = "1"
        os.environ["INITIAL_PASSWORDS_JSON"] = json.dumps({
            name: "isolated-test-password" for name in (
                "admin", "liyang", "jintan", "wujin", "xinbei", "tianning",
                "zhonglou", "jingkai", "zhanke",
            )
        })
        import app as platform
        from flask import template_rendered

        platform.app.config["TESTING"] = True
        db = sqlite3.connect(os.environ["DATABASE_PATH"])
        orgs = dict(db.execute("SELECT code,id FROM organizations"))
        users = dict(db.execute("SELECT username,id FROM users"))
        db.execute("UPDATE users SET must_change_password=0")
        grid1 = db.execute("INSERT INTO grids(organization_id,name) VALUES (?,?)", (orgs["wujin"], "测试网格一")).lastrowid
        grid2 = db.execute("INSERT INTO grids(organization_id,name) VALUES (?,?)", (orgs["wujin"], "测试网格二")).lastrowid
        grid_user = db.execute(
            "INSERT INTO users(username,password_hash,display_name,organization_id,role,grid_id,must_change_password) VALUES (?,?,?,?,?,?,0)",
            ("isolated-grid", "unused", "测试网格", orgs["wujin"], "branch", grid1),
        ).lastrowid
        today = datetime.now(platform.CHINA_TZ)
        monday = (today - timedelta(days=today.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)

        def utc_text(value):
            return value.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

        current, old = utc_text(monday), utc_text(monday - timedelta(days=8))
        ids = {}

        def seed(key, title, org="wujin", status="跟进中", created=old, grid=grid1, deleted=None):
            ids[key] = db.execute(
                """INSERT INTO opportunities(code,title,organization_id,grid_id,customer_name,ai_need,
                amount,stage,owner_name,status,created_by,created_at,updated_at,deleted_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (key, title, orgs[org], grid, "晓伴客户", "测试需求", 10000, "需求沟通",
                 "测试人", status, users["admin"], created, created, deleted),
            ).lastrowid

        seed("missing", "企业智能晓伴政企版", created=current)
        seed("updated", "晓伴已更新")
        seed("signed", "晓伴已签约", status="已签约", created=current)
        seed("other-grid", "晓伴其他网格", grid=grid2)
        seed("xb-missing", "晓伴新北未更新", org="xinbei", grid=None)
        seed("xb-updated", "晓伴新北已更新", org="xinbei", grid=None, created=current)
        seed("future", "晓伴下周边界", org="xinbei", grid=None, status="已签约", created=utc_text(monday + timedelta(days=7)))
        seed("before", "晓伴上周边界", org="xinbei", grid=None, status="已签约", created=utc_text(monday - timedelta(seconds=1)))
        seed("paused", "晓伴暂缓", status="暂缓", created=current)
        seed("invalid", "晓伴失效", status="失效", created=current)
        seed("deleted", "晓伴已删除", deleted=current, created=current)
        seed("unrelated", "其他AI产品", created=current)
        for key in ("updated", "xb-updated"):
            db.execute("INSERT INTO weekly_updates(opportunity_id,week_key,stage,progress,created_by) VALUES (?,?,?,?,?)",
                       (ids[key], platform.current_week(), "需求沟通", "测试进展", users["admin"]))
        db.commit()
        client = platform.app.test_client()

        def sign_in(user):
            with client.session_transaction() as session:
                session.clear()
                session["user_id"] = user
                session["csrf"] = "test-csrf"

        def get_context(url):
            captured = []
            def capture(sender, template, context, **extra):
                captured.append(context)
            template_rendered.connect(capture, platform.app)
            try:
                response = client.get(url)
            finally:
                template_rendered.disconnect(capture, platform.app)
            assert response.status_code == 200, (url, response.status_code)
            return response.get_data(as_text=True), captured[-1]

        assert client.get("/xiaoban").status_code == 302
        assert client.get("/xiaoban/missing-updates").status_code == 302
        assert client.get("/xiaoban/export").status_code == 302
        assert client.get("/xiaoban/materials/manual").status_code == 302
        sign_in(users["admin"])
        html, context = get_context("/xiaoban?per_page=50")
        assert "产品资料下载" in html and "申请免费试用" in html
        assert 'class="btn primary small"' in html and "#xiaoban-deployment" in html and "上传部署方案" in html
        assert html.index("产品资料下载") < html.index('id="xiaoban-overview"')
        assert "12 月目标" not in html
        assert 'href="/xiaoban/missing-updates?per_page=50"' in html
        assert 'id="weekly-followup-board"' not in html
        missing_html, missing_context = get_context("/xiaoban/missing-updates?per_page=50")
        assert 'id="weekly-followup-board"' in missing_html and 'id="opportunity-ledger"' not in missing_html
        assert 'action="/xiaoban/missing-updates#weekly-followup-board"' in missing_html
        assert 'href="/xiaoban?per_page=50#opportunity-ledger"' in missing_html
        assert missing_context["missing_total_rows"] == context["missing_total_rows"]
        ordinary_html, _ = get_context("/opportunities")
        assert "产品资料下载" not in ordinary_html
        reports_url = "/xiaoban/district-reports"
        this_week = platform.current_week()
        assert "查看区县周进展" in html
        report_data = {"csrf_token":"test-csrf", "week_key":this_week, "content":"本周已对接两家客户。"}
        assert client.post(reports_url, data=report_data).status_code == 403
        sign_in(users["wujin"])
        branch_html, _ = get_context("/xiaoban")
        assert "填写区县周进展" in branch_html
        assert client.post(reports_url, data=report_data).status_code == 302
        assert client.post(reports_url, data={**report_data, "organization_id":orgs["xinbei"],
                                             "content":"本周已完成两家客户的演示。"}).status_code == 302
        assert client.post(reports_url, data={**report_data, "week_key":"2020-W01"}).status_code == 302
        assert list(db.execute("SELECT organization_id,week_key,content FROM xiaoban_district_reports")) == [
            (orgs["wujin"], this_week, "本周已完成两家客户的演示。")
        ]
        assert "保存修改" in client.get(reports_url).get_data(as_text=True)
        sign_in(users["xinbei"])
        assert "本周已完成两家客户的演示。" not in client.get(reports_url).get_data(as_text=True)
        sign_in(users["admin"])
        city_report, report_context = get_context(reports_url)
        assert "本周已完成两家客户的演示。" in city_report and "未提交" in city_report
        assert len(report_context["reports"]) == 8 and sum(bool(r["content"]) for r in report_context["reports"]) == 1
        sign_in(grid_user)
        assert client.get(reports_url).status_code == 403
        assert client.post(reports_url, data=report_data).status_code == 403
        for key, (filename, _) in platform.XIAOBAN_MATERIALS.items():
            with client.get(f"/xiaoban/materials/{key}") as response:
                assert response.status_code == 200
                assert response.headers["Content-Disposition"].startswith("attachment;")
                assert response.mimetype == "application/octet-stream"
                assert response.headers["X-Content-Type-Options"] == "nosniff"
                assert response.data == (Path(platform.app.config["XIAOBAN_MATERIAL_FOLDER"]) / filename).read_bytes()
        assert client.get("/xiaoban/materials/unlisted").status_code == 404
        sign_in(users["admin"])
        totals = context["xiaoban_overview"][1]
        assert totals == {"total": 8, "new_this_week": 3, "missing": 3, "visited": 2, "planned": 0, "deployed": 0}, totals
        assert context["total_rows"] == 8 and context["missing_total_rows"] == 3
        assert [r["code"] for r in context["xiaoban_overview"][0]] == [
            "wujin", "xinbei", "tianning", "zhonglou", "jingkai", "liyang", "jintan", "zhanke",
        ]
        zero_row = next(r for r in context["xiaoban_overview"][0] if r["code"] == "liyang")
        assert (zero_row["total"], zero_row["new_this_week"], zero_row["missing"]) == (0, 0, 0)
        nav = html.split('<nav class="dashboard-topnav"', 1)[1].split("</nav>", 1)[0]
        assert nav.index("商机台账") < nav.index("晓伴政企版") < nav.index("AI标准产品")
        assert re.search(r'class="active"[^>]*href="/xiaoban"', nav)
        assert 'href="#inactive-filters"' in html and 'id="inactive-opportunity-list"' in html
        assert [r["id"] for r in context["inactive_opportunities"]] == [ids["paused"], ids["invalid"]]
        assert "其他AI产品" not in html and "晓伴暂缓" in html and "晓伴已删除" not in html
        assert "晓伴失效" in html and 'name="inactive_per_page"' not in html
        invalid_html, invalid = get_context("/xiaoban?inactive_status=失效")
        assert [r["id"] for r in invalid["inactive_opportunities"]] == [ids["invalid"]]
        assert invalid["inactive_query_args"]["inactive_status"] == "失效"
        assert "晓伴暂缓" not in invalid_html and "晓伴失效" in invalid_html
        assert all(r["status"] != "已签约" for r in context["missing_updates"])
        assert 'action="/xiaoban#' in html and 'formaction="/xiaoban/export"' in html
        for query, page, size in (("", 1, 5), ("?page=2&per_page=5&missing_page=3", 2, 3)):
            full_html, full = get_context("/xiaoban" + query)
            assert full["page"] == page and full["missing_page"] == 1
            assert len(full["opportunities"]) == size and full["total_rows"] == 8
            assert len(full["missing_updates"]) == full["missing_total_rows"] == 3
            assert 'name="per_page"' in full_html and 'name="missing_per_page"' not in full_html
            assert 'class="pagination"' in full_html and full_html.count("全量展示") == 1
        _, filtered = get_context("/xiaoban?org=xinbei&missing_org=xinbei")
        assert filtered["total_rows"] == 4 and filtered["missing_total_rows"] == 1
        _, searched = get_context("/xiaoban?q=其他AI产品&missing_q=其他AI产品")
        assert searched["total_rows"] == searched["missing_total_rows"] == 0
        assert searched["xiaoban_overview"][1] == totals
        exported = list(csv.reader(io.StringIO(client.get("/xiaoban/export").get_data(as_text=True))))
        assert len(exported) == 9 and all("晓伴" in row[1] for row in exported[1:])

        # Normal ledger still has all active products and its inactive list.
        normal, normal_context = get_context("/opportunities?per_page=50")
        assert normal_context["total_rows"] == 9 and 'id="inactive-opportunity-list"' in normal
        assert "其他AI产品" in normal and "晓伴暂缓" in normal
        for key in ("missing", "paused", "invalid"):
            assert f'/opportunities/{ids[key]}#xiaoban-deployment' in normal
            assert f'/opportunities/{ids[key]}#xiaoban-local-deployment' in normal
        assert f'/opportunities/{ids["unrelated"]}#xiaoban-deployment' not in normal
        normal, normal_context = get_context("/opportunities")
        assert len(normal_context["opportunities"]) == 5 and 'name="per_page"' in normal

        # Both active lists paginate independently while the paused list stays full.
        extras = []
        for index in range(55):
            seed(f"bulk-{index}", f"晓伴全量测试{index}")
            extras.append(ids[f"bulk-{index}"])
        for index in range(6):
            seed(f"paused-{index}", f"晓伴暂缓全量测试{index}", status="暂缓", grid=grid2)
            extras.append(ids[f"paused-{index}"])
        db.commit()
        full_html, first = get_context("/xiaoban")
        assert len(first["opportunities"]) == len(first["missing_updates"]) == 5
        assert first["total_rows"] == 63 and first["missing_total_rows"] == 58
        assert 'missing_page=2' not in full_html and 'page=2' in full_html
        missing_html, _ = get_context("/xiaoban/missing-updates")
        assert '/xiaoban/missing-updates?missing_page=2#weekly-followup-board' in missing_html
        _, next_missing = get_context("/xiaoban/missing-updates?missing_page=2")
        assert next_missing["missing_page"] == 2 and len(next_missing["missing_updates"]) == 5
        _, full = get_context("/xiaoban?page=2&missing_page=3&inactive_per_page=5&inactive_page=99")
        assert full["page"] == 2 and full["missing_page"] == 3
        for key in ("opportunities", "missing_updates"):
            assert len(full[key]) == 5
            assert not ({r["id"] for r in first[key]} & {r["id"] for r in full[key]})
        assert len(full["inactive_opportunities"]) == full["inactive_total_rows"] == 8
        for scoped_user, expected_rows, expected_missing in ((users["wujin"], 59, 57), (grid_user, 58, 56)):
            sign_in(scoped_user)
            scoped_html, branch = get_context("/xiaoban?page=2&per_page=5")
            assert len(branch["opportunities"]) == branch["total_rows"] == expected_rows
            assert branch["page"] == 1 and 'name="per_page"' not in scoped_html
            assert branch["xiaoban_overview"] == first["xiaoban_overview"]
            assert "全市合计" in scoped_html and "新北区" in scoped_html and "晓伴新北未更新" not in scoped_html
            detail_html, detail = get_context("/xiaoban/missing-updates?missing_page=2&missing_per_page=5")
            assert len(detail["missing_updates"]) == detail["missing_total_rows"] == expected_missing
            assert detail["missing_page"] == 1 and 'name="missing_per_page"' not in detail_html
        sign_in(grid_user)
        _, scoped_paused = get_context("/xiaoban?inactive_org=xinbei&inactive_grid="+str(grid2))
        assert [r["id"] for r in scoped_paused["inactive_opportunities"]] == [ids["paused"], ids["invalid"]]
        sign_in(users["admin"])
        db.executemany("DELETE FROM opportunities WHERE id=?", [(value,) for value in extras])
        db.commit()

        # Global aggregates are public to logged-in users; full details stay scoped.
        for user, expected, missing_count in ((users["wujin"], 4, 2), (grid_user, 3, 1)):
            sign_in(user)
            html, scoped = get_context("/xiaoban?org=xinbei&grid=999&missing_org=xinbei&missing_grid=999")
            if user == grid_user:
                assert scoped["total_rows"] == expected and scoped["missing_total_rows"] == missing_count
            else:
                # An outside grid filter may narrow to zero, never expand visibility.
                assert scoped["total_rows"] == scoped["missing_total_rows"] == 0
            html, scoped = get_context("/xiaoban")
            assert scoped["total_rows"] == expected and scoped["missing_total_rows"] == missing_count
            assert scoped["xiaoban_overview"][1] == totals
            assert "晓伴新北未更新" not in html
            _, scoped_detail = get_context("/xiaoban/missing-updates?missing_org=xinbei")
            assert scoped_detail["missing_total_rows"] == missing_count
            assert all(r["organization_id"] == orgs["wujin"] for r in scoped_detail["missing_updates"])
            assert client.get(f"/opportunities/{ids['xb-missing']}").status_code == 403
            export_rows = list(csv.reader(io.StringIO(client.get("/xiaoban/export?org=xinbei").get_data(as_text=True))))
            assert len(export_rows) == expected + 1
        assert client.get(f"/opportunities/{ids['other-grid']}").status_code == 403

        # Saving a weekly update through the original route updates both views.
        response = client.post(f"/opportunities/{ids['missing']}/weekly", data={
            "csrf_token": "test-csrf", "progress": "通过专栏完成跟进", "stage": "需求沟通",
        })
        assert response.status_code == 302
        _, synced = get_context("/xiaoban")
        assert synced["missing_total_rows"] == 0 and synced["xiaoban_overview"][1]["missing"] == 2
        assert db.execute("SELECT COUNT(*) FROM weekly_updates WHERE opportunity_id=?", (ids["missing"],)).fetchone()[0] == 1
        sign_in(users["admin"])
        db.execute("UPDATE opportunities SET title='改名后普通产品' WHERE id=?", (ids["missing"],))
        db.commit()
        _, renamed = get_context("/xiaoban")
        assert renamed["total_rows"] == 7
        assert renamed["xiaoban_overview"][1] == {"total": 7, "new_this_week": 2, "missing": 2, "visited": 2, "planned": 0, "deployed": 0}
        db.execute("UPDATE opportunities SET title='新增晓伴识别' WHERE id=?", (ids["unrelated"],))
        db.commit()
        _, renamed = get_context("/xiaoban")
        assert renamed["total_rows"] == 8 and renamed["xiaoban_overview"][1]["missing"] == 3
        # A visit and weekly report on one opportunity must count only once.
        for key in ("updated", "other-grid", "paused", "deleted"):
            db.execute(
                """INSERT INTO visits(opportunity_id,visit_date,method,purpose,feedback,created_by)
                   VALUES (?,?,'现场','沟通','测试反馈',?)""",
                (ids[key], current[:10], users["admin"]),
            )
        db.commit()
        deployed_id = ids["other-grid"]
        endpoint = f"/opportunities/{deployed_id}/xiaoban-deployment"
        assert client.get(f"/opportunities/{deployed_id}").status_code == 200
        plan = (Path(platform.app.config["XIAOBAN_MATERIAL_FOLDER"]) / "features.docx").read_bytes()
        sign_in(grid_user)
        assert client.post(endpoint, data={"csrf_token": "test-csrf", "local_deployed": "1"}).status_code == 403
        assert client.get(endpoint + "/plan").status_code == 403
        sign_in(users["wujin"])
        bad = client.post(endpoint, data={"csrf_token": "test-csrf", "local_deployed": "1", "deployment_plan": (io.BytesIO(b"invalid"), "fake.docx")})
        branch_html, _ = get_context("/opportunities?per_page=50")
        branch_row = next(r for r in branch_html.split("<tr") if f'/opportunities/{deployed_id}#xiaoban-deployment' in r)
        assert "上传部署方案" in branch_row
        assert f'/opportunities/{ids["xb-missing"]}#xiaoban-deployment' not in branch_html
        assert bad.status_code == 302
        assert db.execute("SELECT local_deployed, deployment_plan_path FROM opportunities WHERE id=?", (deployed_id,)).fetchone() == (0, None)
        response = client.post(endpoint, data={"csrf_token": "test-csrf", "local_deployed": "1", "deployment_plan": (io.BytesIO(plan), "部署方案.docx")})
        assert response.status_code == 302
        with client.get(endpoint + "/plan") as download:
            assert download.status_code == 200 and download.data == plan
            assert download.headers["Content-Disposition"].startswith("attachment;")
        branch_html, _ = get_context("/opportunities?per_page=50")
        assert any("修改部署方案" in r and "已上传方案" in r for r in branch_html.split("<tr")
                   if f'/opportunities/{deployed_id}#xiaoban-deployment' in r)
        detail = client.get(f"/opportunities/{deployed_id}").get_data(as_text=True)
        plan_panel = detail.split('id="xiaoban-deployment"', 1)[1].split("</section>", 1)[0]
        confirm_panel = detail.split('id="xiaoban-local-deployment"', 1)[1].split("</section>", 1)[0]
        assert "数智办部署方案" in plan_panel and 'name="deployment_plan"' in plan_panel
        assert 'name="evidence"' not in plan_panel and 'name="deployment_plan"' not in confirm_panel
        assert "本地化部署审核" in branch_html and "本地化部署审核" in confirm_panel
        assert "只有实际完成本地化部署后，才可以提交审核。" in confirm_panel and 'name="evidence"' in confirm_panel
        assert db.execute("SELECT local_deployed FROM opportunities WHERE id=?", (deployed_id,)).fetchone()[0] == 0
        submit_url = endpoint + "/submit"
        request_data = {"csrf_token": "test-csrf", "deployed_on": today.date().isoformat(), "description": "内网已安装并通过试用"}
        submission = client.post(submit_url, data={**request_data, "evidence": (io.BytesIO(plan), "验收证明.docx")})
        assert submission.status_code == 302 and submission.location.endswith("#xiaoban-local-deployment")
        assert client.post(submit_url, data=request_data).status_code == 302
        review_id, review_status = db.execute("SELECT id,status FROM xiaoban_deployment_reviews WHERE opportunity_id=?", (deployed_id,)).fetchone()
        assert review_status == "pending"
        assert db.execute("SELECT COUNT(*) FROM xiaoban_deployment_reviews").fetchone()[0] == 1
        review_url = f"{endpoint}/reviews/{review_id}"
        queue = "/xiaoban/deployment-reviews"
        assert client.get(queue).status_code == 403
        assert client.post(review_url, data={"csrf_token": "test-csrf", "decision": "approved"}).status_code == 403
        with client.get(review_url + "/evidence") as download:
            assert download.status_code == 200 and download.data == plan
        sign_in(grid_user)
        assert client.get(review_url + "/evidence").status_code == 403
        assert client.post(submit_url, data=request_data).status_code == 403
        other_admin = db.execute(
            "INSERT INTO users(username,password_hash,display_name,organization_id,role,must_change_password) VALUES(?,?,?,?,?,0)",
            ("other-city", "unused", "其他市管理员", orgs["city"], "city"),
        ).lastrowid
        db.commit()
        sign_in(other_admin)
        assert client.get(queue).status_code == 403
        assert client.post(review_url, data={"csrf_token": "test-csrf", "decision": "approved"}).status_code == 403
        sign_in(users["admin"])
        pending_html, pending = get_context("/xiaoban")
        assert "部署审核（待审 1 条）" in pending_html
        assert pending["xiaoban_overview"][1]["planned"] == 1 and pending["xiaoban_overview"][1]["deployed"] == 0
        assert deployed_id in {r["id"] for r in pending["missing_updates"]}
        queue_html = client.get(queue).get_data(as_text=True)
        assert "查看并审核" in queue_html and f'/opportunities/{deployed_id}#xiaoban-local-deployment' in queue_html
        assert client.post(review_url, data={"csrf_token": "test-csrf", "decision": "returned"}).status_code == 302
        assert db.execute("SELECT status FROM xiaoban_deployment_reviews WHERE id=?", (review_id,)).fetchone()[0] == "pending"
        assert client.post(review_url, data={"csrf_token": "test-csrf", "decision": "returned", "review_note": "请补充验收情况"}).status_code == 302
        assert db.execute("SELECT status,reviewed_by,review_note FROM xiaoban_deployment_reviews WHERE id=?", (review_id,)).fetchone() == ("returned", users["admin"], "请补充验收情况")
        sign_in(users["wujin"])
        assert "请补充验收情况" in client.get(f"/opportunities/{deployed_id}").get_data(as_text=True)
        assert client.post(submit_url, data=request_data).status_code == 302
        second = db.execute("SELECT MAX(id) FROM xiaoban_deployment_reviews").fetchone()[0]
        assert second != review_id
        sign_in(users["admin"])
        assert client.post(review_url, data={"csrf_token": "test-csrf", "decision": "approved"}).status_code == 302
        assert db.execute("SELECT local_deployed FROM opportunities WHERE id=?", (deployed_id,)).fetchone()[0] == 0
        assert client.post(f"{endpoint}/reviews/{second}", data={"csrf_token": "test-csrf", "decision": "approved"}).status_code == 302
        assert db.execute("SELECT status,reviewed_by FROM xiaoban_deployment_reviews WHERE id=?", (second,)).fetchone() == ("approved", users["admin"])
        deployment_html, deployment = get_context("/xiaoban?page=2")
        assert deployment["xiaoban_overview"][1] == {"total": 8, "new_this_week": 3, "missing": 2, "visited": 3, "planned": 1, "deployed": 1}
        assert deployment["opportunities"][-1]["id"] == deployed_id
        assert all(r["id"] != deployed_id for r in deployment["missing_updates"])
        assert deployment["missing_total_rows"] == 2
        assert not deployment["opportunities"][-1]["stale_two_weeks"]
        assert "已完成本地部署" in deployment_html and "无需周更" in deployment_html
        deployed_markup = next(block for block in deployment_html.split("<tr") if f'/opportunities/{deployed_id}#xiaoban-deployment' in block)
        assert "修改部署方案" in deployed_markup and "已上传方案" in deployed_markup
        assert "无需更新" in deployed_markup and "待更新" not in deployed_markup
        _, dashboard = get_context("/")
        assert all(r["id"] != deployed_id for key in ("missing_rows", "stale_rows") for r in dashboard[key])
        weekly_path = f"/opportunities/{deployed_id}/weekly"
        assert client.get(weekly_path).status_code == 302
        assert client.post(weekly_path, data={"csrf_token": "test-csrf", "progress": "不能新建周进展"}).status_code == 302
        assert db.execute("SELECT COUNT(*) FROM weekly_updates WHERE opportunity_id=?", (deployed_id,)).fetchone()[0] == 0
        assert db.execute("SELECT status FROM opportunities WHERE id=?", (deployed_id,)).fetchone()[0] == "跟进中"
        assert client.post(endpoint, data={"csrf_token": "test-csrf", "local_deployed": "0"}).status_code == 302
        assert db.execute("SELECT local_deployed, deployment_plan_name FROM opportunities WHERE id=?", (deployed_id,)).fetchone() == (1, "部署方案.docx")
        detail_html = client.get(f"/opportunities/{deployed_id}").get_data(as_text=True)
        assert "删除方案" in detail_html
        plan_path = db.execute("SELECT deployment_plan_path FROM opportunities WHERE id=?", (deployed_id,)).fetchone()[0]
        delete_url = endpoint + "/plan/delete"
        delete_data = {"csrf_token": "test-csrf", "plan_token": hashlib.sha256(plan_path.encode()).hexdigest()}
        sign_in(grid_user)
        assert client.post(delete_url, data=delete_data).status_code == 403
        sign_in(users["wujin"])
        assert client.post(delete_url, data={"plan_token": delete_data["plan_token"]}).status_code == 400
        assert client.post(delete_url, data={**delete_data, "plan_token": "stale"}).status_code == 302
        assert client.get(endpoint + "/plan").status_code == 200
        assert client.post(delete_url, data=delete_data).status_code == 302
        assert client.get(endpoint + "/plan").status_code == 404
        assert client.post(delete_url, data=delete_data).status_code == 302
        assert db.execute("SELECT local_deployed, deployment_plan_name, deployment_plan_path FROM opportunities WHERE id=?", (deployed_id,)).fetchone() == (1, None, None)
        assert (Path(platform.app.config["UPLOAD_FOLDER"]) / plan_path).is_file()
        _, after_delete = get_context("/xiaoban")
        assert after_delete["xiaoban_overview"][1]["planned"] == 0
        assert after_delete["xiaoban_overview"][1]["deployed"] == 1
        assert "删除方案" not in client.get(f"/opportunities/{deployed_id}").get_data(as_text=True)
        assert client.post(f"/opportunities/{ids['missing']}/xiaoban-deployment", data={"csrf_token": "test-csrf", "local_deployed": "1"}).status_code == 404
        db.close()
        print("PASS: xiaoban matching, China-week boundaries, states, zero counts, filtering, pagination, exports, three-role permissions and live synchronization")


if __name__ == "__main__":
    main()

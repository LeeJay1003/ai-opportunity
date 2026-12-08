"""Signed status is separate from the current stage and weekly follow-up.

This test uses a temporary database and never touches production data.
"""

import json
import os
import re
import sqlite3
import tempfile
from pathlib import Path


def main():
    with tempfile.TemporaryDirectory(prefix="ai-signed-followup-") as temp_dir:
        os.environ["DATABASE_PATH"] = str(Path(temp_dir) / "test.db")
        os.environ["UPLOAD_FOLDER"] = str(Path(temp_dir) / "uploads")
        os.environ["APP_TEST_MODE"] = "1"
        os.environ["INITIAL_PASSWORDS_JSON"] = json.dumps({
            name: "test-only-strong-password"
            for name in (
                "admin", "liyang", "jintan", "wujin", "xinbei",
                "tianning", "zhonglou", "jingkai", "zhanke",
            )
        })

        import app as platform

        db = sqlite3.connect(os.environ["DATABASE_PATH"])
        org_id = db.execute("SELECT id FROM organizations WHERE code='xinbei'").fetchone()[0]
        user_id = db.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
        db.execute("UPDATE users SET must_change_password=0 WHERE id=?", (user_id,))
        for code, title, status in (
            ("TEST-SIGNED", "已签约测试商机", "已签约"),
            ("TEST-ACTIVE", "跟进中测试商机", "跟进中"),
        ):
            db.execute(
                """INSERT INTO opportunities
                (code,title,organization_id,customer_name,ai_need,amount,stage,
                 owner_name,status,created_by,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (code, title, org_id, "测试客户", "测试需求", 10000,
                 "需求沟通", "测试人", status, user_id,
                 "2026-08-01 00:00:00", "2026-08-01 00:00:00"),
            )
        signed_id = db.execute(
            "SELECT id FROM opportunities WHERE code='TEST-SIGNED'"
        ).fetchone()[0]
        db.execute(
            """INSERT INTO weekly_updates
            (opportunity_id,week_key,stage,progress,created_by)
            VALUES (?,?,?,?,?)""",
            (signed_id, platform.current_week(), "已签约", "签约前已填报的进展", user_id),
        )
        visit_id = db.execute(
            """INSERT INTO visits
            (opportunity_id,visit_date,method,purpose,feedback,created_by)
            VALUES (?,?,?,?,?,?)""",
            (signed_id, "2026-08-01", "上门拜访", "签约前拜访", "签约前的客户反馈", user_id),
        ).lastrowid
        db.commit()

        client = platform.app.test_client()
        with client.session_transaction() as session:
            session["user_id"] = user_id
            session["csrf"] = "test-csrf-token"

        ledger_response = client.get("/opportunities")
        assert ledger_response.status_code == 200
        ledger = ledger_response.get_data(as_text=True)
        assert re.search(r"本周应更新</span><strong>1</strong>", ledger)
        assert re.search(r"已更新</span><strong[^>]*>0</strong>", ledger)
        missing_board = ledger.split('<section id="weekly-followup-board"', 1)[1].split(
            '<form id="ledger-filters"', 1
        )[0]
        assert "跟进中测试商机" in missing_board
        assert "已签约测试商机" not in missing_board
        signed_row = next(
            row for row in re.findall(r"<tr[^>]*>.*?</tr>", ledger, re.S)
            if "已签约测试商机" in row
        )
        assert "无需更新" in signed_row
        assert "填报每周进展" not in signed_row
        assert "拜访情况记录" not in signed_row

        detail = client.get(f"/opportunities/{signed_id}").get_data(as_text=True)
        assert "已签约，无需再填报进展和拜访反馈" in detail
        assert "填报本周进展" not in detail
        assert "＋ 拜访反馈" not in detail
        assert "签约前已填报的进展" in detail
        assert "签约前的客户反馈" in detail
        assert client.get(f"/opportunities/{signed_id}/visits/{visit_id}/edit").status_code == 200

        for method in (
            client.get,
            lambda url: client.post(url, data={
                "progress": "不应新增", "csrf_token": "test-csrf-token",
            }),
        ):
            response = method(f"/opportunities/{signed_id}/weekly")
            assert response.status_code == 302, response.status_code
        assert db.execute(
            "SELECT COUNT(*) FROM weekly_updates WHERE opportunity_id=?", (signed_id,)
        ).fetchone()[0] == 1
        for method in (
            client.get,
            lambda url: client.post(url, data={
                "visit_date": "2026-09-20", "purpose": "不应新增",
                "feedback": "不应新增", "csrf_token": "test-csrf-token",
            }),
        ):
            response = method(f"/opportunities/{signed_id}/visits/new")
            assert response.status_code == 302, response.status_code
        assert db.execute(
            "SELECT COUNT(*) FROM visits WHERE opportunity_id=?", (signed_id,)
        ).fetchone()[0] == 1

        dashboard = client.get("/").get_data(as_text=True)
        assert "各区县商机规模" in dashboard
        assert "本周新增商机分布" not in dashboard
        assert 'data-dashboard-donut="count"' in dashboard
        assert 'data-dashboard-trend' in dashboard
        assert "常州市各区县有效商机分布" in dashboard
        overview_data = json.loads(re.search(
            r'<script type="application/json" id="org-overview-data">(.*?)</script>',
            dashboard, re.S,
        ).group(1))
        xinbei_overview = next(row for row in overview_data if row["name"] == "新北区")
        assert xinbei_overview["total"] == 2
        assert xinbei_overview["amount"] == 20000
        xinbei_row = next(
            row for row in re.findall(r'<div class="completion-row[^>]*>.*?</div>', dashboard, re.S)
            if "<b>新北区</b>" in row
        )
        assert 'data-effective-total="2"' in xinbei_row
        assert 'data-followup-total="1"' in xinbei_row
        assert 'data-updated="0"' in xinbei_row

        active_id = db.execute(
            "SELECT id FROM opportunities WHERE code='TEST-ACTIVE'"
        ).fetchone()[0]
        db.execute(
            """INSERT INTO weekly_updates
            (opportunity_id,week_key,stage,progress,created_by)
            VALUES (?,?,?,?,?)""",
            (active_id, platform.current_week(), "需求沟通", "本周正常跟进", user_id),
        )
        db.commit()
        completed_ledger = client.get("/opportunities").get_data(as_text=True)
        assert re.search(r"本周应更新</span><strong>1</strong>", completed_ledger)
        assert re.search(r"已更新</span><strong[^>]*>1</strong>", completed_ledger)
        assert "<strong>100%</strong>" in completed_ledger

        assert "已签约" not in platform.STAGES
        for url in ("/opportunities/new", f"/opportunities/{active_id}/weekly"):
            form = client.get(url).get_data(as_text=True)
            stage_select = re.search(r'<select name="stage">(.*?)</select>', form, re.S).group(1)
            assert "已签约" not in stage_select

        # Simulate a pre-migration signed stage in an existing production record.
        db.execute("UPDATE opportunities SET stage='已签约' WHERE id=?", (signed_id,))
        db.execute("DELETE FROM schema_migrations WHERE version=4")
        db.commit()
        platform.apply_migrations(db)
        assert db.execute(
            "SELECT stage,status FROM opportunities WHERE id=?", (signed_id,)
        ).fetchone() == ("合同流程", "已签约")
        assert db.execute(
            "SELECT stage FROM weekly_updates WHERE opportunity_id=?", (signed_id,)
        ).fetchone()[0] == "已签约"

        db.close()
        print("PASS: signed follow-up excluded, stage normalized, history preserved")


if __name__ == "__main__":
    main()

"""Regression check for separating paused and invalid opportunities.

Run with Flask installed: python3 tests/test_invalid_ledger.py
The test only uses a temporary database and never touches production data.
"""

import json
import os
import re
import sqlite3
import tempfile
from pathlib import Path


def main():
    with tempfile.TemporaryDirectory(prefix="ai-ledger-check-") as temp_dir:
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
        city_org = db.execute("SELECT id FROM organizations WHERE code='city'").fetchone()[0]
        city_user = db.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
        db.execute("UPDATE users SET must_change_password=0 WHERE id=?", (city_user,))
        samples = (
            ("有效1", "跟进中", "2026-09-10"),
            ("失效1", "失效", "2026-09-18"),
            ("有效2", "已签约", "2026-09-12"),
            ("失效2", "失效", "2026-09-17"),
            ("有效3", "跟进中", "2026-09-11"),
            ("有效4", "暂缓", "2026-09-09"),
        )
        opportunity_ids = {}
        for index, (title, status, changed) in enumerate(samples, 1):
            cursor = db.execute(
                """INSERT INTO opportunities(
                    code,title,organization_id,customer_name,ai_need,amount,
                    stage,owner_name,status,created_by,created_at,updated_at,invalid_reason
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    f"TEST-{index}", title, city_org, "测试客户", "测试需求",
                    10000, "需求沟通", "测试人", status, city_user, changed,
                    changed, "测试失效原因" if status == "失效" else None,
                ),
            )
            opportunity_ids[title] = cursor.lastrowid
        db.commit()
        db.close()

        client = platform.app.test_client()
        with client.session_transaction() as session:
            session["user_id"] = city_user

        def page(url):
            response = client.get(url)
            assert response.status_code == 200, response.status_code
            return response.get_data(as_text=True)

        def section_titles(html, section_id):
            match = re.search(
                rf'<section id="{section_id}".*?</section>', html, re.S,
            )
            assert match, section_id
            return re.findall(
                r'<a class="table-title"[^>]*>([^<]+)</a>', match.group(0),
            ), match.group(0)

        html = page("/opportunities?per_page=5&inactive_per_page=5")
        active_titles, active_html = section_titles(html, "opportunity-ledger")
        inactive_titles, inactive_html = section_titles(html, "inactive-opportunity-list")
        invalid_html = page("/opportunities?inactive_status=失效")
        invalid_titles, _ = section_titles(invalid_html, "inactive-opportunity-list")
        missing_titles, missing_html = section_titles(html, "weekly-followup-board")

        assert active_titles == ["有效3", "有效1", "有效2"]
        assert inactive_titles == ["有效4", "失效1", "失效2"]
        assert invalid_titles == ["失效1", "失效2"]
        assert "有效4" not in active_html and "失效1" not in active_html
        assert 'class="paused-row"' in inactive_html
        assert 'class="invalid-row"' in inactive_html
        assert "暂缓 · 无需每周更新" in inactive_html
        assert "失效 · 无需每周更新" in inactive_html
        assert "有效1" in missing_titles and "有效3" in missing_titles
        assert "有效4" not in missing_html and "失效1" not in missing_html
        assert "有效2" not in missing_html

        dashboard = page("/")
        assert re.search(r"<span>有效商机</span>.*?<strong>3</strong>", dashboard, re.S)
        assert re.search(r"预计金额</span>.*?<strong>3\.0</strong>", dashboard, re.S)

        for title in ("有效4", "失效1"):
            response = client.get(f"/opportunities/{opportunity_ids[title]}/weekly")
            assert response.status_code == 302
            assert f"/opportunities/{opportunity_ids[title]}" in response.headers["Location"]

        export = client.get("/opportunities/export")
        exported = export.get_data(as_text=True)
        assert "有效1" in exported and "有效2" in exported
        assert "有效4" not in exported and "失效1" not in exported
        print("PASS: paused/invalid separation, statistics, weekly guards, and export scope")


if __name__ == "__main__":
    main()

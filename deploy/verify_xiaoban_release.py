"""Read-only live HTTP smoke check. Run with the target service environment loaded."""
import re
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import app as platform


def main():
    base = sys.argv[1].rstrip("/")
    app = platform.app
    with app.app_context():
        db = platform.get_db()
        week = platform.current_week()
        expected = db.execute(
            """SELECT COUNT(*) FROM opportunities WHERE title LIKE ?
            AND deleted_at IS NULL AND status NOT IN ('暂缓','失效')""", ("%晓伴%",),
        ).fetchone()[0]
        expected_missing = db.execute(
            """SELECT COUNT(*) FROM opportunities p WHERE title LIKE ?
            AND deleted_at IS NULL AND status NOT IN ('暂缓','失效','已签约')
            AND NOT EXISTS(SELECT 1 FROM weekly_updates w WHERE w.opportunity_id=p.id AND w.week_key=?)""",
            ("%晓伴%", week),
        ).fetchone()[0]
        expected_deployment = db.execute(
            """SELECT COALESCE(SUM(p.id IN (SELECT opportunity_id FROM visits)
                OR p.id IN (SELECT opportunity_id FROM weekly_updates)),0),
                COUNT(deployment_plan_path), COALESCE(SUM(local_deployed),0)
                FROM opportunities p
                WHERE title LIKE ? AND deleted_at IS NULL AND status NOT IN ('暂缓','失效')""",
            ("%晓伴%",),
        ).fetchone()
        roles = (
            ("city", "role='city'"),
            ("district", "role='branch' AND grid_id IS NULL"),
            ("grid", "role='branch' AND grid_id IS NOT NULL"),
        )
        for label, predicate in roles:
            user = db.execute(f"SELECT * FROM users WHERE active=1 AND must_change_password=0 AND {predicate} ORDER BY id LIMIT 1").fetchone()
            if not user:
                print(f"SKIP live {label}: no eligible existing account; isolated permission test covers this role")
                continue
            cookie = app.session_interface.get_signing_serializer(app).dumps({"user_id": user["id"]})
            headers = {"Cookie": f"session={cookie}"}
            with urlopen(Request(base + "/xiaoban?per_page=5&page=3&missing_per_page=5&missing_page=2", headers=headers), timeout=20) as response:
                assert response.status == 200
                html = response.read().decode()
            assert 'id="xiaoban-overview"' in html and 'id="inactive-opportunity-list"' not in html
            assert 'name="per_page"' not in html and 'name="missing_per_page"' not in html
            assert 'class="pagination"' not in html and "全量展示" in html
            metrics = html.split('<div class="xiaoban-metrics">', 1)[1].split('<div class="table-wrap">', 1)[0]
            counts = [int(value) for value in re.findall(r"<strong>(\d+)<small>", metrics)]
            assert counts[0] == expected and counts[2] == expected_missing, (label, counts)
            assert counts[3:] == list(expected_deployment), (label, counts)
            scope_sql, scope_params = "", ()
            if user["role"] != "city":
                scope_sql = " AND p.grid_id=?" if user["grid_id"] is not None else " AND p.organization_id=?"
                scope_params = (user["grid_id"] if user["grid_id"] is not None else user["organization_id"],)
            for section_id, missing_only in (("opportunity-ledger", False), ("weekly-followup-board", True)):
                section = re.search(rf'<section id="{section_id}".*?</section>', html, re.S).group(0)
                displayed = len(re.findall(r'class="table-title"', section))
                where = "p.deleted_at IS NULL AND p.title LIKE ? AND p.status NOT IN ('暂缓','失效')"
                query_params = ("%晓伴%",)
                if missing_only:
                    where += " AND p.status!='已签约' AND NOT EXISTS(SELECT 1 FROM weekly_updates w WHERE w.opportunity_id=p.id AND w.week_key=?)"
                    query_params += (week,)
                expected_rows = db.execute("SELECT COUNT(*) FROM opportunities p WHERE " + where + scope_sql, query_params + scope_params).fetchone()[0]
                assert displayed == expected_rows, (label, section_id, displayed, expected_rows)
                section_ids = [int(value) for value in re.findall(r'class="table-title" href="/opportunities/(\d+)"', section)]
                deployed_flags = [db.execute("SELECT local_deployed FROM opportunities WHERE id=?", (value,)).fetchone()[0] for value in section_ids]
                assert deployed_flags == sorted(deployed_flags), (label, section_id)
            ids = set(int(value) for value in re.findall(r'class="table-title" href="/opportunities/(\d+)"', html))
            if ids:
                detail = next(iter(ids))
                with urlopen(Request(base + f"/opportunities/{detail}", headers=headers), timeout=20) as response:
                    assert "是否完成本地部署" in response.read().decode()
            for opportunity_id in ids:
                row = db.execute("SELECT * FROM opportunities WHERE id=?", (opportunity_id,)).fetchone()
                assert "晓伴" in row["title"] and row["deleted_at"] is None
                assert row["status"] not in ("暂缓", "失效")
                if user["role"] != "city":
                    assert row["grid_id"] == user["grid_id"] if user["grid_id"] is not None else row["organization_id"] == user["organization_id"]
            nav = html.split('<nav class="dashboard-topnav"', 1)[1].split("</nav>", 1)[0]
            assert nav.index("商机台账") < nav.index("晓伴政企版") < nav.index("AI标准产品")
            with urlopen(Request(base + "/opportunities", headers=headers), timeout=20) as response:
                assert response.status == 200 and 'id="inactive-opportunity-list"' in response.read().decode()
            if user["role"] != "city":
                predicate = "grid_id IS NOT ?" if user["grid_id"] is not None else "organization_id!=?"
                scope_id = user["grid_id"] if user["grid_id"] is not None else user["organization_id"]
                outside = db.execute(f"SELECT id FROM opportunities WHERE deleted_at IS NULL AND {predicate} LIMIT 1", (scope_id,)).fetchone()
                if outside:
                    try:
                        urlopen(Request(base + f"/opportunities/{outside['id']}", headers=headers), timeout=20)
                    except HTTPError as error:
                        assert error.code == 403
                    else:
                        raise AssertionError("Cross-scope detail unexpectedly accessible")
            print(f"PASS live {label}: summary, scoped ledger, original ledger and navigation")
        for path in ("/xiaoban", "/xiaoban/export"):
            with urlopen(base + path, timeout=20) as response:
                assert "/login" in response.url
        for path in ("/static/xiaoban.css?v=20261126-2", "/static/platform.js?v=20261027xiaoban1"):
            with urlopen(base + path, timeout=20) as response:
                assert response.status == 200
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        print(f"PASS live xiaoban totals: active={expected}, missing={expected_missing}; database integrity ok")


if __name__ == "__main__":
    main()

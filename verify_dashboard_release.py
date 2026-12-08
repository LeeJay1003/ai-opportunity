"""Read-only dashboard release smoke test for staging/production data."""

import re
import sqlite3

import app as platform
from werkzeug.exceptions import Forbidden


def main():
    db = sqlite3.connect(platform.app.config["DATABASE"])
    db.row_factory = sqlite3.Row
    user = db.execute(
        "SELECT id FROM users WHERE role='city' AND active=1 ORDER BY id LIMIT 1"
    ).fetchone()
    assert user, "No active city account is available for the smoke test"
    client = platform.app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = user["id"]
    response = client.get("/")
    html = response.get_data(as_text=True)
    assert response.status_code == 200, response.status_code
    for marker in (
        "cockpit-brand-lockup",
        "让每一次跟进更有价值",
        "branding/ai-opportunity-mascot.png",
        "kpi-icon-radar",
        "kpi-icon-amount",
        "kpi-icon-new",
        "kpi-icon-progress",
        "常州市各区县有效商机分布",
        "jingkaiPattern",
        'viewBox="0 0 1000 1000"',
        "本周未更新商机",
        "data-dashboard-trend",
        'data-dashboard-donut="count"',
        "data-current-time",
        "data-count-to",
        "data-map-zoom",
        "data-map-canvas",
        "data-map-zoom-in",
        "20260929competition1",
        "AI经营助手",
        "data-ai-question",
        "dashboard-data",
        "data-map-tooltip",
        "data-map-markers",
    ):
        assert marker in html, marker
    for removed_tool in ("进入大屏", "开始演示", "刷新数据", "导出经营简报"):
        assert removed_tool not in html, removed_tool
    completion_section = html.split('class="completion-list"', 1)[1].split('</section>', 1)[0]
    expected_order = ("武进区", "新北区", "天宁区", "钟楼区", "经开区", "溧阳市", "金坛区", "战客中心")
    positions = [completion_section.index(f"<b>{name}</b>") for name in expected_order]
    assert positions == sorted(positions), positions
    for removed_copy in ("数据驱动经营", "AI赋能增长", "把握每一个商机", "成就更大价值"):
        assert removed_copy not in html, removed_copy
    assert re.search(r'<time datetime="[^"]+">\d{2}-\d{2}</time>', html)
    assert not re.search(r'<time[^>]*>\d{2}-\d{2}\s+\d{2}:\d{2}</time>', html)

    branch_user = db.execute(
        """SELECT u.*,o.name organization_name,gr.name grid_name
        FROM users u JOIN organizations o ON o.id=u.organization_id
        LEFT JOIN grids gr ON gr.id=u.grid_id
        WHERE u.role='branch' AND u.active=1 ORDER BY u.id LIMIT 1"""
    ).fetchone()
    assert branch_user, "No active branch account is available for the smoke test"
    with platform.app.test_request_context("/"):
        platform.g.user = branch_user
        branch_response = platform.app.make_response(platform.dashboard.__wrapped__())
        branch_html = branch_response.get_data(as_text=True)
    assert branch_response.status_code == 200, branch_response.status_code
    assert "cockpit-main-grid" in branch_html
    assert "全市概览 · 明细按账号权限查看" in branch_html
    assert "data-restricted-opportunity" in branch_html
    assert "非本区县或网格商机，不支持查看明细" in branch_html

    grid_user = db.execute(
        """SELECT u.*,o.name organization_name,gr.name grid_name
        FROM users u JOIN organizations o ON o.id=u.organization_id
        LEFT JOIN grids gr ON gr.id=u.grid_id
        WHERE u.role='branch' AND u.grid_id IS NOT NULL AND u.active=1
        ORDER BY u.id LIMIT 1"""
    ).fetchone()
    if not grid_user:
        grid_user = dict(branch_user)
        grid_user["grid_id"] = -1
        grid_user["grid_name"] = "模拟网格"
    with platform.app.test_request_context("/"):
        platform.g.user = grid_user
        grid_response = platform.app.make_response(platform.dashboard.__wrapped__())
        grid_html = grid_response.get_data(as_text=True)
    assert grid_response.status_code == 200, grid_response.status_code
    assert "cockpit-main-grid" in grid_html
    assert "data-restricted-opportunity" in grid_html

    outside = db.execute(
        "SELECT id FROM opportunities WHERE deleted_at IS NULL AND organization_id!=? ORDER BY id LIMIT 1",
        (branch_user["organization_id"],),
    ).fetchone()
    assert outside, "No cross-organization opportunity is available for the permission test"
    with platform.app.test_request_context("/"):
        platform.g.user = branch_user
        try:
            platform.accessible_opportunity(outside["id"])
        except Forbidden:
            pass
        else:
            raise AssertionError("Branch account unexpectedly opened another organization's detail")
    print("PASS: city, branch and grid dashboards share overview with protected details")


if __name__ == "__main__":
    main()
